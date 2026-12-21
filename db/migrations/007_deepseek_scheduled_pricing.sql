-- Production DeepSeek API pricing.
--
-- DeepSeek's public USD rates depend on the request time: weekday peak
-- windows (09:00-12:00, 14:00-18:00 Asia/Shanghai) are excluded on Chinese
-- public holidays and weekends use off-peak rates. Catalog rows are imported
-- separately by an administrator through import_deepseek_scheduled_pricing;
-- this migration seeds no prices. A rate version is only usable after an
-- explicit activation action in deepseek_price_activation_actions.
--
-- The result is a token-only api_estimate, never an invoice. A billing time
-- comes from the operator-reviewed attestation when one exists. Otherwise a
-- provider-stamped event timestamp (time_source='provider', used by the DSH
-- log importer) is used as a documented tariff-time proxy. Capture-clock
-- events stay unpriced until an operator attests their billing time.

-- The preview rule remains valid for the isolated prototype. Production
-- imports store the non-preview rule name while using the same bounded rule.
ALTER TABLE deepseek_schedule_versions
 DROP CONSTRAINT IF EXISTS deepseek_schedule_versions_rule_version_check;
ALTER TABLE deepseek_schedule_versions ADD CONSTRAINT deepseek_schedule_rule_version_check
 CHECK (rule_version IN ('beijing-weekday-v1-preview','beijing-weekday-v1'));

