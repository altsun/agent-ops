import {neon} from '@neondatabase/serverless';
import type {Pool, PoolClient} from 'pg';
import {admittedDashboardSql,unwrapDashboardRows} from './dashboard-admission.mjs';
import {DASHBOARD_MAX_PAGE,DASHBOARD_PAGE_SIZE} from '../../dashboard/report-policy.mjs';

export type Row = Record<string, unknown>;
export interface Database {
  query(sql: string, params: unknown[]): Promise<Row[]>;
  dashboardQuery?(sql: string, params: unknown[]): Promise<Row[]>;
}
const dashboardTimeout = "SET LOCAL statement_timeout = '4000ms'";
export async function dashboardQuery(db: Database, text: string, params: unknown[]): Promise<Row[]> {
  if (!db.dashboardQuery) throw Error('dashboard_transaction_required');
  return db.dashboardQuery(text,params);
}
export function neonDatabase(url: string): Database {
  const sql = neon(url);
  return {query: async (text, params) => await sql.query(text, params) as Row[]};
}

export function neonDashboardDatabase(url: string): Database {
  const sql = neon(url);
  return {
    ...neonDatabase(url),
    dashboardQuery: async (text, params) => {
      const [, rows] = await sql.transaction(
        tx => [tx.query(dashboardTimeout), tx.query(admittedDashboardSql(text), params)], {readOnly:true},
      );
      return unwrapDashboardRows(rows as Row[]) as Row[];
    },
  };
}

export async function beginReadOnlyDashboardTransaction(
  client: PoolClient, verifyReadOnly?: (client: PoolClient) => Promise<void>,
): Promise<void> {
  await client.query('BEGIN READ ONLY');
  // The server, not client startup options, sets the mode on this pinned
  // backend. The caller must roll back and release on any failure.
  if (verifyReadOnly) await verifyReadOnly(client);
  await client.query(dashboardTimeout);
}

export function tcpDatabase(pool: Pool, verifyReadOnly?: (client: PoolClient) => Promise<void>): Database {
  return {
    query: async (text, params) => (await pool.query(text,params)).rows,
    dashboardQuery: async (text,params) => {
      const client = await pool.connect();
      let broken: Error|boolean = false;
      try {
        await beginReadOnlyDashboardTransaction(client,verifyReadOnly);
        const {rows} = await client.query(admittedDashboardSql(text),params);
        const result = unwrapDashboardRows(rows) as Row[];
        await client.query('COMMIT');
        return result;
      } catch (error) {
        try { await client.query('ROLLBACK'); } catch { broken = true; }
        throw error;
      } finally { client.release(broken); }
    },
  };
}

export type Group = 'project'|'device'|'model'|'day'|'config_revision';
export interface Report {
  from: string; to: string; metric: string; group: Group; timezone: string;
  project: string|null; device: string|null;
}
const columns: Record<Group,string> = {
    project:'e.project_id::text', device:'e.device_id::text', model:"e.envelope->>'model'",
    day:"to_char(e.occurred_at AT TIME ZONE $4,'YYYY-MM-DD')",
    config_revision:"e.envelope->>'config_revision'"
  };

export async function costReport(db: Database, p: Report): Promise<Row[]> {
  return db.query(`SELECT ${columns[p.group]} AS group_key, c.currency,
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


// The dashboard runs separate lean queries; legacy CLI SQL remains unchanged.
type DashboardWindow = {from:string; to:string; group:'model'|'project'|'day'; timezone:string; page:number;
  metric?:'api_equivalent'|'api_estimate'};
export async function dashboardReport(db: Database, kind: 'usage'|'costs', p: DashboardWindow): Promise<Row> {
  const {group,page} = p;
  const metric = p.metric ?? 'api_equivalent';
  if (metric !== 'api_equivalent' && metric !== 'api_estimate') throw Error('dashboard_metric');
  if (!Number.isSafeInteger(page) || page < 1 || page > DASHBOARD_MAX_PAGE) throw Error('dashboard_page');
  const column = group === 'day' ? "to_char(e.occurred_at AT TIME ZONE $3,'YYYY-MM-DD')" : columns[group];
  const usage = kind === 'usage';
  const groupOrder = usage ? 'group_key COLLATE "C" NULLS LAST' :
    'group_key COLLATE "C" NULLS LAST,currency COLLATE "C" NULLS LAST';
  const measures = usage ? `count(*) AS usage_events, sum(e.input_tokens) AS input_tokens,
      sum(e.output_tokens) AS output_tokens` : `c.currency,
      count(*) FILTER (WHERE c.status='priced') AS priced_events,
      count(*) FILTER (WHERE c.status IS DISTINCT FROM 'priced') AS unpriced_events,
      sum(c.amount) AS known_amount`;
  // An event with no applicable cost evaluation counts as unpriced, not zero cost.
  // The current evaluation view contains at most one row per event.
  const join = usage ? '' : `LEFT JOIN current_cost_evaluations c
      ON c.event_id=e.event_id AND (c.metric=$7 OR c.metric IS NULL)`;
  const detail = usage ? `group_key, p.slug AS project_label, usage_events::text AS usage_events,
      input_tokens::text AS input_tokens, output_tokens::text AS output_tokens` :
    `group_key, p.slug AS project_label, currency, known_amount::text AS known_amount,
      priced_events::text AS priced_events, unpriced_events::text AS unpriced_events`;
  const totals = usage ? `jsonb_build_object('usage_events',coalesce(sum(usage_events),0)::text,
      'input_tokens',sum(input_tokens)::text,'output_tokens',sum(output_tokens)::text)` :
    `jsonb_build_object('unpriced_events',coalesce(sum(unpriced_events),0)::text)`;
  const params: unknown[]=[p.from,p.to,p.timezone,DASHBOARD_PAGE_SIZE+1,(page-1)*DASHBOARD_PAGE_SIZE,group==='project'];
  if (!usage) params.push(metric);
  const [result] = await dashboardQuery(db,`WITH grouped AS MATERIALIZED (
    SELECT ${column} AS group_key, ${measures}
    FROM telemetry_events e ${join}
    WHERE e.occurred_at >= $1::timestamptz AND e.occurred_at < $2::timestamptz
      AND $3::text IS NOT NULL AND e.event_kind='model.request.finished'
    GROUP BY ${usage ? '1' : '1,2'}
  ), paged AS (
    SELECT * FROM grouped ORDER BY ${groupOrder} LIMIT $4 OFFSET $5
  ), visible AS (
    SELECT ${detail} FROM paged
    LEFT JOIN projects p ON p.id=CASE WHEN $6::boolean THEN paged.group_key::uuid END
  )
  SELECT (SELECT ${totals} FROM grouped) AS totals,
    coalesce((SELECT jsonb_agg(to_jsonb(visible) ORDER BY ${groupOrder}) FROM visible),'[]'::jsonb) AS rows`,
    params);
  if (!result || !Array.isArray(result.rows) || result.rows.length > DASHBOARD_PAGE_SIZE+1) throw Error('dashboard_result');
  return {page,has_more:result.rows.length>DASHBOARD_PAGE_SIZE,totals:result.totals,rows:result.rows.slice(0,DASHBOARD_PAGE_SIZE)};
}
