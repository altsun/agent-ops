import {makeDashboardAdmission} from './dashboard-admission.mjs';
import eventValidator from './validation/telemetry-event.cjs';
import requestValidator from './validation/ingest-request.cjs';
import responseValidator from './validation/ingest-response.cjs';
import {databaseIngestResults} from './database-result.js';
import dashboardValidator from './validation/dashboard-response.cjs';
import {costReport, dashboardQuery, dashboardReport, neonDashboardDatabase, neonDatabase, type Database, type Group, type Row} from './database.js';
import {DASHBOARD_PREFIX, DASHBOARD_SCOPE, DASHBOARD_TIMEZONE,
  dashboardReadPolicy} from '../../dashboard/report-policy.mjs';
import {managementReads, managementRead, managementWrites, managementWrite} from './management.js';

export interface Key {hash: string; device_id: string|null; scopes: string[]; revoked: boolean}
export interface Env {DATABASE_URL: string; TOKEN_REGISTRY: string;
  ENVIRONMENT: 'development'|'test'|'production'}
type Event = Record<string, unknown>;
const UUID = /^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/i;
const json = (value: unknown, status = 200): Response => Response.json(value, {status});
const dashboardJson = (value: unknown, status = 200): Response => {
  if (status===200 && !dashboardValidator(value)) {
    value={code:'service_unavailable'}; status=503;
  }
  return Response.json(value, {status,headers:{'cache-control':'private, no-store'}});
};
export async function digest(token: string): Promise<string> {
  const value = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(token));
  return Array.from(new Uint8Array(value), v=>v.toString(16).padStart(2,'0')).join('');
}
function equal(a: string, b: string): boolean {
  if (a.length!==64 || b.length!==64) return false;
  let diff=0; for(let i=0;i<64;i++) diff |= a.charCodeAt(i)^b.charCodeAt(i);
  return diff===0;
}
function validTimestamp(value: string): boolean {
  const match=/^(\d{4})-(\d{2})-(\d{2})T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d+)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)$/.exec(value);
  if(!match || !Number.isFinite(Date.parse(value))) return false;
  const date=new Date(0);
  date.setUTCFullYear(Number(match[1]),Number(match[2])-1,Number(match[3]));
  return date.getUTCFullYear()===Number(match[1]) &&
    date.getUTCMonth()===Number(match[2])-1 && date.getUTCDate()===Number(match[3]);
}
export function validEvent(value: unknown): value is Event {
  if (!eventValidator(value)) return false;
  const e=value as Event;
  const u=e.usage as Record<string,number|null>|null;
  if (u) for (const [a,b] of [['cached_input_tokens','input_tokens'],
    ['reasoning_output_tokens','output_tokens']]) {
    const x=u[a!], y=u[b!];
    if (x!=null && y!=null && x>y) return false;
  }
  if (u?.input_tokens!=null &&
    (u.cached_input_tokens??0)+(u.cache_write_input_tokens??0)>u.input_tokens) return false;
  return new TextEncoder().encode(JSON.stringify(e)).length<=16384;
}
async function boundedBody(request: Request): Promise<string|null> {
  if (Number(request.headers.get('content-length'))>131072) return null;
  const reader=request.body?.getReader();
  if (!reader) return '';
  const chunks: Uint8Array[]=[]; let bytes=0;
  for (;;) {
    const {done,value}=await reader.read(); if(done) break;
    bytes+=value.length;
    if(bytes>131072) {await reader.cancel(); return null;}
    chunks.push(value);
  }
  const body=new Uint8Array(bytes); let pos=0;
  for(const chunk of chunks) {body.set(chunk,pos);pos+=chunk.length;}
  return new TextDecoder('utf-8',{fatal:true}).decode(body);
}

