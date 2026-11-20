import {beforeAll,afterAll,beforeEach,describe,it,expect} from 'vitest';
import pg from 'pg';
import {readFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
import {migrate} from '../../../scripts/migrate.js';
import {createHandler,digest,type Env} from '../src/index.js';
import {batch,environment,event,seed} from './helpers.js';

const enabled=process.env.ENVIRONMENT==='test' && !!process.env.DATABASE_URL;
describe.skipIf(!enabled)('management on dedicated real PostgreSQL',()=>{
  let pool: pg.Pool; let env: Env; let handler: ReturnType<typeof createHandler>;
  beforeAll(async()=>{
    if(!new URL(process.env.DATABASE_URL!).pathname.endsWith('_test')) throw new Error('_test required');
    pool=new pg.Pool({connectionString:process.env.DATABASE_URL}); await migrate(pool);
    env=await environment();
    const keys=JSON.parse(env.TOKEN_REGISTRY);
    keys.push({hash:await digest('synthetic-admin'),device_id:null,scopes:['admin:write'],revoked:false});
    env.TOKEN_REGISTRY=JSON.stringify(keys);
    handler=createHandler({query:async(s,p)=>(await pool.query(s,p)).rows});
  });
  beforeEach(async()=>{
    await seed(pool);
    await pool.query('TRUNCATE admin_imports,expenses,budgets,budget_notifications,reprice_operations CASCADE');
  });
  afterAll(async()=>{await pool?.end();});
  const post=(path:string,body:unknown,token='synthetic-admin')=>handler(new Request(
    'http://localhost'+path,{method:'POST',headers:{'content-type':'application/json',
      authorization:'Bearer '+token},body:JSON.stringify(body)}),env);
  const get=(path:string)=>handler(new Request('http://localhost'+path,
    {headers:{authorization:'Bearer synthetic-report-token'}}),env);
  const expense={external_id:'synthetic-subscription',category:'subscription',account_alias:'test',
    currency:'VND',amount:'500000.123456789012',paid_at:'2026-11-08T00:00:00Z',
    period_start:'2026-11-01',period_end:'2026-12-01',source:'manual'};
  const budget={id:'synthetic-budget',version:1,metric:'api_equivalent',scope:{type:'global'},
    currency:'USD',period:'calendar_month',timezone:'Asia/Ho_Chi_Minh',amount:'0.020',
    notify_at_percent:[50,80,100]};

  it('separates admin permissions and validates contracts before database calls',async()=>{
    const body={schema_version:1,expenses:[expense]};
    expect((await post('/v1/expenses/import',body,'synthetic-report-token')).status).toBe(403);
    expect((await post('/v1/expenses/import',{...body,prompt:'private'})).status).toBe(400);
    expect((await post('/v1/expenses/import',{schema_version:1,expenses:[{...expense,amount:1}]})).status)
      .toBe(400);
    expect((await pool.query('SELECT count(*)::text AS n FROM expenses')).rows[0].n).toBe('0');
  });
  it('imports exact decimal expenses idempotently, detects conflicts, never sums currencies',async()=>{
    const body={schema_version:1,expenses:[expense,{...expense,external_id:'usd',currency:'USD',amount:'20'}]};
    expect((await post('/v1/expenses/import',body)).status).toBe(200);
    expect((await (await post('/v1/expenses/import',body)).json()).duplicates).toBe(2);
    expect((await post('/v1/expenses/import',{schema_version:1,expenses:[{...expense,amount:'2'}]})).status)
      .toBe(409);
    const report=await (await get('/v1/expenses?from=2026-11-01T00:00:00Z&to=2026-12-01T00:00:00Z')).json();
    expect(report.rows).toHaveLength(2);
    expect(report.rows.find((r:{currency:string})=>r.currency==='VND').amount).toBe('500000.123456789012');
  });
  it('rolls back the whole conflicting import and requires a valid refund reference',async()=>{
    await post('/v1/expenses/import',{schema_version:1,expenses:[expense]});
    const response=await post('/v1/expenses/import',{schema_version:1,expenses:[
      {...expense,external_id:'new'}, {...expense,amount:'1'}]});
    expect(response.status).toBe(409);
    expect((await pool.query('SELECT count(*)::text AS n FROM expenses')).rows[0].n).toBe('1');
    expect((await post('/v1/expenses/import',{schema_version:1,expenses:[{
      ...expense,external_id:'refund',category:'refund',amount:'-1',related_external_id:'missing'}]})).status)
      .toBe(400);
  });
  it('reprices once per operation, retains old evaluations and unknown usage',async()=>{
    const a=event({model:'synthetic-new'}), b=event({usage:null});
    await handler(batch([a,b]),env);
    await pool.query("UPDATE price_versions SET model_id='synthetic-new'");
    const body={schema_version:1,operation_id:randomUUID(),from:'2026-11-01T00:00:00Z',
      to:'2026-12-01T00:00:00Z',project_id:null};
    const response=await post('/v1/costs/reprice',body);
    expect(response.status).toBe(200);
    expect((await response.json()).affected).toBe(2);
    expect((await (await post('/v1/costs/reprice',body)).json()).duplicate).toBe(true);
    expect((await post('/v1/costs/reprice',{...body,to:'2026-11-30T00:00:00Z'})).status).toBe(409);
    const rows=(await pool.query('SELECT revision,status,amount::text FROM cost_evaluations WHERE event_id=$1 ORDER BY revision',[a.event_id])).rows;
    expect(rows).toEqual([{revision:1,status:'unpriced',amount:null},
      {revision:2,status:'priced',amount:'0.029600000000'}]);
    expect((await pool.query('SELECT amount FROM current_cost_evaluations WHERE event_id=$1',[b.event_id])).rows[0].amount).toBeNull();
  });
  it('imports the GPT-6.2 catalog and applies effective prices on ingestion and repricing',async()=>{
    const catalog=JSON.parse(readFileSync('config/pricing.openai.2026-11-20.json','utf8'));
    const [sol,astra]=catalog.prices;
    const before='2026-11-20T14:46:32Z';
    const effective='2026-11-20T14:46:33Z';
    const usage=event().usage;
    const request=(overrides:Record<string,unknown>={})=>event({
      model:'gpt-6.2-sol',billing_mode:'api_metered',occurred_at:effective,
      captured_at:effective,...overrides,
    });
    const pending=request();
    const ingest=async(events:ReturnType<typeof event>[])=>{
      const response=await handler(batch(events),env);
      expect(response.status).toBe(200);
      expect((await response.json()).results.map((result:{status:string})=>result.status))
        .toEqual(events.map(()=> 'accepted'));
    };
    const evaluations=async(eventId:string)=>(await pool.query(
      'SELECT revision,metric,status,amount::text,price_id FROM cost_evaluations WHERE event_id=$1 ORDER BY revision',
      [eventId])).rows;
    const evaluation=(status:string,amount:string|null=null,price_id:string|null=null,
      metric='api_estimate')=>({revision:1,metric,status,amount,price_id});

    await ingest([pending]);
    expect(await evaluations(pending.event_id)).toEqual([evaluation('unpriced')]);
    for(const file of ['config/pricing.openai.2026-11-08.json','config/pricing.openai.2026-11-20.json']){
      const response=await post('/v1/pricing/import',JSON.parse(readFileSync(file,'utf8')));
      expect(response.status).toBe(200);
    }
    const retry=await post('/v1/pricing/import',catalog);
    expect(retry.status).toBe(200);
    expect((await retry.json()).duplicates).toBe(2);
    expect(await evaluations(pending.event_id)).toEqual([evaluation('unpriced')]);

    const cases=[
      [request(),evaluation('priced','0.033800000000',sol.price_id)],
      [request({model:'gpt-6.2-astra'}),evaluation('priced','0.135200000000',astra.price_id)],
      [request({model:'gpt-6.1-sol',occurred_at:before}),evaluation(
        'priced','0.033800000000','d1965aa3-2356-5fdc-a6eb-d6f72dc7a522')],
      [request({occurred_at:before}),evaluation('unpriced')],
      [request({model:'synthetic-unknown'}),evaluation('unpriced')],
      [request({billing_mode:'chatgpt_subscription'}),evaluation('unpriced',null,null,'api_equivalent')],
      [request({usage:{...usage,cached_input_tokens:0}}),evaluation('priced','0.049000000000',sol.price_id)],
      [request({usage:{...usage,cached_input_tokens:null}}),evaluation('insufficient_usage',null,sol.price_id)],
      [request({usage:{...usage,cache_write_input_tokens:1}}),evaluation('insufficient_usage')],
      [request({usage:{...usage,cache_write_input_tokens:null}}),evaluation('insufficient_usage')],
    ] as const;
    await ingest(cases.map(([item])=>item));
    for(const [item,expected] of cases){
      expect(await evaluations(item.event_id)).toEqual([expected]);
    }

    const operation={schema_version:1,operation_id:randomUUID(),from:before,
      to:'2026-11-20T14:47:00Z',project_id:null};
    const response=await post('/v1/costs/reprice',operation);
    expect(response.status).toBe(200);
    expect((await response.json()).affected).toBe(cases.length+1);
    expect((await (await post('/v1/costs/reprice',operation)).json()).duplicate).toBe(true);
    expect(await evaluations(pending.event_id)).toEqual([
      evaluation('unpriced'),{...evaluation('priced','0.033800000000',sol.price_id),revision:2},
    ]);
    for(const [item,expected] of cases){
      expect(await evaluations(item.event_id)).toEqual([expected,{...expected,revision:2}]);
    }
  });
  it('evaluates local month budgets, incomplete coverage and deduplicated notifications',async()=>{
    await post('/v1/budgets/import',{schema_version:1,budgets:[budget]});
    await handler(batch([event(),event({usage:null})]),env);
    const query=()=>pool.query("SELECT budget_status('2026-11-08T00:00:00Z') AS result");
    const data=(await query()).rows[0].result[0];
    expect(data.status).toBe('exceeded'); expect(data.known_amount).toBe('0.029600000000');
    expect(data.missing_events).toBe('1'); expect(data.notifications).toEqual([50,80,100]);
    expect(new Date(data.from).toISOString()).toBe('2026-10-31T17:00:00.000Z');
    await query();
    expect((await pool.query('SELECT count(*)::text AS n FROM budget_notifications')).rows[0].n).toBe('3');
    await post('/v1/budgets/import',{schema_version:1,budgets:[{...budget,version:2,amount:'1'}]});
    expect((await query()).rows[0].result[0].status).toBe('incomplete');
  });
  it('exports stable paginated canonical event IDs that replay without double counting',async()=>{
    const events=Array.from({length:101},()=>event());
    for(const chunk of [events.slice(0,100),events.slice(100)]) expect((await handler(batch(chunk),env)).status).toBe(200);
    const url='/v1/events/export?from=2026-11-01T00:00:00Z&to=2026-12-01T00:00:00Z';
    const first=await (await get(url)).json();
    expect(first.events).toHaveLength(100); expect(first.next_cursor).toBeTruthy();
    const second=await (await get(url+'&cursor='+first.next_cursor+'&as_of='+encodeURIComponent(first.as_of))).json();
    expect(second.events).toHaveLength(1); expect(second.next_cursor).toBeNull();
    const replay=await (await handler(batch(second.events),env)).json();
    expect(replay.results[0].status).toBe('duplicate');
  });
  it('validates pricing provenance, imports exact rates and rejects examples in production',async()=>{
    const price={price_id:randomUUID(),model_provider:'openai',model_id:'synthetic-import',
      currency:'USD',input_rate:'2.123456789012',cached_input_rate:null,output_rate:'8',
      effective_from:'2026-11-01T00:00:00Z',effective_to:null,
      source_url:'https://example.invalid/synthetic-pricing',verified_at:'2026-11-08T00:00:00Z',
      verification_status:'example',equivalent_verified:false};
    const body={schema_version:1,prices:[price]};
    expect((await post('/v1/pricing/import',body)).status).toBe(200);
    expect((await (await post('/v1/pricing/import',body)).json()).duplicates).toBe(1);
    expect((await pool.query('SELECT input_rate::text AS rate FROM price_versions WHERE price_id=$1',
      [price.price_id])).rows[0].rate).toBe('2.123456789012');
    expect((await post('/v1/pricing/import',{schema_version:1,prices:[{
      ...price,source_url:'https://user:secret@example.invalid'}]})).status).toBe(400);
    env={...env,ENVIRONMENT:'production'};
    try {
      expect((await post('/v1/pricing/import',{schema_version:1,prices:[{
        ...price,price_id:randomUUID(),model_id:'different-synthetic'}]})).status).toBe(400);
    } finally {env={...env,ENVIRONMENT:'test'};}
  });
});
