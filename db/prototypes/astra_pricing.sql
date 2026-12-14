-- Offline preview only. Not a migration. Load this in a disposable session.
CREATE TEMP TABLE IF NOT EXISTS astra_preview_session (unused boolean);

CREATE OR REPLACE FUNCTION pg_temp.astra_standard_cost(
    input_tokens bigint, cache_read_tokens bigint, output_tokens bigint,
    input_rate numeric, cache_read_rate numeric, output_rate numeric
)
RETURNS numeric
LANGUAGE sql IMMUTABLE STRICT
AS $$
    SELECT (
        (input_tokens - cache_read_tokens) * input_rate
        + cache_read_tokens * cache_read_rate
        + output_tokens * output_rate
    ) * 0.000001::numeric
$$;
