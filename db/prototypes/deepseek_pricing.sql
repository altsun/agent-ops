-- OFFLINE PREVIEW ONLY. Never load from db/migrations or production ingestion.
-- All objects are connection-local. Evidence is a trusted external operator input,
-- not a field accepted from telemetry. PostgreSQL NUMERIC is authoritative.
CREATE TEMP TABLE IF NOT EXISTS deepseek_preview_session (unused boolean);

CREATE OR REPLACE FUNCTION pg_temp.ds_preview_timestamp(v text)
RETURNS timestamptz LANGUAGE plpgsql STABLE AS $$
BEGIN
 IF v IS NULL OR v !~ '^\d{4}-\d{2}-\d{2}T([01]\d|2[0-3]):[0-5]\d:[0-5]\d(\.\d{1,6})?(Z|[+-]((0\d|1[0-3]):[0-5]\d|14:00))$'
    OR right(v,6)='-00:00'
 THEN RETURN NULL; END IF;
 RETURN v::timestamptz;
EXCEPTION WHEN data_exception THEN RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.ds_preview_date(v text)
RETURNS date LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
 IF v IS NULL OR v !~ '^\d{4}-\d{2}-\d{2}$' THEN RETURN NULL; END IF;
 RETURN v::date;
EXCEPTION WHEN data_exception THEN RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.ds_preview_tokens(v jsonb)
RETURNS bigint LANGUAGE plpgsql IMMUTABLE AS $$
BEGIN
 IF jsonb_typeof(v) IS DISTINCT FROM 'number' OR v::text !~ '^(0|[1-9][0-9]*)$'
 THEN RETURN NULL; END IF;
 IF v::text::numeric > 9007199254740991 THEN RETURN NULL; END IF;
 RETURN v::text::bigint;
EXCEPTION WHEN data_exception THEN RETURN NULL;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.ds_preview_rate(v jsonb)
RETURNS numeric LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE s text:=v #>> '{}';
BEGIN
 IF jsonb_typeof(v) IS DISTINCT FROM 'string' OR s !~ '^(0|[1-9][0-9]{0,17})(\.[0-9]{1,12})?$'
 THEN RETURN NULL; END IF;
 RETURN s::numeric;
END $$;

CREATE OR REPLACE FUNCTION pg_temp.ds_preview_unknown(st text, why text)
RETURNS jsonb LANGUAGE sql IMMUTABLE AS $$
 SELECT jsonb_build_object('status',st,'reason',why,'amount',NULL);
$$;

CREATE OR REPLACE FUNCTION pg_temp.deepseek_pricing_preview(e jsonb, evidence jsonb, catalog jsonb)
RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE
 u jsonb:=e->'usage'; model text:=e->>'model';
 inp bigint; cached bigint; outp bigint; writes bigint; reasoning bigint;
 at_time timestamptz; verified timestamptz; lo timestamptz; hi timestamptz;
 v jsonb; price jsonb; matches integer:=0; cal jsonb; pair jsonb;
 local_time timestamp; d date; first_day date; last_day date; h_lo date; h_hi date;
 holiday boolean:=false; band text; rates jsonb; hit numeric; miss numeric; out_rate numeric;
 amount numeric(38,12);