export function createHandler(database?: Database, clock: () => Date = () => new Date()) {
  const admitDashboard = makeDashboardAdmission();
  return async (request: Request, env: Env): Promise<Response> => {
    const url=new URL(request.url);
    if(request.method==='GET' && url.pathname==='/healthz')
      return json({version:'0.1.0',status:'ok'});
    try {
      const auth=request.headers.get('authorization');
      if (!auth?.startsWith('Bearer ')) return json({code:'unauthorized'},401);
      const hash=await digest(auth.slice(7));
      const registry=JSON.parse(env.TOKEN_REGISTRY) as Key[];
      const key=registry.find(k=>!k.revoked && equal(hash,k.hash));
      if(!key) return json({code:'unauthorized'},401);
      // Lazy initialization: no DB construction/query for health, invalid auth or invalid input.
      const db=(): Database=>database??neonDatabase(env.DATABASE_URL);
      // The dashboard capability is disjoint from the existing CLI capability.
      if (key.scopes.includes(DASHBOARD_SCOPE) || url.pathname.startsWith(DASHBOARD_PREFIX)) {
        const permit = dashboardReadPolicy(request.method, url, key, clock());
        if (!permit) return dashboardJson({code:'forbidden'},403);
        return await admitDashboard(async () => {
          const reportDb = database??neonDashboardDatabase(env.DATABASE_URL);
          if (permit.kind === 'projects') {
            const rows = await dashboardQuery(reportDb,'SELECT id,slug FROM projects ORDER BY id LIMIT 1000', []);
            return dashboardJson({schema_version:1,rows: rows.map(({id,slug}) => ({id,slug})), limit:1000});
          }
          const usage = permit.kind === 'usage';
          const {from,to,group,page} = permit;
          const report = await dashboardReport(reportDb,permit.kind,{from,to,group,page,
            timezone:DASHBOARD_TIMEZONE,metric:permit.metric});
          return dashboardJson({schema_version:1,metric:usage?'usage':permit.metric,from,to,timezone:DASHBOARD_TIMEZONE,
            coverage:'received_events_only',...report});
        });
      }
      if(request.method==='POST' && managementWrites.includes(url.pathname)) {
        if(!key.scopes.includes('admin:write')) return json({code:'forbidden'},403);
        if(url.search) return json({code:'invalid_query'},400);
        if(request.headers.get('content-type')?.split(';')[0]?.trim()!=='application/json')
          return json({code:'content_type'},415);
        const body=await boundedBody(request);
        if(body===null) return json({code:'body_too_large'},413);
        let parsed: unknown;
        try {parsed=JSON.parse(body);} catch {return json({code:'invalid_json'},400);}
        return await managementWrite(url.pathname,parsed,db,env.ENVIRONMENT==='test');
      }
      if(request.method==='GET' && managementReads.includes(url.pathname)) {
        if(!key.scopes.includes('reports:read')) return json({code:'forbidden'},403);
        return await managementRead(url,db);
      }
      if(request.method==='POST' && url.pathname==='/v1/events/batch') {
        if(!key.scopes.includes('events:write') || !key.device_id)
          return json({code:'forbidden'},403);
        if(request.headers.get('content-type')?.split(';')[0]?.trim()!=='application/json')
          return json({code:'content_type'},415);
        const body=await boundedBody(request);
        if(body===null) return json({code:'body_too_large'},413);
        let parsed: unknown;
        try {parsed=JSON.parse(body);} catch {return json({code:'invalid_json'},400);}
        if(!requestValidator(parsed)) return json({code:'invalid_batch'},400);
        const batch=parsed as {batch_id: string;events: Event[]};
        const groups=new Map<string,Event[]>();
        for(const event of batch.events) {
          if(typeof event.event_id!=='string' || !UUID.test(event.event_id))
            return json({code:'invalid_event_id'},400);
          const id=event.event_id.toLowerCase();
          groups.set(id,[...(groups.get(id)??[]),event]);
        }
        const results: Row[]=[]; const valid: Event[]=[];
        for(const [id,events] of groups) {
          const first=events[0]!;
          // Stable structural comparison, never trust a client hash.
          // Deep canonical comparison retains nested usage keys (JSON stringify replacer doesn't).
          const canonical=(v: unknown): unknown=>Array.isArray(v)?v.map(canonical):
            v!==null && typeof v==='object'?Object.fromEntries(Object.entries(v)
              .sort(([a],[b])=>a.localeCompare(b)).map(([k,x])=>[k,canonical(x)])):v;
          let code: string|null=null;
          if(events.some(e=>!validEvent(e))) code='invalid_event';
          else if(events.some(e=>JSON.stringify(canonical(e))!==JSON.stringify(canonical(first))))
            code='event_id_conflict';
          else if(first.device_id!==key.device_id) code='device_mismatch';
          if(code) results.push({event_id:id,status:'rejected',code,retryable:false});
          else valid.push(first);
        }
        if(valid.length) {
          const rows=await db().query('SELECT ingest_events($1::jsonb,$2::uuid,$3::boolean,$4::boolean) AS results',
            [JSON.stringify(valid),key.device_id,key.scopes.includes('projects:register'),
              env.ENVIRONMENT==='test']);
          results.push(...databaseIngestResults(rows,valid.map(event=>event.event_id)));
        }
        const response={schema_version:1,batch_id:batch.batch_id,
          received_at:new Date().toISOString(),results};
        if(!responseValidator(response)) throw Error('database_result_contract');
        return json(response);
      }
      if(request.method==='GET' && ['/v1/costs','/v1/usage'].includes(url.pathname)) {
        if(!key.scopes.includes('reports:read')) return json({code:'forbidden'},403);
        const q=url.searchParams;
        const allowed=['from','to','metric','group_by','timezone','project_id','device_id'];
        if([...q.keys()].some(k=>!allowed.includes(k)) ||
          [...q.keys()].some(k=>q.getAll(k).length!==1)) return json({code:'invalid_query'},400);
        const from=q.get('from')??'', to=q.get('to')??'';
        const duration=Date.parse(to)-Date.parse(from);
        if(!validTimestamp(from)||!validTimestamp(to)||!Number.isFinite(duration)||duration<=0||
          duration>366*86400000) return json({code:'invalid_range'},400);
        const metric=q.get('metric')??'api_equivalent';
        if(!['api_equivalent','api_estimate'].includes(metric)) return json({code:'invalid_metric'},400);
        const group=q.get('group_by')??'project';
        if(!['project','device','model','day','config_revision'].includes(group))
          return json({code:'invalid_group'},400);
        const timezone=q.get('timezone')??'UTC';
        try {new Intl.DateTimeFormat('en',{timeZone:timezone});}
        catch {return json({code:'invalid_timezone'},400);}
        for(const field of ['project_id','device_id']) {
          if(q.has(field)&&!UUID.test(q.get(field)!)) return json({code:'invalid_filter'},400);
        }
        const rows=await costReport(db(),{from,to,metric:url.pathname==='/v1/usage'?'all':metric,
          group:group as Group,timezone,project:q.get('project_id'),device:q.get('device_id')});
        return json({metric:url.pathname==='/v1/usage'?'usage':metric,from,to,timezone,
          scope:'central',coverage:'received_events_only',
          note:'API-equivalent is a reference estimate, not subscription expense.',rows});
      }
      return json({code:'not_found'},404);
    } catch (error) {
      const message=error instanceof Error?error.message:'';
      const sqlCode=error && typeof error==='object' && 'code' in error?error.code:null;
      if(managementWrites.includes(url.pathname)) {
        if(sqlCode==='23505'||sqlCode==='23P01') return json({code:'data_conflict'},409);
        if(sqlCode==='23514'||sqlCode==='22007'||sqlCode==='22008'||sqlCode==='22003')
          return json({code:'invalid_import_values'},400);
      }
      if(['import_id_conflict','operation_id_conflict','budget_version_must_increase',
        'pricing_attestation_conflict','deepseek_activation_id_conflict',
        'deepseek_rate_already_active','deepseek_rate_not_active',
        'deepseek_calendar_conflict','deepseek_schedule_conflict',
        'deepseek_declaration_id_conflict']
        .some(code=>message===code)) return json({code:message},409);
      if(['example_price_forbidden','refund_reference_required','positive_budget_required',
        'invalid_timezone','expense_project_allocation_unsupported','estimate_currency_must_be_usd',
        'reprice_scope_too_large','pricing_attestation_ineligible',
        'invalid_pricing_attestation','deepseek_rate_missing',
        'invalid_deepseek_import','invalid_deepseek_catalog','invalid_deepseek_calendar',
        'invalid_deepseek_holiday','invalid_deepseek_version','invalid_deepseek_models',
        'invalid_deepseek_validity','invalid_deepseek_rate','invalid_deepseek_model',
        'invalid_deepseek_activation','invalid_deepseek_timestamp','invalid_deepseek_date',
        'invalid_deepseek_declaration','deepseek_project_missing']
        .some(code=>message===code)) return json({code:message},400);
      // Never return/log SQL errors, envelopes, connection strings or authorization headers.
      if(url.pathname.startsWith(DASHBOARD_PREFIX)) return dashboardJson({code:'service_unavailable'},503);
      return json({code:'service_unavailable'},503);
    }
  };
}
export default {fetch:createHandler()};
