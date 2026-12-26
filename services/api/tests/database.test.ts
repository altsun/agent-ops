import {admittedDashboardSql} from '../src/dashboard-admission.mjs';
import {beforeAll,afterAll,beforeEach,describe,it,expect} from 'vitest';
import pg from 'pg';
import {migrate} from '../../../scripts/migrate.js';
import {dashboardQuery,tcpDatabase} from '../src/database.js';
import {createHandler,digest,type Env} from '../src/index.js';
import {batch,environment,event,fixture,seed} from './helpers.js';

const enabled=process.env.ENVIRONMENT==='test' && !!process.env.DATABASE_URL;
describe.skipIf(!enabled)('real PostgreSQL migrations, ingestion and NUMERIC cost',()=>{
  let pool: pg.Pool; let env: Env; let handler: ReturnType<typeof createHandler>;
  beforeAll(async()=>{
    if(!new URL(process.env.DATABASE_URL!).pathname.endsWith('_test')) throw new Error('_test DB required');
    pool=new pg.Pool({connectionString:process.env.DATABASE_URL});
    await migrate(pool); await migrate(pool);
    env=await environment();
    handler=createHandler({query:async(s,p)=>(await pool.query(s,p)).rows});
  });
  beforeEach(async()=>{await seed(pool);});
  afterAll(async()=>{await pool?.end();});
  const ingest=async(events: unknown[], token?:string)=>{
    const response=await handler(batch(events,token),env);
    expect(response.status).toBe(200); return (await response.json()).results;
  };
  const evaluations=async()=> (await pool.query(`SELECT status,amount::text,metric
    FROM current_cost_evaluations ORDER BY event_id`)).rows;
  const report=async(params='')=>(await handler(new Request(
    'http://localhost/v1/costs?from=2026-11-01T00:00:00Z&to=2026-12-01T00:00:00Z'+params,
    {headers:{authorization:'Bearer synthetic-report-token'}}),env)).json();

  it('golden decimal, ten replays and conflict preserve one immutable usage and evaluation',async()=>{
    const a=event();
    expect((await ingest([a]))[0].status).toBe('accepted');
    for(let i=0;i<10;i++) expect((await ingest([a]))[0].status).toBe('duplicate');
    expect((await ingest([{...a,usage:{...a.usage,output_tokens:3000}}]))[0].code)
      .toBe('event_id_conflict');
    expect(await evaluations()).toEqual([{status:'priced',amount:'0.029600000000',metric:'api_equivalent'}]);
    const data=await report();
    expect(data.rows[0].known_amount).toBe('0.029600000000');
    expect(data.rows[0].usage_events).toBe('1');
    await expect(pool.query('UPDATE telemetry_events SET input_tokens=0')).rejects.toThrow('usage_is_append_only');
  });
  it('dashboard groups received usage independently of priced and unpriced cost rows',async()=>{
    const keys=JSON.parse(env.TOKEN_REGISTRY);
    keys.push({hash:await digest('synthetic-dashboard-database-token'),device_id:null,scopes:['dashboard:read'],revoked:false});
    const scopedEnv={...env,TOKEN_REGISTRY:JSON.stringify(keys)};
    const effective=()=>new Date('2026-11-09T00:00:00Z');
    const api=createHandler(tcpDatabase(pool),effective);
    expect((await ingest([event(),event({model_provider:'deepseek'})])).map((r:{status:string})=>r.status))
      .toEqual(['accepted','accepted']);
    const query=new URLSearchParams({from:'2026-10-31T17:00:00.000Z',to:'2026-11-30T17:00:00.000Z',
      timezone:'Asia/Ho_Chi_Minh',group_by:'model',metric:'api_equivalent'});
    const get=(kind:string)=>api(new Request(`http://localhost/v1/dashboard/${kind}?${query}`,{
      headers:{authorization:'Bearer synthetic-dashboard-database-token'},
    }),scopedEnv);
    const usage=await get('usage');
    expect(usage.status).toBe(200);
    expect((await usage.json()).rows).toEqual([
      {project_label:null,group_key:'synthetic-model',usage_events:'2',input_tokens:'24000',output_tokens:'5000'},
    ]);
    const costs=await get('costs');
    expect(costs.status).toBe(200);
    expect((await costs.json()).rows).toEqual([
      {project_label:null,group_key:'synthetic-model',currency:'USD',known_amount:'0.029600000000',priced_events:'1',unpriced_events:'0'},
      {project_label:null,group_key:'synthetic-model',currency:null,known_amount:null,priced_events:'0',unpriced_events:'1'},
    ]);
  });
  it('dashboard cost summaries join only the requested metric',async()=>{
    const keys=JSON.parse(env.TOKEN_REGISTRY);
    keys.push({hash:await digest('synthetic-dashboard-metric-token'),device_id:null,scopes:['dashboard:read'],revoked:false});
    const scopedEnv={...env,TOKEN_REGISTRY:JSON.stringify(keys)};
    const effective=()=>new Date('2026-11-09T00:00:00Z');
    const api=createHandler(tcpDatabase(pool),effective);
    const first=event(), second=event();
    expect((await ingest([first,second])).map((r:{status:string})=>r.status)).toEqual(['accepted','accepted']);
    // The newest evaluation is the current one. Make one event's current cost
    // API-estimated and leave the other's current cost API-equivalent.
    await pool.query(`INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,
      amount,currency,calculator_version,assumptions)
      VALUES($1,2,gen_random_uuid(),'api_estimate','priced',1.234,'USD','synthetic-test','{}'::jsonb)`,
      [first.event_id]);
    const base={from:'2026-10-31T17:00:00.000Z',to:'2026-11-30T17:00:00.000Z',
      timezone:'Asia/Ho_Chi_Minh',group_by:'model'};
    const get=async(metric:string,kind='costs')=>{
      const query=new URLSearchParams({...base,metric});
      const response=await api(new Request(`http://localhost/v1/dashboard/${kind}?${query}`,{
        headers:{authorization:'Bearer synthetic-dashboard-metric-token'}}),scopedEnv);
      return {status:response.status,body:await response.json()};
    };
    const estimate=await get('api_estimate');
    expect(estimate.status).toBe(200);
    expect(estimate.body).toMatchObject({metric:'api_estimate',totals:{unpriced_events:'1'}});
    expect(estimate.body.rows).toEqual([
      {project_label:null,group_key:'synthetic-model',currency:'USD',known_amount:'1.234000000000',priced_events:'1',unpriced_events:'0'},
      {project_label:null,group_key:'synthetic-model',currency:null,known_amount:null,priced_events:'0',unpriced_events:'1'},
    ]);
    const equivalent=await get('api_equivalent');
    expect(equivalent.status).toBe(200);
    expect(equivalent.body).toMatchObject({metric:'api_equivalent',totals:{unpriced_events:'1'}});
    expect(equivalent.body.rows).toEqual([
      {project_label:null,group_key:'synthetic-model',currency:'USD',known_amount:'0.029600000000',priced_events:'1',unpriced_events:'0'},
      {project_label:null,group_key:'synthetic-model',currency:null,known_amount:null,priced_events:'0',unpriced_events:'1'},
    ]);
    expect((await get('api_estimate','usage')).status).toBe(403);
  });
  it('bounds dashboard work across separate transactions and leaves ingestion available',async()=>{
    const holders: pg.PoolClient[] = [];
    try {
      holders.push(await pool.connect());
      holders.push(await pool.connect());
      for (const client of holders) {
        await client.query('BEGIN READ ONLY');
        const admitted = await client.query(admittedDashboardSql('SELECT $1::text AS label'),['synthetic']);
        expect(admitted.rows).toEqual([{report_rows:[{label:'synthetic'}]}]);
      }
      const db = tcpDatabase(pool);
      await expect(dashboardQuery(db,'SELECT $1::text AS label',['synthetic']))
        .rejects.toThrow('dashboard_capacity');
      const {rows} = await pool.query('EXPLAIN (ANALYZE, FORMAT JSON) '+
        admittedDashboardSql('SELECT event_id FROM telemetry_events'));
      const plan=rows[0]['QUERY PLAN'][0].Plan;
      expect(plan.Plans.length).toBeGreaterThan(0);
      expect(plan.Plans.every((node:Record<string,unknown>)=>node['Actual Loops']===0)).toBe(true);
      expect((await ingest([event()]))[0].status).toBe('accepted');
      await holders[0]!.query('COMMIT');
      await expect(dashboardQuery(db,'SELECT $1::text AS label',['room again']))
        .resolves.toEqual([{label:'room again'}]);
    } finally {
      for (const client of holders) {
        try { await client.query('ROLLBACK'); } finally { client.release(); }
      }
    }
  });
  it('concurrent identical events commit once and ACK safely',async()=>{
    const a=event();
    const responses=await Promise.all(Array.from({length:8},()=>ingest([a])));
    expect(responses.flat().filter(r=>r.status==='accepted')).toHaveLength(1);
    expect(responses.flat().filter(r=>r.status==='duplicate')).toHaveLength(7);
    expect(await evaluations()).toHaveLength(1);
  });
  it('reports reads/writes without treating unknown counters as zero or double counting replay',async()=>{
    const written=event({usage:{...fixture.event.usage,cache_write_input_tokens:3000}});
    const unknown=event({usage:{...fixture.event.usage,input_tokens:100000,
      cached_input_tokens:null,cache_write_input_tokens:null}});
    const zero=event({usage:{...fixture.event.usage,input_tokens:0,
      cached_input_tokens:0,cache_write_input_tokens:0,output_tokens:null}});
    await ingest([written,unknown,zero,event({usage:null})]);
    expect((await ingest([written]))[0].status).toBe('duplicate');
    const row=(await report()).rows[0];
    expect(row).toMatchObject({usage_events:'4',cached_input_tokens:'8000',
      cache_write_input_tokens:'3000',cache_read_available_events:'2',
      cache_write_available_events:'2',cache_hit_events:'1',cache_read_input_tokens:'12000'});
    expect(Number(row.cache_read_ratio)).toBeCloseTo(2/3);
    expect((await evaluations()).filter(r=>r.status==='insufficient_usage')).toHaveLength(4);
    const request={schema_version:1,operation_id:crypto.randomUUID(),
      from:'2026-11-01T00:00:00Z',to:'2026-12-01T00:00:00Z',project_id:null};
    await pool.query('SELECT reprice_events($1::jsonb,true)',[JSON.stringify(request)]);
    expect((await evaluations()).filter(r=>r.status==='insufficient_usage')).toHaveLength(4);
    expect((await report()).rows[0].cache_write_input_tokens).toBe('3000');
  });
  it('reports entirely unknown cache counters as null and zero-input ratio as unknown',async()=>{
    const {cache_write_input_tokens,...legacy}=fixture.event.usage;
    await ingest([event({usage:{...legacy,cached_input_tokens:null}})]);
    expect((await report()).rows[0]).toMatchObject({cached_input_tokens:null,
      cache_write_input_tokens:null,cache_read_ratio:null,
      cache_read_available_events:'0',cache_write_available_events:'0'});
    await seed(pool);
    await ingest([event({usage:{...fixture.event.usage,input_tokens:0,cached_input_tokens:0}})]);
    expect((await report()).rows[0]).toMatchObject({cached_input_tokens:'0',
      cache_write_input_tokens:'0',cache_read_ratio:null});
  });
  it('missing price/usage/cached count stay null; lifecycle adds no usage',async()=>{
    await ingest([event({model:'no-price'}),event({usage:null}),
      event({usage:{...fixture.event.usage,cached_input_tokens:null}}),
      event({event_kind:'session.ended',usage:null})]);
    const rows=await evaluations();
    expect(rows.filter(r=>r.status==='insufficient_usage')).toHaveLength(2);
    expect(rows.filter(r=>r.status==='unpriced')).toHaveLength(1);
    expect(rows.every(r=>r.amount===null)).toBe(true);
    const data=await report();
    expect(data.rows.reduce((n:number,r:{usage_events:string})=>n+Number(r.usage_events),0)).toBe(3);
    expect(data.rows.every((r:{known_amount:unknown})=>r.known_amount===null)).toBe(true);
  });
  it('accepts DeepSeek usage without inventing a time-tiered price',async()=>{
    const deepseek=event({model_provider:'deepseek',model:'deepseek-flash'});
    expect((await ingest([deepseek]))[0].status).toBe('accepted');
    expect(await evaluations()).toEqual([
      {status:'unpriced',amount:null,metric:'api_equivalent'}
    ]);
    expect((await report()).rows[0]).toMatchObject({usage_events:'1',unpriced_events:'1',
      known_amount:null});
  });
  it('reasoning subset never adds cost; failed requests retain reported usage',async()=>{
    await ingest([event(),event({status:'failed',usage:{...fixture.event.usage,reasoning_output_tokens:1200}})]);
    expect((await evaluations()).map(r=>r.amount)).toEqual(['0.029600000000','0.029600000000']);
  });
  it('billing modes remain separate, unknown mode included as unclassified',async()=>{
    await ingest([event(),event({billing_mode:'api_metered'}),event({billing_mode:'unknown'})]);
    const equivalent=await report();
    expect(equivalent.rows.find((r:{currency:string})=>r.currency==='USD').known_amount).toBe('0.029600000000');
    expect(equivalent.rows.find((r:{currency:unknown})=>r.currency===null).known_amount).toBeNull();
    const api=await report('&metric=api_estimate');
    expect(api.rows.find((r:{currency:string})=>r.currency==='USD').known_amount).toBe('0.029600000000');
  });
  it('production cannot use example prices',async()=>{
    env={...env,ENVIRONMENT:'production'};
    try {await ingest([event()]); expect((await evaluations())[0].status).toBe('unpriced');}
    finally {env={...env,ENVIRONMENT:'test'};}
  });
  it('price intervals are half-open, non-overlapping and exact model matches',async()=>{
    await pool.query("UPDATE price_versions SET effective_to='2026-11-08T06:43:00Z'");
    await ingest([event()]); expect((await evaluations())[0].status).toBe('unpriced');
    await expect(pool.query(`INSERT INTO price_versions SELECT gen_random_uuid(),model_provider,
      model_id,service_tier,modality,currency,unit,input_rate,cached_input_rate,output_rate,
      effective_from,effective_to,source_url,verified_at,verification_status,equivalent_verified,
      mapping_notes FROM price_versions`)).rejects.toThrow();
  });
  it('unknown cache can be priced only with equal rates',async()=>{
    await pool.query('UPDATE price_versions SET cached_input_rate=input_rate');
    await ingest([event({usage:{...fixture.event.usage,cached_input_tokens:null}})]);
    expect((await evaluations())[0].amount).toBe('0.044000000000');
  });
  it('two devices share project, date filter excludes upper endpoint, current revision only',async()=>{
    const a=event(), b=event({device_id:crypto.randomUUID()});
    await ingest([a]);
    await pool.query('SELECT ingest_events($1::jsonb,$2::uuid,true,true)',[JSON.stringify([b]),b.device_id]);
    await ingest([event({occurred_at:'2026-12-01T00:00:00Z'})]);
    await pool.query(`INSERT INTO cost_evaluations(event_id,revision,calculation_run_id,metric,status,
      amount,currency,price_id) SELECT event_id,2,gen_random_uuid(),metric,status,amount,currency,
      price_id FROM current_cost_evaluations WHERE event_id=$1`,[a.event_id]);
    const result=await report();
    expect(result.rows).toHaveLength(1); expect(result.rows[0].usage_events).toBe('2');
    expect(result.rows[0].known_amount).toBe('0.059200000000');
  });
  it('project registration needs explicit scope',async()=>{
    expect((await ingest([event()],'no-register-token'))[0].code).toBe('project_unregistered');
    expect(await evaluations()).toHaveLength(0);
  });
  it('acknowledges canonical UUID identities from mixed-case input without losing events',async()=>{
    const a=event({event_id:'A1B2C3D4-E5F6-4A7B-8C9D-0E1F2A3B4C5D'});
    const b=event({event_id:'f1E2d3C4-B5a6-4789-8ABC-0D1e2F3a4B5c'});
    const results=await ingest([a,b]);
    expect(results).toContainEqual({event_id:a.event_id.toLowerCase(),status:'accepted'});
    expect(results).toContainEqual({event_id:b.event_id.toLowerCase(),status:'accepted'});
    expect(await evaluations()).toHaveLength(2);
  });
  it('permanent session source conflicts reject only that event and allow valid batch peers',async()=>{
    const a=event(); await ingest([a]);
    const conflict=event({source:'codex_native_hook'});
    const valid=event({native_session_id:crypto.randomUUID()});
    const results=await ingest([conflict,valid]);
    expect(results).toContainEqual({event_id:conflict.event_id,
      status:'rejected',code:'session_source_conflict',retryable:false});
    expect(results).toContainEqual({event_id:valid.event_id,status:'accepted'});
    expect(await evaluations()).toHaveLength(2);
    const session=(await pool.query('SELECT source FROM sessions WHERE native_session_id=$1',
      [a.native_session_id])).rows[0];
    expect(session.source).toBe(a.source);
  });
});