BEGIN
 IF e->>'event_kind' IS DISTINCT FROM 'model.request.finished' OR e->>'billing_mode'='unknown' THEN
  RETURN pg_temp.ds_preview_unknown('not_applicable','not_metered_request');
 END IF;
 IF e->>'model_provider' IS DISTINCT FROM 'deepseek' OR e->>'billing_mode' IS DISTINCT FROM 'api_metered' THEN
  RETURN pg_temp.ds_preview_unknown('unpriced','provider_or_billing_not_supported');
 END IF;
 IF model IS NULL OR model NOT IN ('deepseek-flash','deepseek-v4-flash','deepseek-v4-flash-vision-exp','deepseek-v4-pro') THEN
  RETURN pg_temp.ds_preview_unknown('unpriced','unknown_model');
 END IF;
 IF jsonb_typeof(u) IS DISTINCT FROM 'object' OR u->>'semantics' IS DISTINCT FROM 'attempt_delta'
  OR u->>'quality' IS NULL OR u->>'quality' NOT IN ('reported','derived') THEN
  RETURN pg_temp.ds_preview_unknown('insufficient_usage','usage_not_attempt_delta');
 END IF;
 inp:=pg_temp.ds_preview_tokens(u->'input_tokens'); cached:=pg_temp.ds_preview_tokens(u->'cached_input_tokens');
 outp:=pg_temp.ds_preview_tokens(u->'output_tokens'); writes:=pg_temp.ds_preview_tokens(u->'cache_write_input_tokens');
 reasoning:=pg_temp.ds_preview_tokens(u->'reasoning_output_tokens');
 IF inp IS NULL OR cached IS NULL OR outp IS NULL OR writes IS DISTINCT FROM 0 OR cached>inp
  OR (u->'reasoning_output_tokens' IS NOT NULL AND u->'reasoning_output_tokens'<>'null'::jsonb
     AND (reasoning IS NULL OR reasoning>outp)) THEN
  RETURN pg_temp.ds_preview_unknown('insufficient_usage','missing_or_unsupported_token_breakdown');
 END IF;
 at_time:=pg_temp.ds_preview_timestamp(evidence->>'billing_timestamp');
 IF jsonb_typeof(evidence) IS DISTINCT FROM 'object' OR nullif(e->>'event_id','') IS NULL
  OR evidence->>'event_id' IS DISTINCT FROM e->>'event_id' OR evidence->>'model' IS DISTINCT FROM model
  OR evidence->>'model_provider' IS DISTINCT FROM 'deepseek'
  OR evidence->>'source' IS DISTINCT FROM 'operator_reviewed_provider_billing_time' OR at_time IS NULL THEN
  RETURN pg_temp.ds_preview_unknown('unpriced','billing_time_not_verified');
 END IF;
 verified:=pg_temp.ds_preview_timestamp(catalog->>'verified_at');
 IF catalog->'schema_version' IS DISTINCT FROM '1'::jsonb OR catalog->'prototype_only' IS DISTINCT FROM 'true'::jsonb
  OR catalog->>'currency' IS DISTINCT FROM 'USD' OR catalog->>'unit' IS DISTINCT FROM 'per_million_tokens'
  OR verified IS NULL OR jsonb_typeof(catalog->'versions') IS DISTINCT FROM 'array' THEN
  RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog');
 END IF;
 FOR v IN SELECT value FROM jsonb_array_elements(catalog->'versions') LOOP
  lo:=pg_temp.ds_preview_timestamp(v->>'effective_from'); hi:=pg_temp.ds_preview_timestamp(v->>'effective_to');
  IF lo IS NULL OR hi IS NULL OR lo<verified OR hi<=lo OR nullif(v->>'version_id','') IS NULL
    OR jsonb_typeof(v->'models') IS DISTINCT FROM 'array' THEN
   RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog');
  END IF;
  IF (v->'models') ? model AND lo<=at_time AND at_time<hi THEN
   matches:=matches+1; price:=v;
  END IF;
 END LOOP;
 IF matches<>1 THEN RETURN pg_temp.ds_preview_unknown('unpriced','no_unique_price_version'); END IF;
 cal:=catalog->'calendar'; local_time:=at_time AT TIME ZONE 'Asia/Shanghai'; d:=local_time::date;
 first_day:=pg_temp.ds_preview_date(cal->>'coverage_from'); last_day:=pg_temp.ds_preview_date(cal->>'coverage_to');
 IF cal->>'timezone' IS DISTINCT FROM 'Asia/Shanghai' OR nullif(cal->>'calendar_id','') IS NULL
  OR first_day IS NULL OR last_day IS NULL OR first_day>=last_day
  OR jsonb_typeof(cal->'holidays_inclusive') IS DISTINCT FROM 'array' THEN
  RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog');
 END IF;
 IF d<first_day OR d>=last_day THEN RETURN pg_temp.ds_preview_unknown('unpriced','calendar_not_covered'); END IF;
 FOR pair IN SELECT value FROM jsonb_array_elements(cal->'holidays_inclusive') LOOP
  IF jsonb_typeof(pair) IS DISTINCT FROM 'array' THEN RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog'); END IF;
  IF jsonb_array_length(pair)<>2 THEN RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog'); END IF;
  h_lo:=pg_temp.ds_preview_date(pair->>0); h_hi:=pg_temp.ds_preview_date(pair->>1);
  IF h_lo IS NULL OR h_hi IS NULL OR h_lo<first_day OR h_hi<h_lo OR h_hi>=last_day THEN
   RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog');
  END IF;
  holiday:=holiday OR d BETWEEN h_lo AND h_hi;
 END LOOP;
 band:=CASE WHEN extract(isodow FROM local_time)<=5 AND NOT holiday
  AND (local_time::time>=time '09:00' AND local_time::time<time '12:00'
    OR local_time::time>=time '14:00' AND local_time::time<time '18:00') THEN 'peak' ELSE 'off_peak' END;
 rates:=price->band;
 hit:=pg_temp.ds_preview_rate(rates->'cache_hit'); miss:=pg_temp.ds_preview_rate(rates->'cache_miss');
 out_rate:=pg_temp.ds_preview_rate(rates->'output');
 IF hit IS NULL OR miss IS NULL OR out_rate IS NULL THEN RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog'); END IF;
 amount:=((inp-cached)*miss+cached*hit+outp*out_rate)*0.000001::numeric;
 RETURN jsonb_build_object('status','priced','reason','token_only_estimate','amount',amount::text,
  'currency','USD','metric','api_estimate','version_id',price->>'version_id','calendar_id',cal->>'calendar_id','band',band);
EXCEPTION WHEN data_exception THEN
 RETURN pg_temp.ds_preview_unknown('unpriced','invalid_catalog');
END $$;
