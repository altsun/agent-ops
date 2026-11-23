import eventValidator from './validation/telemetry-event.cjs';
import expenseValidator from './validation/expense-import.cjs';
import pricingValidator from './validation/pricing-import.cjs';
import budgetValidator from './validation/budget-import.cjs';
import repriceValidator from './validation/reprice-request.cjs';
import type {Database} from './database.js';

type Validator = (value: unknown)=>boolean;
const imports: Record<string,{validator:Validator;kind:string;field:string}> = {
  '/v1/expenses/import':{validator:expenseValidator,kind:'expenses',field:'expenses'},
  '/v1/pricing/import':{validator:pricingValidator,kind:'pricing',field:'prices'},
  '/v1/budgets/import':{validator:budgetValidator,kind:'budgets',field:'budgets'}
};
export const managementWrites = [...Object.keys(imports),'/v1/costs/reprice',
  '/v1/pricing/attest'];
const reply=(v: unknown,s=200)=>Response.json(v,{status:s});
export async function managementWrite(path: string, body: unknown, db: ()=>Database,
  test: boolean): Promise<Response> {
  const spec=imports[path];
  if(spec) {
    if(!spec.validator(body)) return reply({code:'invalid_import'},400);
    const items=(body as Record<string,unknown[]>)[spec.field]!;
    if(spec.kind==='pricing' && items.some(item=>{
      const source=new URL((item as {source_url:string}).source_url);
      return !!source.username || !!source.password;
    })) return reply({code:'invalid_price_source'},400);
    const rows=await db().query('SELECT import_admin($1,$2::jsonb,$3::boolean) AS result',
      [spec.kind,JSON.stringify(items),test]);
    return reply(rows[0]!.result);
  }
  if(path==='/v1/pricing/attest') {
    // A privileged operator must compare this event to provider request metadata.
    // Never infer a Standard tier from a Codex hook or the model name.
    if(!body || typeof body!=='object' || Array.isArray(body))
      return reply({code:'invalid_pricing_attestation'},400);
    const a=body as Record<string,unknown>;
    const fields=['schema_version','event_id','processing_tier','verified_input_tokens',
      'verification_source','evidence_sha256'];
    if(Object.keys(a).length!==fields.length || fields.some(k=>!(k in a)) ||
      a.schema_version!==1 || typeof a.event_id!=='string' ||
      !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(a.event_id) ||
      a.processing_tier!=='standard' ||
      typeof a.verified_input_tokens!=='number' ||
      !Number.isSafeInteger(a.verified_input_tokens) ||
      a.verified_input_tokens<0 || a.verified_input_tokens>272000 ||
      a.verification_source!=='operator_reviewed_provider_request' ||
      typeof a.evidence_sha256!=='string' ||
      !/^[a-f0-9]{64}$/.test(a.evidence_sha256))
      return reply({code:'invalid_pricing_attestation'},400);
    const rows=await db().query('SELECT attest_pricing_context($1::jsonb) AS result',
      [JSON.stringify(a)]);
    return reply(rows[0]!.result);
  }
  if(!repriceValidator(body)) return reply({code:'invalid_reprice'},400);
  const p=body as {from:string;to:string};
  const span=Date.parse(p.to)-Date.parse(p.from);
  if(span<=0 || span>366*86400000) return reply({code:'invalid_range'},400);
  const rows=await db().query('SELECT reprice_events($1::jsonb,$2::boolean) AS result',
    [JSON.stringify(body),test]);
  return reply(rows[0]!.result);
}

export const managementReads=['/v1/projects','/v1/devices','/v1/expenses',
  '/v1/budgets/status','/v1/quality','/v1/events/export'];
export async function managementRead(url: URL, db: ()=>Database): Promise<Response> {
  const path=url.pathname;
  const q=url.searchParams;
  const allowed=path==='/v1/expenses'?['from','to']:
    path==='/v1/events/export'?['from','to','cursor','as_of']:[];
  if([...q.keys()].some(k=>!allowed.includes(k)||q.getAll(k).length!==1))
    return reply({code:'invalid_query'},400);
  if(path==='/v1/budgets/status') {
    const rows=await db().query('SELECT budget_status() AS result',[]);
    return reply({coverage:'received_events_only',rows:rows[0]!.result});
  }
  if(path==='/v1/projects') return reply({rows:await db().query(
    'SELECT id,slug,created_at,archived_at FROM projects ORDER BY id LIMIT 1000',[]),limit:1000});
  if(path==='/v1/devices') return reply({rows:await db().query(
    'SELECT id,created_at,last_event_at FROM devices ORDER BY id LIMIT 1000',[]),limit:1000});
  if(path==='/v1/quality') return reply({coverage:'received_events_only',rows:await db().query(`
    SELECT e.device_id::text, count(*)::text AS received_events,
      count(*) FILTER(WHERE e.event_kind='model.request.finished' AND
        (e.input_tokens IS NULL OR e.output_tokens IS NULL))::text AS missing_tokens,
      count(*) FILTER(WHERE e.envelope->>'billing_mode'='unknown')::text AS unknown_billing,
      count(*) FILTER(WHERE c.status='unpriced')::text AS unpriced,
      coalesce(jsonb_agg(DISTINCT e.envelope->>'model')
        FILTER(WHERE c.status='unpriced'),'[]') AS unpriced_models,
      max(e.received_at)::text AS last_received_at
    FROM telemetry_events e JOIN current_cost_evaluations c USING(event_id)
    GROUP BY e.device_id ORDER BY e.device_id LIMIT 1000`,[])});
  const from=q.get('from')??'', to=q.get('to')??'';
  const timestamp=/^\d{4}-\d{2}-\d{2}T.*(?:Z|[+-]\d{2}:\d{2})$/;
  const duration=Date.parse(to)-Date.parse(from);
  if(!timestamp.test(from)||!timestamp.test(to)||!Number.isFinite(duration)||
      duration<=0||duration>366*86400000) return reply({code:'invalid_range'},400);
  if(path==='/v1/expenses') return reply({metric:'actual_expense',from,to,
    rows:await db().query(`SELECT currency,category,sum(amount)::text AS amount,
      count(*)::text AS entries FROM expenses WHERE paid_at>=$1::timestamptz
      AND paid_at<$2::timestamptz GROUP BY currency,category ORDER BY currency,category`,[from,to])});
  const cursor=q.get('cursor');
  const asOf=q.get('as_of')??new Date().toISOString();
  if((cursor&&!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(cursor))||
    !timestamp.test(asOf)||!Number.isFinite(Date.parse(asOf))) return reply({code:'invalid_cursor'},400);
  const rows=await db().query(`SELECT event_id::text,envelope FROM telemetry_events
    WHERE occurred_at>=$1::timestamptz AND occurred_at<$2::timestamptz
    AND ($3::uuid IS NULL OR event_id>$3::uuid) AND received_at<=$4::timestamptz
    ORDER BY event_id LIMIT 101`,[from,to,cursor,asOf]);
  const page=rows.slice(0,100);
  return reply({schema_version:1,as_of:asOf,events:page.map(r=>r.envelope).filter(envelope=>eventValidator(envelope)),
    next_cursor:rows.length>100?page.at(-1)!.event_id:null});
}
