-- Stage 3 disposable-database experiment. Build via scripts/build_deepseek_evaluator.py.
-- NEVER place in db/migrations. This is not authorization to price real usage.
DO $$ BEGIN
 IF current_user <> 'preview' OR current_database() <> 'postgres'
    OR inet_server_addr() IS NOT NULL OR current_setting('listen_addresses') <> ''
    OR EXISTS(SELECT 1 FROM public.telemetry_events)
    OR EXISTS(SELECT 1 FROM public.deepseek_catalog_imports)
 THEN RAISE EXCEPTION 'deepseek_offline_disposable_cluster_required'; END IF;
END $$;
CREATE SCHEMA deepseek_offline;
REVOKE ALL ON SCHEMA deepseek_offline FROM PUBLIC;
-- INSERT_SHARED_PREVIEW_HERE
DO $$ BEGIN
 IF to_regprocedure('deepseek_offline.deepseek_pricing_preview(jsonb,jsonb,jsonb)') IS NULL
 THEN RAISE EXCEPTION 'build_offline_evaluator_first'; END IF;
END $$;

-- Decisions are independent, append-only, explicitly chained and scoped to
-- synthetic experiments. Stage 2 imports/attestations are never edited.
CREATE TABLE deepseek_offline.decisions (
 sequence_id bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
 action_id uuid PRIMARY KEY,
 previous_action_id uuid REFERENCES deepseek_offline.decisions(action_id),
 version_id text REFERENCES public.deepseek_rate_versions(version_id),
 event_id uuid REFERENCES public.deepseek_billing_attestations(event_id),
 action text NOT NULL CHECK(action IN ('activate','correct','revoke')),
 payload jsonb NOT NULL,
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 affected integer NOT NULL CHECK(affected>=0),
 CHECK((version_id IS NULL) <> (event_id IS NULL))
);
CREATE INDEX ON deepseek_offline.decisions(version_id,sequence_id DESC);
CREATE INDEX ON deepseek_offline.decisions(event_id,sequence_id DESC);
CREATE TRIGGER decisions_immutable BEFORE UPDATE OR DELETE ON deepseek_offline.decisions
 FOR EACH ROW EXECUTE FUNCTION public.immutable_usage();
CREATE TRIGGER decisions_no_truncate BEFORE TRUNCATE ON deepseek_offline.decisions
 FOR EACH STATEMENT EXECUTE FUNCTION public.ds_storage_guard_truncate();
CREATE TRIGGER offline_cost_immutable BEFORE UPDATE OR DELETE ON public.cost_evaluations
 FOR EACH ROW EXECUTE FUNCTION public.immutable_usage();
CREATE TRIGGER offline_cost_no_truncate BEFORE TRUNCATE ON public.cost_evaluations
 FOR EACH STATEMENT EXECUTE FUNCTION public.ds_storage_guard_truncate();

-- One lock for this experiment, before the legacy admin/event locks. This
-- deliberately trades throughput for deterministic activation/reprice ordering.
CREATE FUNCTION deepseek_offline.lock_gate() RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 IF current_setting('transaction_isolation') <> 'read committed' THEN
  RAISE EXCEPTION 'deepseek_offline_read_committed_required';
 END IF;
 PERFORM pg_advisory_xact_lock(91827644);
END $$;

-- Evaluate exactly the same PR #16 oracle, using only PR #17 stored evidence
-- and the last authorized decisions; never read billing time from the envelope.
CREATE FUNCTION deepseek_offline.evaluate(eid uuid) RETURNS jsonb
 LANGUAGE plpgsql VOLATILE SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
DECLARE ev telemetry_events%ROWTYPE; base deepseek_billing_attestations%ROWTYPE;
 ed deepseek_offline.decisions%ROWTYPE; rd deepseek_offline.decisions%ROWTYPE;
 rate deepseek_rate_versions%ROWTYPE; sched deepseek_schedule_versions%ROWTYPE;
 cal deepseek_calendar_versions%ROWTYPE; imp deepseek_catalog_imports%ROWTYPE;
 evidence jsonb; catalog jsonb; version jsonb; result jsonb; stamp timestamptz;
 provenance jsonb:='{}'::jsonb;
