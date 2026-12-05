-- Storage only: no scheduled pricing is activated by this migration.
-- Refuse existing or future DeepSeek flat rates rather than silently repricing.
ALTER TABLE price_versions ADD CONSTRAINT deepseek_no_flat_price
 CHECK (model_provider <> 'deepseek');

-- Separate immutable ledger, modeled on admin_imports; the old mutable
-- ledger/reset paths must not be able to erase the new source provenance.
CREATE TABLE deepseek_catalog_imports(
 import_id uuid PRIMARY KEY,
 payload jsonb NOT NULL,
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE deepseek_calendar_versions(
 calendar_id text PRIMARY KEY CHECK (calendar_id ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$'),
 coverage daterange NOT NULL CHECK (NOT isempty(coverage) AND NOT lower_inf(coverage)
  AND NOT upper_inf(coverage) AND lower_inc(coverage) AND NOT upper_inc(coverage)
  AND isfinite(lower(coverage)) AND isfinite(upper(coverage))),
 timezone text NOT NULL CHECK (timezone='Asia/Shanghai'),
 payload jsonb NOT NULL,
 source_url text NOT NULL,
 evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[a-f0-9]{64}$'),
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE deepseek_schedule_versions(
 schedule_id text PRIMARY KEY CHECK (schedule_id ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$'),
 calendar_id text NOT NULL REFERENCES deepseek_calendar_versions,
 rule_version text NOT NULL CHECK (rule_version='beijing-weekday-v1-preview'),
 peak_windows jsonb NOT NULL CHECK (peak_windows='[["09:00","12:00"],["14:00","18:00"]]'::jsonb),
 weekends_off_peak boolean NOT NULL CHECK (weekends_off_peak),
 holidays_off_peak boolean NOT NULL CHECK (holidays_off_peak),
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE deepseek_rate_versions(
 version_id text PRIMARY KEY CHECK (version_id ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$'),
 schedule_id text NOT NULL REFERENCES deepseek_schedule_versions,
 import_id uuid NOT NULL REFERENCES deepseek_catalog_imports,
 validity tstzrange NOT NULL CHECK (NOT isempty(validity) AND NOT lower_inf(validity)
  AND NOT upper_inf(validity) AND lower_inc(validity) AND NOT upper_inc(validity)
  AND isfinite(lower(validity)) AND isfinite(upper(validity))),
 verified_at timestamptz NOT NULL CHECK (isfinite(verified_at)),
 source_url text NOT NULL,
 evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[a-f0-9]{64}$'),
 currency text NOT NULL CHECK (currency='USD'),
 unit text NOT NULL CHECK (unit='per_million_tokens'),
 -- The original exact decimal strings remain in payload; normalized NUMERIC
 -- columns allow a future evaluator to avoid floating point and JSON coercion.
 payload jsonb NOT NULL,
 peak_cache_hit numeric(30,12) NOT NULL CHECK (peak_cache_hit BETWEEN 0 AND 999999999999999999.999999999999),
 peak_cache_miss numeric(30,12) NOT NULL CHECK (peak_cache_miss BETWEEN 0 AND 999999999999999999.999999999999),
 peak_output numeric(30,12) NOT NULL CHECK (peak_output BETWEEN 0 AND 999999999999999999.999999999999),
 off_peak_cache_hit numeric(30,12) NOT NULL CHECK (off_peak_cache_hit BETWEEN 0 AND 999999999999999999.999999999999),
 off_peak_cache_miss numeric(30,12) NOT NULL CHECK (off_peak_cache_miss BETWEEN 0 AND 999999999999999999.999999999999),
 off_peak_output numeric(30,12) NOT NULL CHECK (off_peak_output BETWEEN 0 AND 999999999999999999.999999999999),
 recorded_by name NOT NULL DEFAULT current_user,
 recorded_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(version_id,validity), CHECK (verified_at<=lower(validity))
);

-- Each alias gets the same immutable range as its parent rate version. The
-- exclusion constraint is race-safe, including aliases in different catalogs.
CREATE TABLE deepseek_rate_models(
 version_id text NOT NULL,
 model_id text NOT NULL CHECK (model_id IN ('deepseek-flash','deepseek-v4-flash',
  'deepseek-v4-flash-vision-exp','deepseek-v4-pro')),
 validity tstzrange NOT NULL,
 PRIMARY KEY(version_id,model_id),
 FOREIGN KEY(version_id,validity) REFERENCES deepseek_rate_versions(version_id,validity),
 EXCLUDE USING gist(model_id WITH =,validity WITH &&)
);

CREATE TABLE deepseek_billing_attestations(
 event_id uuid PRIMARY KEY REFERENCES telemetry_events(event_id),
 model_id text NOT NULL CHECK (model_id IN ('deepseek-flash','deepseek-v4-flash',
  'deepseek-v4-flash-vision-exp','deepseek-v4-pro')),
 billing_timestamp timestamptz NOT NULL CHECK (isfinite(billing_timestamp)),
 verification_source text NOT NULL CHECK (verification_source='operator_reviewed_provider_billing_time'),
 evidence_sha256 text NOT NULL CHECK (evidence_sha256 ~ '^[a-f0-9]{64}$'),
 payload jsonb NOT NULL,
 attested_by name NOT NULL DEFAULT current_user,
 attested_at timestamptz NOT NULL DEFAULT now()
);

-- Reuse the telemetry append-only trigger for rows. The existing test seed
-- truncates telemetry_events CASCADE, so allow a harmless empty-table reset,
-- but never remove actual stored provenance through TRUNCATE (even CASCADE).
CREATE FUNCTION ds_storage_guard_truncate() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE has_rows boolean;
BEGIN
 EXECUTE format('SELECT EXISTS(SELECT 1 FROM %I.%I)',TG_TABLE_SCHEMA,TG_TABLE_NAME)
  INTO has_rows;
 IF has_rows THEN RAISE EXCEPTION 'usage_is_append_only'; END IF;
 RETURN NULL;
END $$;
DO $$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['deepseek_catalog_imports','deepseek_calendar_versions','deepseek_schedule_versions',
  'deepseek_rate_versions','deepseek_rate_models','deepseek_billing_attestations'] LOOP
  EXECUTE format('CREATE TRIGGER ds_immutable_row BEFORE UPDATE OR DELETE ON %I
    FOR EACH ROW EXECUTE FUNCTION immutable_usage()',t);
  EXECUTE format('CREATE TRIGGER ds_immutable_truncate BEFORE TRUNCATE ON %I
    FOR EACH STATEMENT EXECUTE FUNCTION ds_storage_guard_truncate()',t);
 END LOOP;
END $$;

-- Helpers enforce the same strict timestamp/rate shape as the offline preview.
-- Do not rely solely on client-side JSON Schema or implicit PostgreSQL casts.
CREATE FUNCTION ds_storage_exact_object(v jsonb, required_keys text[]) RETURNS boolean
 LANGUAGE sql IMMUTABLE AS $$
 SELECT CASE WHEN jsonb_typeof(v)='object' THEN v ?& required_keys AND (v-required_keys)='{}'::jsonb
 ELSE false END;
$$;

CREATE FUNCTION ds_storage_timestamp(v jsonb) RETURNS timestamptz
 LANGUAGE plpgsql STABLE AS $$
DECLARE s text:=v #>> '{}';
BEGIN
 IF jsonb_typeof(v) IS DISTINCT FROM 'string' OR s !~
   '^[0-9]{4}-[0-9]{2}-[0-9]{2}T([01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](\.[0-9]{1,6})?(Z|[+-]((0[0-9]|1[0-3]):[0-5][0-9]|14:00))$'
   OR right(s,6)='-00:00' THEN RAISE EXCEPTION 'invalid_deepseek_timestamp'; END IF;
 RETURN s::timestamptz;
END $$;

CREATE FUNCTION ds_storage_date(v jsonb) RETURNS date LANGUAGE plpgsql STABLE AS $$
DECLARE s text:=v #>> '{}';
BEGIN
 IF jsonb_typeof(v) IS DISTINCT FROM 'string' OR s !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'
 THEN RAISE EXCEPTION 'invalid_deepseek_date'; END IF;
 RETURN s::date;
END $$;

CREATE FUNCTION ds_storage_rate(v jsonb) RETURNS numeric LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s text:=v #>> '{}';
BEGIN
 IF jsonb_typeof(v) IS DISTINCT FROM 'string' OR s !~ '^(0|[1-9][0-9]{0,17})(\.[0-9]{1,12})?$'
 THEN RAISE EXCEPTION 'invalid_deepseek_rate'; END IF;
 RETURN s::numeric;
END $$;

CREATE FUNCTION ds_storage_identifier(v jsonb) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
 SELECT coalesce(jsonb_typeof(v)='string' AND (v #>> '{}') ~ '^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$',false);
$$;
CREATE FUNCTION ds_storage_digest(v jsonb) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
 SELECT coalesce(jsonb_typeof(v)='string' AND (v #>> '{}') ~ '^[a-f0-9]{64}$',false);
$$;
CREATE FUNCTION ds_storage_uuid(v jsonb) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
 SELECT coalesce(jsonb_typeof(v)='string' AND (v #>> '{}') ~
  '^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$',false);
$$;
CREATE FUNCTION ds_storage_url(v jsonb) RETURNS boolean LANGUAGE sql IMMUTABLE AS $$
 SELECT coalesce(jsonb_typeof(v)='string' AND length(v #>> '{}')<=512 AND (v #>> '{}') ~
  '^https://[A-Za-z0-9.-]+(:[0-9]+)?([/?][^[:space:]#]*)?$',false);
$$;

-- Admin-only SQL entry point, deliberately not exposed through HTTP or ingest.
-- Invoker privileges, not SECURITY DEFINER. Reuse the administrative import
-- lock and ledger pattern for all-or-nothing imports and exact retry semantics.
CREATE FUNCTION import_deepseek_pricing_catalog(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE c jsonb; cal jsonb; v jsonb; pair jsonb; m jsonb; prior jsonb;
 iid uuid; cid text; sid text; vid text; start_day date; end_day date;
 h_start date; h_end date; last_holiday date; verified timestamptz;
 lo timestamptz; hi timestamptz; validity_range tstzrange;
 old_cal deepseek_calendar_versions%ROWTYPE; old_sched deepseek_schedule_versions%ROWTYPE;
 n integer:=0;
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
 IF NOT ds_storage_exact_object(c,ARRAY['schema_version','prototype_only','currency','unit',
  'source_url','verified_at','versions','calendar'])
  OR c->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR c->'prototype_only' IS DISTINCT FROM 'true'::jsonb
  OR c->>'currency' IS DISTINCT FROM 'USD' OR c->>'unit' IS DISTINCT FROM 'per_million_tokens'
  OR NOT ds_storage_url(c->'source_url') OR jsonb_typeof(c->'versions') IS DISTINCT FROM 'array'
 THEN RAISE EXCEPTION 'invalid_deepseek_catalog'; END IF;
 IF jsonb_array_length(c->'versions') NOT BETWEEN 1 AND 100 THEN
  RAISE EXCEPTION 'invalid_deepseek_catalog'; END IF;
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
  IF old_sched.calendar_id IS DISTINCT FROM cid THEN RAISE EXCEPTION 'deepseek_schedule_conflict'; END IF;
 ELSE
  INSERT INTO deepseek_schedule_versions(schedule_id,calendar_id,rule_version,peak_windows,
   weekends_off_peak,holidays_off_peak) VALUES(sid,cid,'beijing-weekday-v1-preview',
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

-- The independent operator evidence is bound to an existing immutable event,
-- never inferred from its capture time or read from the telemetry envelope.
CREATE FUNCTION attest_deepseek_billing_time(request jsonb) RETURNS jsonb
 LANGUAGE plpgsql SET search_path=pg_catalog,public,pg_temp AS $$
DECLARE eid uuid; stamp timestamptz; ev telemetry_events%ROWTYPE; prior jsonb;
BEGIN
 IF NOT ds_storage_exact_object(request,ARRAY['schema_version','event_id','model_provider',
  'model','source','billing_timestamp','evidence_sha256'])
  OR request->'schema_version' IS DISTINCT FROM '1'::jsonb
  OR NOT ds_storage_uuid(request->'event_id') OR request->>'model_provider' IS DISTINCT FROM 'deepseek'
  OR jsonb_typeof(request->'model') IS DISTINCT FROM 'string'
  OR request->>'model' NOT IN ('deepseek-flash','deepseek-v4-flash',
   'deepseek-v4-flash-vision-exp','deepseek-v4-pro')
  OR request->>'source' IS DISTINCT FROM 'operator_reviewed_provider_billing_time'
  OR NOT ds_storage_digest(request->'evidence_sha256') THEN
  RAISE EXCEPTION 'invalid_deepseek_attestation'; END IF;
 eid:=(request->>'event_id')::uuid; stamp:=ds_storage_timestamp(request->'billing_timestamp');
 PERFORM pg_advisory_xact_lock(hashtextextended(eid::text,0));
 SELECT payload INTO prior FROM deepseek_billing_attestations WHERE event_id=eid;
 IF FOUND THEN
  IF prior IS DISTINCT FROM request THEN RAISE EXCEPTION 'deepseek_attestation_conflict'; END IF;
  RETURN jsonb_build_object('event_id',eid,'duplicate',true);
 END IF;
 SELECT * INTO ev FROM telemetry_events WHERE event_id=eid;
 IF NOT FOUND OR ev.event_kind IS DISTINCT FROM 'model.request.finished'
  OR ev.envelope->>'model_provider' IS DISTINCT FROM 'deepseek'
  OR ev.envelope->>'model' IS DISTINCT FROM request->>'model'
  OR ev.envelope->>'billing_mode' IS DISTINCT FROM 'api_metered' THEN
  RAISE EXCEPTION 'deepseek_attestation_ineligible'; END IF;
 INSERT INTO deepseek_billing_attestations(event_id,model_id,billing_timestamp,verification_source,
  evidence_sha256,payload) VALUES(eid,request->>'model',stamp,request->>'source',
  request->>'evidence_sha256',request);
 RETURN jsonb_build_object('event_id',eid,'duplicate',false);
END $$;

-- No new role or API route is created. Only the owner (or an explicitly
-- authorized invoker with the required table permissions) can write evidence.
REVOKE ALL ON deepseek_catalog_imports,deepseek_calendar_versions,deepseek_schedule_versions,deepseek_rate_versions,
 deepseek_rate_models,deepseek_billing_attestations FROM PUBLIC;
REVOKE ALL ON FUNCTION import_deepseek_pricing_catalog(jsonb),attest_deepseek_billing_time(jsonb)
 FROM PUBLIC;