-- Append-only activation/revocation ledger. The latest row per rate version is
-- authoritative. Revocation appends unpriced revisions for currently priced
-- events of that version in the same transaction, so reports cannot keep using
-- a revoked rate while a background job has not run yet.
CREATE TABLE deepseek_price_activation_actions(
 sequence_id bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
 action_id uuid PRIMARY KEY,
 version_id text NOT NULL REFERENCES deepseek_rate_versions(version_id),
 action text NOT NULL CHECK (action IN ('activate','revoke')),
 review_sha256 text NOT NULL CHECK (review_sha256 ~ '^[a-f0-9]{64}$'),
 payload jsonb NOT NULL,
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX deepseek_price_activation_version_idx
 ON deepseek_price_activation_actions(version_id,sequence_id DESC);
CREATE TRIGGER deepseek_price_activation_immutable
 BEFORE UPDATE OR DELETE ON deepseek_price_activation_actions
 FOR EACH ROW EXECUTE FUNCTION immutable_usage();
CREATE TRIGGER deepseek_price_activation_no_truncate
 BEFORE TRUNCATE ON deepseek_price_activation_actions
 FOR EACH STATEMENT EXECUTE FUNCTION ds_storage_guard_truncate();
CREATE VIEW deepseek_rate_version_status AS
 SELECT DISTINCT ON (version_id) version_id, action AS status, action_id,
  review_sha256, recorded_by, recorded_at
 FROM deepseek_price_activation_actions ORDER BY version_id, sequence_id DESC;

-- Operator declaration for legacy DeepSeek usage captured before the project
-- manifest declared api_metered. The original telemetry envelope stays
-- immutable; the evaluator records this declaration's id in assumptions. The
-- latest matching declaration (by sequence_id) wins. Append-only.
CREATE TABLE deepseek_billing_mode_declarations(
 sequence_id bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
 declaration_id uuid PRIMARY KEY,
 project_id uuid NOT NULL REFERENCES projects(id),
 billing_mode text NOT NULL CHECK (billing_mode='api_metered'),
 effective_from timestamptz NOT NULL CHECK (isfinite(effective_from)),
 effective_to timestamptz CHECK (effective_to IS NULL OR
  (isfinite(effective_to) AND effective_to>effective_from)),
 review_sha256 text NOT NULL CHECK (review_sha256 ~ '^[a-f0-9]{64}$'),
 payload jsonb NOT NULL,
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX deepseek_billing_mode_declaration_lookup
 ON deepseek_billing_mode_declarations(project_id,sequence_id DESC);
CREATE TRIGGER deepseek_billing_mode_declaration_immutable
 BEFORE UPDATE OR DELETE ON deepseek_billing_mode_declarations
 FOR EACH ROW EXECUTE FUNCTION immutable_usage();
CREATE TRIGGER deepseek_billing_mode_declaration_no_truncate
 BEFORE TRUNCATE ON deepseek_billing_mode_declarations
 FOR EACH STATEMENT EXECUTE FUNCTION ds_storage_guard_truncate();

CREATE FUNCTION deepseek_scheduled_unknown(p_status text, p_reason text)
 RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
 SELECT jsonb_build_object('status',p_status,'reason',p_reason,'amount',NULL);
$$;

-- Same strict token parser as the offline preview: JSON numbers only, integer
-- syntax and no value above the canonical safe-token ceiling.
CREATE FUNCTION deepseek_scheduled_token(v jsonb) RETURNS bigint
 LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
 IF jsonb_typeof(v) IS DISTINCT FROM 'number' OR v::text !~ '^(0|[1-9][0-9]*)$'
 THEN RETURN NULL; END IF;
 IF v::text::numeric > 9007199254740991 THEN RETURN NULL; END IF;
 RETURN v::text::bigint;
EXCEPTION WHEN data_exception THEN RETURN NULL;
END $$;

-- Single gate for supported writers. Every routine that can append a cost
-- revision for DeepSeek takes this lock before any event/admin lock, so an
-- activation/revocation is ordered against ingest and explicit reprice.
CREATE FUNCTION deepseek_scheduled_lock_gate() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 IF current_setting('transaction_isolation') <> 'read committed' THEN
  RAISE EXCEPTION 'deepseek_pricing_read_committed_required';
 END IF;
 PERFORM pg_advisory_xact_lock(91827644);
END $$;

-- Evaluate one event from stored, immutable catalog/evidence rows. This never
-- accepts billing evidence from an ingested envelope; only the checked
-- `time_source='provider'` fallback is read from it, and that basis is recorded.
CREATE FUNCTION deepseek_scheduled_evaluate(p_event_id uuid) RETURNS jsonb
 LANGUAGE plpgsql STABLE SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE
 ev telemetry_events%ROWTYPE; u jsonb; inp bigint; cached bigint; outp bigint;
 writes bigint; reasoning bigint; att deepseek_billing_attestations%ROWTYPE;
 decl deepseek_billing_mode_declarations%ROWTYPE;
 at_time timestamptz; basis text; rate deepseek_rate_versions%ROWTYPE;
 act text; sched deepseek_schedule_versions%ROWTYPE;
 cal deepseek_calendar_versions%ROWTYPE;
 local_time timestamp; d date; pair jsonb; h_lo date; h_hi date;
 holiday boolean:=false; band text; hit numeric; miss numeric; out_rate numeric;
 amount numeric(38,12); base jsonb:='{}'::jsonb;
BEGIN
 SELECT * INTO ev FROM telemetry_events WHERE event_id=p_event_id;
 IF NOT FOUND THEN
  RETURN deepseek_scheduled_unknown('unpriced','event_not_found');
 END IF;
 IF ev.event_kind IS DISTINCT FROM 'model.request.finished' THEN
  RETURN deepseek_scheduled_unknown('not_applicable','not_metered_request');
 END IF;
 IF ev.envelope->>'model_provider' IS DISTINCT FROM 'deepseek' THEN
  RETURN deepseek_scheduled_unknown('unpriced','provider_or_billing_not_supported');
 END IF;
 IF ev.envelope->>'billing_mode' IS DISTINCT FROM 'api_metered' THEN
  IF ev.envelope->>'billing_mode'='unknown' THEN
   SELECT d.* INTO decl FROM deepseek_billing_mode_declarations d
    WHERE d.project_id=ev.project_id AND d.billing_mode='api_metered'
     AND d.effective_from<=ev.occurred_at
     AND (d.effective_to IS NULL OR d.effective_to>ev.occurred_at)
    ORDER BY d.sequence_id DESC LIMIT 1;
   IF FOUND THEN
    base:=jsonb_build_object('billing_mode_basis','project_declaration',
     'billing_mode_declaration_id',decl.declaration_id);
   ELSE
    RETURN deepseek_scheduled_unknown('unpriced','billing_mode_unknown');
   END IF;
  ELSE
   RETURN deepseek_scheduled_unknown('unpriced','provider_or_billing_not_supported');
  END IF;
 ELSIF ev.envelope->>'billing_mode'='api_metered' THEN
  base:=jsonb_build_object('billing_mode_basis','event_api_metered');
 END IF;
 IF ev.envelope->>'model' IS NULL OR ev.envelope->>'model' NOT IN
  ('deepseek-flash','deepseek-v4-flash','deepseek-v4-flash-vision-exp','deepseek-v4-pro') THEN
  RETURN deepseek_scheduled_unknown('unpriced','unknown_model');
 END IF;
 u:=ev.envelope->'usage';
 IF jsonb_typeof(u) IS DISTINCT FROM 'object' OR u->>'semantics' IS DISTINCT FROM 'attempt_delta'
  OR u->>'quality' IS NULL OR u->>'quality' NOT IN ('reported','derived') THEN
  RETURN deepseek_scheduled_unknown('insufficient_usage','usage_not_attempt_delta');
 END IF;
 inp:=deepseek_scheduled_token(u->'input_tokens');
 cached:=deepseek_scheduled_token(u->'cached_input_tokens');
 outp:=deepseek_scheduled_token(u->'output_tokens');
 writes:=deepseek_scheduled_token(u->'cache_write_input_tokens');
 reasoning:=deepseek_scheduled_token(u->'reasoning_output_tokens');
 IF inp IS NULL OR cached IS NULL OR outp IS NULL OR writes IS DISTINCT FROM 0
  OR cached>inp
  OR (u->'reasoning_output_tokens' IS NOT NULL AND u->'reasoning_output_tokens'<>'null'::jsonb
   AND (reasoning IS NULL OR reasoning>outp)) THEN
  RETURN deepseek_scheduled_unknown('insufficient_usage',
   'missing_or_unsupported_token_breakdown');
 END IF;

 SELECT * INTO att FROM deepseek_billing_attestations WHERE event_id=p_event_id;
 IF FOUND THEN
  at_time:=att.billing_timestamp; basis:='operator_reviewed_billing_time';
  base:=jsonb_build_object('billing_evidence_sha256',att.evidence_sha256);
 ELSIF ev.envelope->>'time_source'='provider' THEN
  -- DeepSeek Harness imports set occurred_at from the provider log's time_ms
  -- and mark it time_source=provider. It is a tariff-time proxy, not a claim
  -- about which server-side instant the provider uses for billing.
  at_time:=ev.occurred_at; basis:='provider_event_timestamp';
 ELSE
  RETURN deepseek_scheduled_unknown('unpriced','billing_time_not_verified');
 END IF;
 base:=base||jsonb_build_object('billing_time_basis',basis,
  'billing_timestamp',to_char(at_time AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));

 SELECT r.* INTO rate FROM deepseek_rate_versions r
  JOIN deepseek_rate_models m ON m.version_id=r.version_id
  WHERE m.model_id=ev.envelope->>'model' AND m.validity @> at_time;
 IF NOT FOUND THEN
  RETURN deepseek_scheduled_unknown('unpriced','no_unique_price_version')||base;
 END IF;
 base:=base||jsonb_build_object('version_id',rate.version_id,'import_id',rate.import_id,
  'schedule_id',rate.schedule_id,'pricing_evidence_sha256',rate.evidence_sha256);

 SELECT action INTO act FROM deepseek_price_activation_actions
  WHERE version_id=rate.version_id ORDER BY sequence_id DESC LIMIT 1;
 IF act IS DISTINCT FROM 'activate' THEN
  RETURN deepseek_scheduled_unknown('unpriced','rate_not_active')||base;
 END IF;

 SELECT * INTO STRICT sched FROM deepseek_schedule_versions WHERE schedule_id=rate.schedule_id;
 SELECT * INTO STRICT cal FROM deepseek_calendar_versions WHERE calendar_id=sched.calendar_id;
 base:=base||jsonb_build_object('calendar_id',cal.calendar_id,
  'calendar_evidence_sha256',cal.evidence_sha256,'rule_version',sched.rule_version);
 local_time:=at_time AT TIME ZONE 'Asia/Shanghai'; d:=local_time::date;
 IF NOT (cal.coverage @> d) THEN
  RETURN deepseek_scheduled_unknown('unpriced','calendar_not_covered')||base;
 END IF;
 FOR pair IN SELECT value FROM jsonb_array_elements(cal.payload->'holidays_inclusive') LOOP
  h_lo:=(pair->>0)::date; h_hi:=(pair->>1)::date;
  holiday:=holiday OR d BETWEEN h_lo AND h_hi;
 END LOOP;
 -- The table CHECK pins the windows and both weekend/holiday flags; the
 -- stored schedule row is still read so provenance follows the rate version.
 band:=CASE WHEN extract(isodow FROM local_time)<=5 AND NOT holiday
  AND ((local_time::time>=time '09:00' AND local_time::time<time '12:00')
   OR (local_time::time>=time '14:00' AND local_time::time<time '18:00'))
  THEN 'peak' ELSE 'off_peak' END;
 IF band='peak' THEN
  hit:=rate.peak_cache_hit; miss:=rate.peak_cache_miss; out_rate:=rate.peak_output;
 ELSE
  hit:=rate.off_peak_cache_hit; miss:=rate.off_peak_cache_miss;
  out_rate:=rate.off_peak_output;
 END IF;
 BEGIN
  amount:=((inp-cached)*miss+cached*hit+outp*out_rate)*0.000001::numeric;
 EXCEPTION WHEN data_exception THEN
  RETURN deepseek_scheduled_unknown('unpriced','invalid_catalog')||base;
 END;
 RETURN base||jsonb_build_object('status','priced','reason','token_only_estimate',
  'amount',amount::text,'currency','USD','metric','api_estimate','band',band,
  'rates',jsonb_build_object('cache_hit',hit::text,'cache_miss',miss::text,
   'output',out_rate::text));
EXCEPTION WHEN data_exception THEN
 RETURN deepseek_scheduled_unknown('unpriced','invalid_stored_evidence');
END $$;

-- The shared cost ledger is written by ingest, reprice and revocation. This
-- BEFORE INSERT hook replaces only DeepSeek API-metered request estimates; it
-- leaves OpenAI/GPT-6.2, usage checks, revisions and idempotency untouched.
CREATE FUNCTION deepseek_scheduled_evaluate_revision() RETURNS trigger
 LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE v_provider text; v_billing text; v_kind text; v_project uuid;
 v_occurred timestamptz; evaluation jsonb; qualifies boolean:=false;
BEGIN
 SELECT envelope->>'model_provider', envelope->>'billing_mode', event_kind,
  project_id, occurred_at
  INTO v_provider,v_billing,v_kind,v_project,v_occurred
  FROM telemetry_events WHERE event_id=NEW.event_id;
 IF v_provider IS DISTINCT FROM 'deepseek' THEN RETURN NEW; END IF;
 IF v_kind='model.request.finished' THEN
  IF v_billing='api_metered' THEN
   qualifies:=true;
  ELSIF v_billing='unknown' THEN
   SELECT EXISTS(
    SELECT 1 FROM deepseek_billing_mode_declarations d
    WHERE d.project_id=v_project AND d.billing_mode='api_metered'
     AND d.effective_from<=v_occurred
     AND (d.effective_to IS NULL OR d.effective_to>v_occurred)
   ) INTO qualifies;
  END IF;
 END IF;
 IF qualifies THEN
  evaluation:=deepseek_scheduled_evaluate(NEW.event_id);
  NEW.status:=evaluation->>'status';
  NEW.amount:=(evaluation->>'amount')::numeric;
  NEW.currency:=CASE WHEN NEW.status='priced' THEN 'USD' ELSE NULL END;
  NEW.price_id:=NULL;
  NEW.metric:='api_estimate';
  NEW.calculator_version:='deepseek-scheduled-v1';
  NEW.assumptions:=coalesce(NEW.assumptions,'{}'::jsonb)
   ||jsonb_build_object('deepseek',evaluation);
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER deepseek_scheduled_evaluation BEFORE INSERT ON cost_evaluations
 FOR EACH ROW EXECUTE FUNCTION deepseek_scheduled_evaluate_revision();

-- Keep the existing ingest/reprice transaction and idempotency routines and
-- wrap them only to take the DeepSeek gate before their own event/admin locks.
ALTER FUNCTION public.ingest_events(jsonb,uuid,boolean,boolean)
 RENAME TO deepseek_ingest_base;
ALTER FUNCTION public.reprice_events(jsonb,boolean)
 RENAME TO deepseek_reprice_base;
CREATE FUNCTION public.ingest_events(items jsonb,bound_device uuid,can_register boolean,
 allow_examples boolean DEFAULT false) RETURNS jsonb LANGUAGE plpgsql
 SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
 PERFORM deepseek_scheduled_lock_gate();
 RETURN public.deepseek_ingest_base(items,bound_device,can_register,allow_examples);
END $$;
CREATE FUNCTION public.reprice_events(request jsonb,allow_examples boolean DEFAULT false)
 RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
BEGIN
 PERFORM deepseek_scheduled_lock_gate();
 RETURN public.deepseek_reprice_base(request,allow_examples);
END $$;

-- Admin-only production import. Unlike the offline prototype function this
-- accepts a non-prototype catalog and records rule_version beijing-weekday-v1.
-- It never activates the version; activation is the separate audited action.
CREATE FUNCTION import_deepseek_scheduled_pricing(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE c jsonb; cal jsonb; v jsonb; pair jsonb; m jsonb; prior jsonb;
 iid uuid; cid text; sid text; vid text; start_day date; end_day date;
 h_start date; h_end date; last_holiday date; verified timestamptz;
 lo timestamptz; hi timestamptz; validity_range tstzrange;
 old_cal deepseek_calendar_versions%ROWTYPE;
 old_sched deepseek_schedule_versions%ROWTYPE; n integer:=0;
BEGIN
 IF NOT ds_storage_exact_object(request,ARRAY['schema_version','import_id','schedule_id',
  'pricing_evidence_sha256','calendar_evidence_sha256','catalog'])
  OR request->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR NOT ds_storage_uuid(request->'import_id') OR NOT ds_storage_identifier(request->'schedule_id')
  OR NOT ds_storage_digest(request->'pricing_evidence_sha256')
  OR NOT ds_storage_digest(request->'calendar_evidence_sha256') THEN
  RAISE EXCEPTION 'invalid_deepseek_import';
 END IF;
 iid:=(request->>'import_id')::uuid; sid:=request->>'schedule_id'; c:=request->'catalog';
 PERFORM pg_advisory_xact_lock(91827642);
 SELECT payload INTO prior FROM deepseek_catalog_imports WHERE import_id=iid;
 IF FOUND THEN
  IF prior IS DISTINCT FROM request THEN RAISE EXCEPTION 'import_id_conflict'; END IF;
  RETURN jsonb_build_object('imported',0,'duplicate',true);
 END IF;
 IF NOT ds_storage_exact_object(c,ARRAY['schema_version','currency','unit',
  'source_url','verified_at','versions','calendar'])
  OR c->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR c->>'currency' IS DISTINCT FROM 'USD' OR c->>'unit' IS DISTINCT FROM 'per_million_tokens'
  OR NOT ds_storage_url(c->'source_url') OR jsonb_typeof(c->'versions') IS DISTINCT FROM 'array'
 THEN RAISE EXCEPTION 'invalid_deepseek_catalog'; END IF;
 IF jsonb_array_length(c->'versions') NOT BETWEEN 1 AND 100 THEN
  RAISE EXCEPTION 'invalid_deepseek_catalog';
 END IF;
 INSERT INTO deepseek_catalog_imports(import_id,payload) VALUES(iid,request);
 verified:=ds_storage_timestamp(c->'verified_at'); cal:=c->'calendar';
 IF NOT ds_storage_exact_object(cal,ARRAY['calendar_id','timezone','source_url',
  'coverage_from','coverage_to','holidays_inclusive'])
  OR NOT ds_storage_identifier(cal->'calendar_id') OR cal->>'timezone' IS DISTINCT FROM 'Asia/Shanghai'
  OR NOT ds_storage_url(cal->'source_url')
  OR jsonb_typeof(cal->'holidays_inclusive') IS DISTINCT FROM 'array' THEN
  RAISE EXCEPTION 'invalid_deepseek_calendar'; END IF;
 cid:=cal->>'calendar_id'; start_day:=ds_storage_date(cal->'coverage_from');
 end_day:=ds_storage_date(cal->'coverage_to');
 IF end_day<=start_day OR end_day-start_day>366 OR jsonb_array_length(cal->'holidays_inclusive')>366
 THEN RAISE EXCEPTION 'invalid_deepseek_calendar'; END IF;
 FOR pair IN SELECT value FROM jsonb_array_elements(cal->'holidays_inclusive') LOOP
  IF jsonb_typeof(pair) IS DISTINCT FROM 'array' THEN RAISE EXCEPTION 'invalid_deepseek_holiday'; END IF;
  IF jsonb_array_length(pair)<>2 THEN RAISE EXCEPTION 'invalid_deepseek_holiday'; END IF;
  h_start:=ds_storage_date(pair->0); h_end:=ds_storage_date(pair->1);
  IF h_start<start_day OR h_end<h_start OR h_end>=end_day
   OR (last_holiday IS NOT NULL AND h_start<=last_holiday) THEN
   RAISE EXCEPTION 'invalid_deepseek_holiday'; END IF;
  last_holiday:=h_end;
 END LOOP;
 SELECT * INTO old_cal FROM deepseek_calendar_versions WHERE calendar_id=cid;
 IF FOUND THEN
  IF old_cal.payload IS DISTINCT FROM cal OR old_cal.evidence_sha256 IS DISTINCT FROM
   request->>'calendar_evidence_sha256' THEN RAISE EXCEPTION 'deepseek_calendar_conflict'; END IF;
 ELSE
  INSERT INTO deepseek_calendar_versions(calendar_id,coverage,timezone,payload,source_url,evidence_sha256)
   VALUES(cid,daterange(start_day,end_day,'[)'),'Asia/Shanghai',cal,cal->>'source_url',
    request->>'calendar_evidence_sha256');
 END IF;
 SELECT * INTO old_sched FROM deepseek_schedule_versions WHERE schedule_id=sid;
 IF FOUND THEN
  IF old_sched.calendar_id IS DISTINCT FROM cid
   OR old_sched.rule_version IS DISTINCT FROM 'beijing-weekday-v1'
  THEN RAISE EXCEPTION 'deepseek_schedule_conflict'; END IF;
 ELSE
  INSERT INTO deepseek_schedule_versions(schedule_id,calendar_id,rule_version,peak_windows,
   weekends_off_peak,holidays_off_peak) VALUES(sid,cid,'beijing-weekday-v1',
   '[["09:00","12:00"],["14:00","18:00"]]'::jsonb,true,true);
 END IF;
 FOR v IN SELECT value FROM jsonb_array_elements(c->'versions') LOOP
  IF NOT ds_storage_exact_object(v,ARRAY['version_id','models','effective_from','effective_to',
   'peak','off_peak']) OR NOT ds_storage_identifier(v->'version_id')
   OR jsonb_typeof(v->'models') IS DISTINCT FROM 'array'
   OR NOT ds_storage_exact_object(v->'peak',ARRAY['cache_hit','cache_miss','output'])
   OR NOT ds_storage_exact_object(v->'off_peak',ARRAY['cache_hit','cache_miss','output']) THEN
   RAISE EXCEPTION 'invalid_deepseek_version'; END IF;
  IF jsonb_array_length(v->'models') NOT BETWEEN 1 AND 4 THEN RAISE EXCEPTION 'invalid_deepseek_models'; END IF;
  vid:=v->>'version_id'; lo:=ds_storage_timestamp(v->'effective_from');
  hi:=ds_storage_timestamp(v->'effective_to');
  IF lo<verified OR hi<=lo OR lo<(start_day::timestamp AT TIME ZONE 'Asia/Shanghai')
   OR hi>(end_day::timestamp AT TIME ZONE 'Asia/Shanghai') THEN
   RAISE EXCEPTION 'invalid_deepseek_validity'; END IF;
  validity_range:=tstzrange(lo,hi,'[)');
  INSERT INTO deepseek_rate_versions(version_id,schedule_id,import_id,validity,verified_at,source_url,
   evidence_sha256,currency,unit,payload,peak_cache_hit,peak_cache_miss,peak_output,
   off_peak_cache_hit,off_peak_cache_miss,off_peak_output)
   VALUES(vid,sid,iid,validity_range,verified,c->>'source_url',request->>'pricing_evidence_sha256',
    'USD','per_million_tokens',v,ds_storage_rate(v#>'{peak,cache_hit}'),
    ds_storage_rate(v#>'{peak,cache_miss}'),ds_storage_rate(v#>'{peak,output}'),
    ds_storage_rate(v#>'{off_peak,cache_hit}'),ds_storage_rate(v#>'{off_peak,cache_miss}'),
    ds_storage_rate(v#>'{off_peak,output}'));
  FOR m IN SELECT value FROM jsonb_array_elements(v->'models') LOOP
   IF jsonb_typeof(m) IS DISTINCT FROM 'string' THEN RAISE EXCEPTION 'invalid_deepseek_model'; END IF;
   INSERT INTO deepseek_rate_models(version_id,model_id,validity) VALUES(vid,m#>>'{}',validity_range);
  END LOOP;
  n:=n+1;
 END LOOP;
 RETURN jsonb_build_object('imported',n,'duplicate',false);
END $$;

-- Explicit audited activation/revocation. Activation never backfills existing
-- evaluations. Revocation masks every currently priced event of the version by
-- appending unpriced revisions in the same transaction.
CREATE FUNCTION set_deepseek_rate_version_status(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE aid uuid; vid text; act text; prior deepseek_price_activation_actions%ROWTYPE;
 last_action text; n integer:=0;
BEGIN
 IF NOT ds_storage_exact_object(request,ARRAY['schema_version','action_id','version_id',
  'action','review_sha256'])
  OR request->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR NOT ds_storage_uuid(request->'action_id')
  OR NOT ds_storage_identifier(request->'version_id')
  OR request->>'action' IS NULL OR request->>'action' NOT IN ('activate','revoke')
  OR NOT ds_storage_digest(request->'review_sha256') THEN
  RAISE EXCEPTION 'invalid_deepseek_activation';
 END IF;
 aid:=(request->>'action_id')::uuid; vid:=request->>'version_id'; act:=request->>'action';
 PERFORM deepseek_scheduled_lock_gate();
 SELECT * INTO prior FROM deepseek_price_activation_actions WHERE action_id=aid;
 IF FOUND THEN
  IF prior.payload IS DISTINCT FROM request THEN RAISE EXCEPTION 'deepseek_activation_id_conflict'; END IF;
  SELECT count(*) INTO n FROM cost_evaluations WHERE calculation_run_id=aid;
  RETURN jsonb_build_object('version_id',vid,'action',act,'affected',n,'duplicate',true);
 END IF;
 IF NOT EXISTS(SELECT 1 FROM deepseek_rate_versions WHERE version_id=vid) THEN
  RAISE EXCEPTION 'deepseek_rate_missing';
 END IF;
 SELECT action INTO last_action FROM deepseek_price_activation_actions
  WHERE version_id=vid ORDER BY sequence_id DESC LIMIT 1;
 IF act='activate' AND last_action='activate' THEN
  RAISE EXCEPTION 'deepseek_rate_already_active';
 END IF;
 IF act='revoke' AND last_action IS DISTINCT FROM 'activate' THEN
  RAISE EXCEPTION 'deepseek_rate_not_active';
 END IF;
 INSERT INTO deepseek_price_activation_actions(action_id,version_id,action,review_sha256,payload)
  VALUES(aid,vid,act,request->>'review_sha256',request);
 IF act='revoke' THEN
  INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,amount,
   currency,price_id,calculator_version,assumptions)
  SELECT c.event_id,c.revision+1,aid,c.metric,'unpriced',NULL,NULL,NULL,
   'deepseek-scheduled-v1',coalesce(c.assumptions,'{}'::jsonb)
  FROM current_cost_evaluations c
  WHERE c.status='priced' AND c.assumptions#>>'{deepseek,version_id}'=vid
  ORDER BY c.event_id;
  GET DIAGNOSTICS n = ROW_COUNT;
 END IF;
 RETURN jsonb_build_object('version_id',vid,'action',act,'affected',n,'duplicate',false);
END $$;

-- Explicit admin action for already-captured unknown DeepSeek usage. It does
-- not change existing evaluations; run an explicit reprice afterwards.
CREATE FUNCTION declare_deepseek_billing_mode(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE did uuid; pid uuid; mode text; lo timestamptz; hi timestamptz;
 prior deepseek_billing_mode_declarations%ROWTYPE;
BEGIN
 IF NOT ds_storage_exact_object(request,ARRAY['schema_version','declaration_id','project_id',
  'billing_mode','effective_from','effective_to','review_sha256'])
  OR request->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR NOT ds_storage_uuid(request->'declaration_id')
  OR NOT ds_storage_uuid(request->'project_id')
  OR request->>'billing_mode' IS DISTINCT FROM 'api_metered'
  OR NOT ds_storage_digest(request->'review_sha256')
  OR request->'effective_from'='null'::jsonb THEN
  RAISE EXCEPTION 'invalid_deepseek_declaration';
 END IF;
 did:=(request->>'declaration_id')::uuid; pid:=(request->>'project_id')::uuid;
 mode:=request->>'billing_mode'; lo:=ds_storage_timestamp(request->'effective_from');
 IF request->'effective_to' IS DISTINCT FROM 'null'::jsonb THEN
  hi:=ds_storage_timestamp(request->'effective_to');
  IF hi<=lo THEN RAISE EXCEPTION 'invalid_deepseek_declaration'; END IF;
 ELSE hi:=NULL; END IF;
 PERFORM deepseek_scheduled_lock_gate();
 SELECT * INTO prior FROM deepseek_billing_mode_declarations WHERE declaration_id=did;
 IF FOUND THEN
  IF prior.payload IS DISTINCT FROM request THEN
   RAISE EXCEPTION 'deepseek_declaration_id_conflict';
  END IF;
  RETURN jsonb_build_object('declaration_id',did,'duplicate',true);
 END IF;
 IF NOT EXISTS(SELECT 1 FROM projects WHERE id=pid) THEN
  RAISE EXCEPTION 'deepseek_project_missing';
 END IF;
 INSERT INTO deepseek_billing_mode_declarations(declaration_id,project_id,billing_mode,
  effective_from,effective_to,review_sha256,payload)
 VALUES(did,pid,mode,lo,hi,request->>'review_sha256',request);
 RETURN jsonb_build_object('declaration_id',did,'duplicate',false);
END $$;

REVOKE ALL ON deepseek_price_activation_actions FROM PUBLIC;
REVOKE ALL ON deepseek_rate_version_status FROM PUBLIC;

-- The deployed API role is a restricted runtime login, not the migration
-- owner. Keep the existing PUBLIC function EXECUTE convention (the renamed
-- ingest/reprice routines keep the grants of their original OIDs; the new
-- wrappers/functions get the default), but grant only the table privileges
-- the evaluator, import and activation paths actually need. Conditional so
-- disposable/test databases without that role still migrate unchanged.
DO $$
BEGIN
 IF EXISTS(SELECT 1 FROM pg_roles WHERE rolname='agentops_api') THEN
  GRANT SELECT, INSERT ON deepseek_catalog_imports,deepseek_calendar_versions,
   deepseek_schedule_versions,deepseek_rate_versions,deepseek_rate_models,
   deepseek_price_activation_actions,deepseek_billing_mode_declarations TO agentops_api;
  GRANT SELECT ON deepseek_billing_attestations TO agentops_api;
  GRANT USAGE ON SEQUENCE deepseek_price_activation_actions_sequence_id_seq,
   deepseek_billing_mode_declarations_sequence_id_seq TO agentops_api;
 END IF;
END $$;