BEGIN
 SELECT * INTO STRICT ev FROM telemetry_events WHERE event_id=eid;
 -- The preview already performs strict token/semantics checks before evidence.
 result:=deepseek_offline.deepseek_pricing_preview(ev.envelope,NULL,NULL);
 IF result->>'status' <> 'unpriced' OR result->>'reason' <> 'billing_time_not_verified' THEN
  RETURN result;
 END IF;
 SELECT * INTO base FROM deepseek_billing_attestations WHERE event_id=eid;
 IF NOT FOUND THEN RETURN result; END IF;
 SELECT * INTO ed FROM deepseek_offline.decisions WHERE event_id=eid ORDER BY sequence_id DESC LIMIT 1;
 IF NOT FOUND THEN RETURN deepseek_offline.ds_preview_unknown('unpriced','event_review_missing'); END IF;
 provenance:=jsonb_build_object('event_action_id',ed.action_id,'base_attestation_sha256',base.evidence_sha256);
 IF ed.action='revoke' THEN
  RETURN deepseek_offline.ds_preview_unknown('unpriced','event_evidence_revoked')||provenance;
 END IF;
 evidence:=base.payload||jsonb_build_object('billing_timestamp',ed.payload#>'{evidence,billing_timestamp}',
  'evidence_sha256',ed.payload#>'{evidence,billing_evidence_sha256}');
 stamp:=ds_storage_timestamp(evidence->'billing_timestamp');
 provenance:=provenance||jsonb_build_object('billing_timestamp',evidence->'billing_timestamp',
  'billing_evidence_sha256',evidence->'evidence_sha256',
  'token_evidence_sha256',ed.payload#>'{evidence,token_evidence_sha256}');
 SELECT r.* INTO rate FROM deepseek_rate_versions r JOIN deepseek_rate_models m USING(version_id)
  WHERE m.model_id=base.model_id AND m.validity @> stamp;
 IF NOT FOUND THEN
  RETURN deepseek_offline.ds_preview_unknown('unpriced','no_unique_price_version')||provenance;
 END IF;
 SELECT * INTO rd FROM deepseek_offline.decisions WHERE version_id=rate.version_id
  ORDER BY sequence_id DESC LIMIT 1;
 provenance:=provenance||jsonb_build_object('version_id',rate.version_id,'rate_action_id',rd.action_id,
  'import_id',rate.import_id,'schedule_id',rate.schedule_id,'pricing_evidence_sha256',rate.evidence_sha256);
 IF NOT FOUND OR rd.action='revoke' THEN
  RETURN deepseek_offline.ds_preview_unknown('unpriced','rate_not_active')||provenance;
 END IF;
 SELECT * INTO STRICT sched FROM deepseek_schedule_versions WHERE schedule_id=rate.schedule_id;
 SELECT * INTO STRICT cal FROM deepseek_calendar_versions WHERE calendar_id=sched.calendar_id;
 SELECT * INTO STRICT imp FROM deepseek_catalog_imports WHERE import_id=rate.import_id;
 version:=rate.payload;
 IF rd.action='correct' THEN
  version:=version||jsonb_build_object('peak',rd.payload#>'{evidence,peak}',
    'off_peak',rd.payload#>'{evidence,off_peak}');
 END IF;
 catalog:=jsonb_set(imp.payload->'catalog','{versions}',jsonb_build_array(version));
 provenance:=provenance||jsonb_build_object('calendar_id',cal.calendar_id,
  'calendar_evidence_sha256',cal.evidence_sha256,'rule_version',sched.rule_version,
  'rate_review',rd.payload->'evidence','rate_review_sha256',rd.payload->'review_sha256',
  'event_review_sha256',ed.payload->'review_sha256');
 RETURN deepseek_offline.deepseek_pricing_preview(ev.envelope,evidence,catalog)||provenance;
EXCEPTION WHEN data_exception THEN
 RETURN deepseek_offline.ds_preview_unknown('unpriced','invalid_stored_evidence');
END $$;

-- Both legacy paths insert into the same cost ledger. The BEFORE INSERT hook
-- evaluates DeepSeek only; it leaves other providers and the GPT-6.2 gate alone.
CREATE FUNCTION deepseek_offline.evaluate_revision() RETURNS trigger LANGUAGE plpgsql
 SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
DECLARE provider text; evaluation jsonb;
BEGIN
 SELECT envelope->>'model_provider' INTO provider FROM telemetry_events WHERE event_id=NEW.event_id;
 IF provider IS DISTINCT FROM 'deepseek' THEN RETURN NEW; END IF;
 PERFORM deepseek_offline.lock_gate();
 evaluation:=deepseek_offline.evaluate(NEW.event_id);
 NEW.status:=evaluation->>'status'; NEW.amount:=(evaluation->>'amount')::numeric;
 NEW.currency:=CASE WHEN NEW.status='priced' THEN 'USD' END;
 NEW.price_id:=NULL;
 NEW.calculator_version:='deepseek-offline-stage3-v1';
 NEW.assumptions:=NEW.assumptions||jsonb_build_object('deepseek',evaluation,'synthetic_only',true);
 RETURN NEW;
END $$;
CREATE TRIGGER offline_deepseek_evaluation BEFORE INSERT ON public.cost_evaluations
 FOR EACH ROW EXECUTE FUNCTION deepseek_offline.evaluate_revision();

-- Keep the real PR #17 ingest/reprice transaction and idempotency logic. Only
-- wrap them to take the gate lock before any legacy event/admin locks.
ALTER FUNCTION public.ingest_events(jsonb,uuid,boolean,boolean) RENAME TO ds_offline_ingest_base;
ALTER FUNCTION public.reprice_events(jsonb,boolean) RENAME TO ds_offline_reprice_base;
CREATE FUNCTION public.ingest_events(items jsonb,bound_device uuid,can_register boolean,
 allow_examples boolean DEFAULT false) RETURNS jsonb LANGUAGE plpgsql
 SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
BEGIN
 PERFORM deepseek_offline.lock_gate();
 RETURN public.ds_offline_ingest_base(items,bound_device,can_register,allow_examples);
END $$;
CREATE FUNCTION public.reprice_events(request jsonb,allow_examples boolean DEFAULT false)
 RETURNS jsonb LANGUAGE plpgsql SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
BEGIN
 PERFORM deepseek_offline.lock_gate();
 RETURN public.ds_offline_reprice_base(request,allow_examples);
END $$;
REVOKE ALL ON FUNCTION public.ds_offline_ingest_base(jsonb,uuid,boolean,boolean),
 public.ds_offline_reprice_base(jsonb,boolean),public.ingest_events(jsonb,uuid,boolean,boolean),
 public.reprice_events(jsonb,boolean) FROM PUBLIC;

-- Private commit step, called only after apply_decision validates and locks.
-- The optional stage 4B experiment replaces this step, not the validation.
CREATE FUNCTION deepseek_offline.commit_decision(request jsonb,aid uuid,prior_id uuid,
 vid text,eid uuid,act text) RETURNS jsonb LANGUAGE plpgsql
 SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
DECLARE affected_ids uuid[]; n integer;
BEGIN
 -- Bound the explicit mutation before inserting the decision. Never partly
 -- invalidate; roll back the entire decision on a conflict or large scope.
 SELECT ARRAY(SELECT c.event_id FROM current_cost_evaluations c
   WHERE c.status='priced' AND ((vid IS NOT NULL AND c.assumptions#>>'{deepseek,version_id}'=vid)
    OR (eid IS NOT NULL AND c.event_id=eid)) ORDER BY c.event_id LIMIT 10001) INTO affected_ids;
 IF act='activate' THEN affected_ids:=ARRAY[]::uuid[]; END IF;
 n:=cardinality(affected_ids);
 IF n>10000 THEN RAISE EXCEPTION 'offline_decision_scope_too_large'; END IF;
 INSERT INTO deepseek_offline.decisions(action_id,previous_action_id,version_id,event_id,action,payload,affected)
 VALUES(aid,prior_id,vid,eid,act,request,n);
 INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,amount,currency,price_id,assumptions)
 SELECT c.event_id,c.revision+1,aid,c.metric,'unpriced',NULL,NULL,NULL,
  jsonb_build_object('text_only',true,'reasoning_in_output',true,'offline_decision_id',aid)
 FROM current_cost_evaluations c WHERE c.event_id=ANY(affected_ids) ORDER BY c.event_id;
 RETURN jsonb_build_object('affected',n,'duplicate',false);
END $$;

-- Explicit operator action. Activation never backfills. A correction/revocation
-- atomically appends revisions for currently priced affected events. Historical
-- revisions remain immutable, reports/budget read the existing current view.
CREATE FUNCTION deepseek_offline.apply_decision(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql SET search_path=pg_catalog,public,deepseek_offline,pg_temp AS $$
DECLARE aid uuid; prior_id uuid; vid text; eid uuid; act text; evidence jsonb;
 old deepseek_offline.decisions%ROWTYPE; last_decision deepseek_offline.decisions%ROWTYPE;
 base deepseek_billing_attestations%ROWTYPE; item jsonb;
BEGIN
 IF NOT ds_storage_exact_object(request,ARRAY['schema_version','scope','action_id','previous_action_id',
  'version_id','event_id','action','review_sha256','evidence'])
  OR request->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR request->>'scope' IS DISTINCT FROM 'synthetic_offline_only'
  OR NOT ds_storage_uuid(request->'action_id') OR NOT ds_storage_digest(request->'review_sha256')
  OR (request->'previous_action_id'<>'null'::jsonb AND NOT ds_storage_uuid(request->'previous_action_id'))
  OR (request->'event_id'<>'null'::jsonb AND NOT ds_storage_uuid(request->'event_id'))
  OR (request->'version_id'<>'null'::jsonb AND NOT ds_storage_identifier(request->'version_id'))
  OR (request->>'action') IS NULL OR request->>'action' NOT IN ('activate','correct','revoke')
 THEN RAISE EXCEPTION 'invalid_offline_decision'; END IF;
 aid:=(request->>'action_id')::uuid; prior_id:=(request->>'previous_action_id')::uuid;
 vid:=request->>'version_id'; eid:=(request->>'event_id')::uuid; act:=request->>'action';
 evidence:=request->'evidence';
 IF (vid IS NULL)=(eid IS NULL) THEN RAISE EXCEPTION 'invalid_offline_target'; END IF;
 PERFORM deepseek_offline.lock_gate();
 SELECT * INTO old FROM deepseek_offline.decisions WHERE action_id=aid;
 IF FOUND THEN
  IF old.payload IS DISTINCT FROM request THEN RAISE EXCEPTION 'offline_action_id_conflict'; END IF;
  RETURN jsonb_build_object('affected',old.affected,'duplicate',true);
 END IF;
 SELECT * INTO last_decision FROM deepseek_offline.decisions d
  WHERE (vid IS NOT NULL AND d.version_id=vid) OR (eid IS NOT NULL AND d.event_id=eid)
  ORDER BY sequence_id DESC LIMIT 1;
 IF last_decision.action_id IS DISTINCT FROM prior_id
  OR (act='activate' AND last_decision.action_id IS NOT NULL)
  OR (act<>'activate' AND (last_decision.action_id IS NULL OR last_decision.action='revoke'))
 THEN RAISE EXCEPTION 'offline_stale_or_invalid_transition'; END IF;
 IF vid IS NOT NULL THEN
  IF NOT EXISTS(SELECT 1 FROM deepseek_rate_versions WHERE version_id=vid) THEN
   RAISE EXCEPTION 'offline_rate_missing'; END IF;
 ELSE
  -- Stage 2 attestation obtains only the event lock; no reverse gate lock.
  PERFORM pg_advisory_xact_lock(hashtextextended(eid::text,0));
  SELECT * INTO base FROM deepseek_billing_attestations WHERE event_id=eid;
  IF NOT FOUND THEN RAISE EXCEPTION 'offline_attestation_missing'; END IF;
 END IF;
 IF act='revoke' THEN
  IF evidence IS DISTINCT FROM 'null'::jsonb THEN RAISE EXCEPTION 'invalid_revocation'; END IF;
 ELSIF vid IS NOT NULL THEN
  IF NOT ds_storage_exact_object(evidence,CASE WHEN act='correct' THEN
    ARRAY['billing_rule_sha256','calendar_rule_sha256','token_rule_sha256','peak','off_peak']
    ELSE ARRAY['billing_rule_sha256','calendar_rule_sha256','token_rule_sha256'] END)
   OR NOT ds_storage_digest(evidence->'billing_rule_sha256')
   OR NOT ds_storage_digest(evidence->'calendar_rule_sha256')
   OR NOT ds_storage_digest(evidence->'token_rule_sha256')
  THEN RAISE EXCEPTION 'invalid_rate_review'; END IF;
  IF act='correct' THEN
   FOR item IN SELECT value FROM jsonb_array_elements(jsonb_build_array(evidence->'peak',evidence->'off_peak')) LOOP
    IF NOT ds_storage_exact_object(item,ARRAY['cache_hit','cache_miss','output']) THEN
     RAISE EXCEPTION 'invalid_rate_correction'; END IF;
    PERFORM ds_storage_rate(item->'cache_hit'),ds_storage_rate(item->'cache_miss'),ds_storage_rate(item->'output');
   END LOOP;
  END IF;
 ELSE
  IF NOT ds_storage_exact_object(evidence,ARRAY['billing_timestamp','billing_evidence_sha256','token_evidence_sha256'])
   OR NOT ds_storage_digest(evidence->'billing_evidence_sha256')
   OR NOT ds_storage_digest(evidence->'token_evidence_sha256') THEN
   RAISE EXCEPTION 'invalid_event_review'; END IF;
  IF act='activate' AND (evidence->'billing_timestamp' IS DISTINCT FROM base.payload->'billing_timestamp'
   OR evidence->>'billing_evidence_sha256' IS DISTINCT FROM base.evidence_sha256) THEN
   RAISE EXCEPTION 'offline_attestation_conflict'; END IF;
  PERFORM ds_storage_timestamp(evidence->'billing_timestamp');
 END IF;
 RETURN deepseek_offline.commit_decision(request,aid,prior_id,vid,eid,act);
END $$;
REVOKE ALL ON ALL TABLES IN SCHEMA deepseek_offline FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA deepseek_offline FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA deepseek_offline FROM PUBLIC;
