import {neon} from '@neondatabase/serverless';

export type Row = Record<string, unknown>;
export interface Database { query(sql: string, params: unknown[]): Promise<Row[]> }
export function neonDatabase(url: string): Database {
  const sql = neon(url);
  return {query: async (text, params) => await sql.query(text, params) as Row[]};
}

export type Group = 'project'|'device'|'model'|'day'|'config_revision';
export interface Report {
  from: string; to: string; metric: string; group: Group; timezone: string;
  project: string|null; device: string|null;
}
const reportColumns: Record<Group,string> = {
    project:'e.project_id::text', device:'e.device_id::text', model:"e.envelope->>'model'",
    day:"to_char(e.occurred_at AT TIME ZONE $4,'YYYY-MM-DD')",
    config_revision:"e.envelope->>'config_revision'"
  };

export async function costReport(db: Database, p: Report): Promise<Row[]> {
  return db.query(`SELECT ${reportColumns[p.group]} AS group_key, c.currency,
    count(*)::text AS usage_events,
    count(*) FILTER(WHERE e.input_tokens IS NOT NULL AND e.output_tokens IS NOT NULL)::text
      AS usage_available_events,
    count(*) FILTER(WHERE c.status='priced')::text AS priced_events,
    count(*) FILTER(WHERE c.status<>'priced')::text AS unpriced_events,
    sum(c.amount)::text AS known_amount,
    sum(e.input_tokens)::text AS input_tokens, sum(e.output_tokens)::text AS output_tokens,
    sum(e.cached_input_tokens)::text AS cached_input_tokens,
    sum((e.envelope#>>'{usage,cache_write_input_tokens}')::bigint)::text AS cache_write_input_tokens,
    count(*) FILTER(WHERE e.cached_input_tokens IS NOT NULL)::text AS cache_read_available_events,
    count(*) FILTER(WHERE e.envelope#>>'{usage,cache_write_input_tokens}' IS NOT NULL)::text
      AS cache_write_available_events,
    count(*) FILTER(WHERE e.cached_input_tokens>0)::text AS cache_hit_events,
    sum(e.input_tokens) FILTER(WHERE e.cached_input_tokens IS NOT NULL)::text
      AS cache_read_input_tokens,
    (sum(e.cached_input_tokens) FILTER(WHERE e.input_tokens IS NOT NULL) /
      nullif(sum(e.input_tokens) FILTER(WHERE e.cached_input_tokens IS NOT NULL),0))::text
      AS cache_read_ratio,
    max(e.received_at)::text AS as_of_received_at,
    jsonb_build_object('unpriced',count(*) FILTER(WHERE c.status='unpriced')::text,
      'insufficient_usage',count(*) FILTER(WHERE c.status='insufficient_usage')::text,
      'not_applicable',count(*) FILTER(WHERE c.status='not_applicable')::text) AS reasons
    FROM telemetry_events e JOIN current_cost_evaluations c USING(event_id)
    WHERE e.occurred_at >= $1::timestamptz AND e.occurred_at < $2::timestamptz
      AND ($3='all' OR c.metric=$3 OR c.metric IS NULL)
      AND ($4::text IS NOT NULL)
      AND ($5::uuid IS NULL OR e.project_id=$5::uuid)
      AND ($6::uuid IS NULL OR e.device_id=$6::uuid)
      AND e.event_kind='model.request.finished'
    GROUP BY 1,2 ORDER BY 1,2`,[p.from,p.to,p.metric,p.timezone,p.project,p.device]);
}


// Dashboard usage measures received requests, independently of whether a
// pricing evaluation exists or which currency was used to price it.
export async function dashboardUsageReport(db: Database, p: {
  from:string; to:string; group:'model'|'project'|'day'; timezone:string;
}): Promise<Row[]> {
  const column = p.group === 'day' ? "to_char(e.occurred_at AT TIME ZONE $3,'YYYY-MM-DD')" : reportColumns[p.group];
  return db.query(`SELECT ${column} AS group_key,
    count(*)::text AS usage_events,
    sum(e.input_tokens)::text AS input_tokens, sum(e.output_tokens)::text AS output_tokens
    FROM telemetry_events e
    WHERE e.occurred_at >= $1::timestamptz AND e.occurred_at < $2::timestamptz
      AND ($3::text IS NOT NULL)
      AND e.event_kind='model.request.finished'
    GROUP BY 1 ORDER BY 1`,[p.from,p.to,p.timezone]);
}
