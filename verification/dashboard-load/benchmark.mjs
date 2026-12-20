// Explicit local-only TCP experiment. No DATABASE_URL input, no HTTP listener,
// no deployment, no provider calls. Run from repository root with node --import tsx.
import assert from 'node:assert/strict';
import {AsyncLocalStorage} from 'node:async_hooks';
import {randomBytes} from 'node:crypto';
import {spawn,spawnSync} from 'node:child_process';
import {mkdtemp,writeFile,rm,realpath} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {createServer} from 'node:net';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';
import {performance} from 'node:perf_hooks';
import pg from 'pg';
import {migrate} from '../../scripts/migrate.ts';
import {fixture,seed,batch,environment,event} from '../../services/api/tests/helpers.ts';
import {createHandler,digest} from '../../services/api/src/index.ts';
import {tcpDatabase,dashboardQuery} from '../../services/api/src/database.ts';
import {admittedDashboardSql} from '../../services/api/src/dashboard-admission.mjs';
import {summarize,compare} from './metrics.mjs';
import {uuid,verifyAck,checkReport,checkLedgerRows} from './oracle.mjs';
import {armOrder,armSpec,createRoutingOracle,observePool,screenBlock} from './topology.mjs';

const args=process.argv.slice(2);
if(args.includes('--help')) {
  console.log('node --import tsx verification/dashboard-load/benchmark.mjs [--large] [--compare-split] [--pg-bin=/absolute/path]');
  process.exit(0);
}
assert.ok(args.every(a=>a==='--large'||a==='--compare-split'||a.startsWith('--pg-bin=')) &&
  args.filter(a=>a==='--large').length<=1 && args.filter(a=>a==='--compare-split').length<=1 && args.filter(a=>a.startsWith('--pg-bin=')).length<=1,'Unknown/duplicate argument');
const pgBin=args.find(a=>a.startsWith('--pg-bin='))?.slice(9);
assert.ok(pgBin!=='' ,'--pg-bin must identify a directory');
const exe=name=>pgBin?join(resolve(pgBin),name+(process.platform==='win32'?'.exe':'')):name;
const childEnv=Object.fromEntries(Object.entries(process.env).filter(([k])=>!/^PG/i.test(k)&&k!=='DATABASE_URL'));
// libpq-style environment defaults must not change pg client destinations or startup settings.
for(const k of Object.keys(process.env)) if(/^PG/i.test(k)||k==='DATABASE_URL') delete process.env[k];
const POOL=8, INGEST_WORKERS=4, REPORT_WORKERS=6, BATCH=25, BATCHES=50;
const SEED=args.includes('--large')?100000:10000;
const compareSplit=args.includes('--compare-split');
const RUN_EVENTS=INGEST_WORKERS*BATCHES*BATCH;
const USER='dashboard_bench', DB='agentops_dashboard_perf_test', APP='dashboard-load-bench';
const dataDir=await mkdtemp(join(tmpdir(),'agentops-pg-'));
const pgData=join(dataDir,'data'), passwordFile=join(dataDir,'pw');
const password=randomBytes(24).toString('hex');
let server, pool, reportPool, observer, admin, localDbPort, interrupted=false, stage='initdb';
const stop=()=>{interrupted=true;};
process.on('SIGINT',stop);process.on('SIGTERM',stop);
const ensureRunning=()=>assert.ok(!interrupted,'Interrupted');
function command(name,argv,timeout=60000) {
  const r=spawnSync(exe(name),argv,{env:childEnv,stdio:'pipe',encoding:'utf8',timeout,windowsHide:true});
  if(r.error||r.status!==0) throw Error(`${name} failed (${r.error?.code??r.status}); native PostgreSQL tools and non-root account required`);
}
async function localPort() {
  const s=createServer(); s.listen(0,'127.0.0.1'); await once(s,'listening');
  const port=s.address().port; await new Promise((ok,fail)=>s.close(e=>e?fail(e):ok()));return port;
}
const url=(port,name)=>`postgresql://${USER}:${password}@127.0.0.1:${port}/${name}`;
const poolOptions=(port,name,max,app)=>({connectionString:url(port,name),max,application_name:app,
  ssl:false,connectionTimeoutMillis:3000,query_timeout:20000,idleTimeoutMillis:60000});
function makeEvents(first,n,lane) {
  return Array.from({length:n},(_,i)=>event({event_id:uuid(first+i),native_session_id:`synthetic-load-${lane}`}));
}
const clock=()=>new Date('2026-11-09T00:00:00Z');
const query=new URLSearchParams({from:'2026-10-31T17:00:00.000Z',to:'2026-11-30T17:00:00.000Z',
  timezone:'Asia/Ho_Chi_Minh',group_by:'model',metric:'api_equivalent'});
const request=kind=>new Request(`http://localhost/v1/dashboard/${kind}?${query}`,{
  headers:{authorization:'Bearer synthetic-dashboard-database-token'}});
async function exactLedger(n) {
  // Independent event-level ledger, no dashboard SQL or pricing function reused.
  const {rows}=await observer.query(`SELECT e.event_id::text AS id,e.input_tokens::text AS input,
    e.output_tokens::text AS output,c.amount::text AS amount,c.status,c.metric,c.currency
    FROM telemetry_events e LEFT JOIN current_cost_evaluations c USING(event_id) ORDER BY e.event_id`);
  checkLedgerRows(rows,n);
}
async function preload() {
  await seed(pool);
  for(let i=0;i<SEED;i+=100) {
    ensureRunning();
    const events=makeEvents(i+1,Math.min(100,SEED-i),'seed');
    const {rows}=await pool.query('SELECT ingest_events($1::jsonb,$2::uuid,true,true) AS results',
      [JSON.stringify(events),fixture.event.device_id]);
    assert.equal(verifyAck(rows[0].results,events),events.length);
  }
  await pool.query('ANALYZE'); await exactLedger(SEED);
  // Warm both actual report shapes identically before each timed arm.
  const api=createHandler(tcpDatabase(reportPool??pool),clock);
  for(const kind of ['usage','costs']) {
    const r=await api(request(kind),env);assert.equal(r.status,200);checkReport(await r.json(),kind,SEED,SEED);
  }
}
let env;
async function ingest(api,events) {
  const r=await api(batch(events),env);assert.equal(r.status,200);return verifyAck((await r.json()).results,events);
}
async function serverSample(ingestInFlight) {
  const {rows:[s]}=await observer.query(`SELECT
    (SELECT count(*)::int FROM pg_stat_activity WHERE backend_type='client backend') AS connections,
    (SELECT count(*)::int FROM pg_stat_activity WHERE application_name='dashboard-load-bench'
      AND state='active' AND query LIKE 'SELECT ingest_events(%') AS active_ingest,
    current_setting('max_connections')::int AS max,
    current_setting('superuser_reserved_connections')::int+coalesce(current_setting('reserved_connections',true),'0')::int AS reserved,
    (SELECT count(*)::int FROM pg_locks WHERE locktype='advisory' AND granted
      AND classid=1095713875 AND objid IN (1,2) AND objsubid=2) AS slots`);
  return {connections:s.connections,headroom:s.max-s.reserved-s.connections,slots:s.slots,ingestInFlight:s.active_ingest>0,active_ingest_queries:s.active_ingest,client_ingest_in_flight:!!ingestInFlight};
}
function poolSample(target=pool) {return {total:target.totalCount,idle:target.idleCount,waiting:target.waitingCount};}
async function clean() {
  assert.equal((await serverSample(false)).slots,0,'Transaction advisory slot leaked');
  for(const p of reportPool?[pool,reportPool]:[pool]) {
    assert.equal(p.waitingCount,0,'Pool waiter leaked');assert.equal(p.totalCount,p.idleCount,'Pool client leaked');
  }
}
async function probes() {
  await seed(pool);const db=tcpDatabase(pool),api=createHandler(db,clock);const held=[];
  try {
    for(let i=0;i<2;i++) {
      const c=await pool.connect();held.push(c);await c.query('BEGIN READ ONLY');
      assert.deepEqual((await c.query(admittedDashboardSql('SELECT 1 AS fixture'))).rows,[{report_rows:[{fixture:1}]}]);
    }
    assert.equal((await serverSample(false)).slots,2);
    const t=performance.now();const denied=await api(request('usage'),env);
    assert.equal(denied.status,503);assert.equal(denied.headers.get('cache-control'),'private, no-store');
    assert.deepEqual(await denied.json(),{code:'service_unavailable'});const denialMs=performance.now()-t;
    const plan=(await pool.query('EXPLAIN (ANALYZE, FORMAT JSON) '+admittedDashboardSql('SELECT event_id FROM telemetry_events'))).rows[0]['QUERY PLAN'][0].Plan;
    assert.ok(plan.Plans.length>0&&plan.Plans.every(n=>n['Actual Loops']===0),'Denied query executed report');
    const start=performance.now();assert.equal(await ingest(api,makeEvents(1,1,'probe')),1);
    const ingestMs=performance.now()-start;
    await held[0].query('COMMIT');
    const again=await api(request('usage'),env);assert.equal(again.status,200);checkReport(await again.json(),'usage',1,1);
    for(const c of held) await c.query('ROLLBACK');
    for(const c of held.splice(0)) c.release();
    await clean();
    const begin=performance.now();let code;
    try {await dashboardQuery(db,'SELECT 1 AS fixture FROM pg_sleep(5)',[]);}catch(e){code=e.code;}
    assert.equal(code,'57014','Expected server statement cancellation, not generic 503');
    const timeoutMs=performance.now()-begin;
    // Both slots must be usable again, not merely one. Explicit hold tests above
    // plus an independent lock count distinguish leak from lucky reuse.
    await clean();
    const recovered=await Promise.all([1,2].map(n=>dashboardQuery(db,'SELECT $1::int AS fixture FROM pg_sleep(0.1)',[n])));
    assert.deepEqual(recovered,[[{fixture:1}],[{fixture:2}]]);await clean();
    return {held_slots:2,rejected_status:503,denial_ms:denialMs,denied_plan_skipped:true,
      ingestion_while_slots_held_ms:ingestMs,timeout_code:code,timeout_ms:timeoutMs,
      both_slots_recovered:true,post_probe_pool:poolSample()};
  } finally {
    for(const c of held) {let broken=false;try {await c.query('ROLLBACK');}catch{broken=true;}finally{c.release(broken);}}
  }
}
async function arm(mixed,topology='shared') {
  // Recreate every pool, including the split baseline, before reseeding/warmup.
  await pool.end();if(reportPool) {await reportPool.end();reportPool=undefined;}
  const budget=armSpec(topology);
  pool=new pg.Pool(poolOptions(localDbPort,DB,budget.ingress,APP));pool.on('error',()=>{});
  if(budget.report) {
    reportPool=new pg.Pool(poolOptions(localDbPort,DB,budget.report,APP+'-report'));
    reportPool.on('error',()=>{});
  }
  await preload();await clean();
  const sampleStart=performance.now();
  const ingestions=[],reports=[],poolSamples=[{at_ms:0,...poolSample()}],reportPoolSamples=reportPool?[{at_ms:0,...poolSample(reportPool)}]:[],serverSamples=[{at_ms:0,...await serverSample(false)}];
  const als=new AsyncLocalStorage();
  const routing=compareSplit?createRoutingOracle(topology,mixed):null;
  const watch=p=>routing?observePool(p,als,routing,APP):p;
  const tcp=tcpDatabase(watch(pool));
  const reporter=reportPool?tcpDatabase(watch(reportPool)):tcp;
  const instrumented={...reporter,dashboardQuery:async(s,p)=>{
    const ctx=als.getStore();assert.ok(ctx);ctx.called=true;
    try{return await reporter.dashboardQuery(s,p);}catch(e){ctx.failure=e.code==='57014'?'timeout':e.message==='dashboard_capacity'?'capacity':
      e.message==='timeout exceeded when trying to connect'?'pool_timeout':e.message==='Query read timeout'?'client_timeout':'other';throw e;}
  }};
  const api=createHandler(tcp,clock),instances=[createHandler(instrumented,clock),createHandler(instrumented,clock)];
  let done=false,inFlight=0;
  const take=()=>{
    const at_ms=performance.now()-sampleStart;poolSamples.push({at_ms,...poolSample()});
    if(reportPool) reportPoolSamples.push({at_ms,...poolSample(reportPool)});
  };
  const sampledPools=reportPool?[pool,reportPool]:[pool];
  for(const p of sampledPools) for(const name of ['acquire','release','connect','remove']) p.on(name,take);
  const monitor=(async()=>{while(!done){take();serverSamples.push({at_ms:performance.now()-sampleStart,...await serverSample(inFlight>0)});await delay(20);}})();
  // Attach a handler immediately; await below still propagates the failure.
  monitor.catch(()=>{});
  const begin=performance.now();
  const reportLoops=mixed?Array.from({length:REPORT_WORKERS},(_,i)=>(async()=>{
    let k=0;
    while(!done&&!interrupted) {
      const kind=(i+k++)%2===0?'usage':'costs';const ctx={called:false,failure:null,lane:'report',touches:0};const t=performance.now();let outcome='other';
      try {
        const r=await als.run(ctx,()=>instances[i%2](request(kind),env));const body=await r.json();
        if(r.status===200) {assert.equal(ctx.called,true);checkReport(body,kind,SEED,SEED+RUN_EVENTS);outcome='ok';}
        else if(r.status===503) {assert.deepEqual(body,{code:'service_unavailable'});assert.equal(r.headers.get('cache-control'),'private, no-store');outcome=ctx.called?(ctx.failure??'other'):'pre_adapter_503';}
      } catch {outcome='other';}
      routing?.complete(ctx,outcome==='ok');
      reports.push({at_ms:t-sampleStart,ms:performance.now()-t,outcome,kind});take();
      await delay(15);
    }
  })()):[];
  let elapsedMs,reportElapsedMs;
  try {
    await Promise.all(Array.from({length:INGEST_WORKERS},(_,lane)=>(async()=>{
      for(let i=0;i<BATCHES&&!interrupted;i++) {
        const events=makeEvents(SEED+1+(lane*BATCHES+i)*BATCH,BATCH,lane);const start=performance.now();let accepted=0;
        const ctx={lane:'ingress',touches:0};
        inFlight++;try{accepted=await (routing?als.run(ctx,()=>ingest(api,events)):ingest(api,events));}catch{/* Count failed attempt; ledger will fail closed. */}
        finally{routing?.complete(ctx,accepted===events.length);inFlight--;ingestions.push({at_ms:start-sampleStart,ms:performance.now()-start,attempted:BATCH,accepted});take();}
      }
    })()));
    elapsedMs=performance.now()-begin;
  } finally {
    done=true;await Promise.allSettled(reportLoops);reportElapsedMs=performance.now()-begin;
    try{await monitor;}finally{
      for(const p of sampledPools) for(const name of ['acquire','release','connect','remove']) p.off(name,take);
    }
  }
  take();serverSamples.push({at_ms:performance.now()-sampleStart,...await serverSample(false)});ensureRunning();
  const summary=summarize({ingest:ingestions,reports,elapsedMs,reportElapsedMs,poolSamples,serverSamples,poolMax:budget.ingress});
  // Keep metrics even when a ledger or report oracle fails; such a pair is not valid.
  let ledger_ok=false;
  try {
    assert.equal(summary.ingestion.attempted_events,RUN_EVENTS);assert.equal(summary.ingestion.failed_events,0);
    await exactLedger(SEED+RUN_EVENTS);await clean();
    const reportApi=reportPool?createHandler(tcpDatabase(reportPool),clock):api;
    for(const kind of ['usage','costs']) {const r=await reportApi(request(kind),env);assert.equal(r.status,200);checkReport(await r.json(),kind,SEED+RUN_EVENTS,SEED+RUN_EVENTS);}
    ledger_ok=true;
  } catch {/* Result remains explicitly invalid. */}
  const shape={summary,ledger_ok,raw:{ingestions,reports,poolSamples,serverSamples}};
  if(!routing) return shape;
  const reportMinHeadroom=reportPool?budget.report-Math.max(...reportPoolSamples.map(s=>s.total-s.idle)):null;
  const evidence=routing.receipt();
  const counts_match=evidence.successful_routes.ingress===summary.ingestion.requests &&
    evidence.successful_routes.report===summary.reports.outcomes.ok;
  return {...shape,routing:{...evidence,counts_match,valid:evidence.valid&&counts_match},
    report_min_headroom:reportMinHeadroom,raw:{...shape.raw,reportPoolSamples}};
}
try {
  // Fresh native cluster per invocation. No externally supplied DSN, no reused data directory.
  await writeFile(passwordFile,password+'\n',{mode:0o600,flag:'wx'});
  command('initdb',['-D',pgData,'-U',USER,'--pwfile='+passwordFile,'--auth-host=scram-sha-256','--auth-local=scram-sha-256','--no-locale','-E','UTF8']);
  await rm(passwordFile,{force:true});
  stage='startup';const port=await localPort();localDbPort=port;
  server=spawn(exe('postgres'),['-D',pgData,'-h','127.0.0.1','-p',String(port),'-c','unix_socket_directories=',
    '-c','max_connections=24','-c','shared_buffers=64MB','-c','log_statement=none'],{env:childEnv,stdio:'ignore',windowsHide:true});
  let spawnError;server.on('error',e=>{spawnError=e;});
  admin=new pg.Pool(poolOptions(port,'postgres',1,APP+'-admin'));admin.on('error',()=>{});
  let identity;
  for(let i=0;i<60;i++) {
    ensureRunning();if(spawnError||server.exitCode!==null)throw Error('Owned PostgreSQL process exited before readiness');
    try{identity=(await admin.query('SELECT current_setting(\'data_directory\') AS dir,current_user AS role,host(inet_server_addr()) AS host,inet_server_port() AS port')).rows[0];break;}
    catch{await delay(250);}
  }
  assert.ok(identity,'Owned cluster never became ready');
  const norm=p=>process.platform==='win32'?p.toLowerCase():p;
  assert.equal(norm(await realpath(identity.dir)),norm(await realpath(pgData)),'Wrong cluster');
  assert.equal(identity.role,USER);assert.equal(identity.host,'127.0.0.1');assert.equal(identity.port,port);
  stage='database creation';await admin.query(`CREATE DATABASE ${DB}`);await admin.end();admin=undefined;
  process.env.DATABASE_URL=url(port,DB);process.env.ENVIRONMENT='test';
  pool=new pg.Pool(poolOptions(port,DB,POOL,APP));observer=new pg.Pool(poolOptions(port,DB,1,APP+'-observer'));
  pool.on('error',()=>{});observer.on('error',()=>{});
  stage='migrations';await migrate(pool);env=await environment();
  const keys=JSON.parse(env.TOKEN_REGISTRY);keys.push({hash:await digest('synthetic-dashboard-database-token'),device_id:null,scopes:['dashboard:read'],revoked:false});
  env={...env,TOKEN_REGISTRY:JSON.stringify(keys)};
  const version=(await observer.query('SHOW server_version')).rows[0].server_version;
  stage='admission and timeout probes';const checks=await probes(),pairs=[],blocks=[];
  if(compareSplit) for(const order of armOrder) {
    const arms={};
    for(const name of order) {
      stage=`comparison block ${blocks.length+1} ${name}`;ensureRunning();
      const [topology,workload]=name.split('-');arms[name]=await arm(workload==='mixed',topology);
    }
    const shared=compare(arms['shared-base'].summary,arms['shared-mixed'].summary);
    const split=compare(arms['split-base'].summary,arms['split-mixed'].summary);
    const valid=shared.workload_valid&&split.workload_valid&&Object.values(arms).every(a=>a.ledger_ok&&a.routing.valid);
    blocks.push({order,arms,shared,split,valid,screen:screenBlock(valid,arms['split-mixed'].summary.pool.min_headroom)});
  }
  else for(let i=0;i<3;i++) {
    // Alternate order to reduce warm-cache/order bias. Each arm is reseeded.
    const order=i%2===0?['baseline','mixed']:['mixed','baseline'];const pair={order};
    for(const name of order) {stage=`pair ${i+1} ${name}`;ensureRunning();pair[name]=await arm(name==='mixed');}
    pair.comparison=compare(pair.baseline.summary,pair.mixed.summary);
    pair.valid=pair.comparison.workload_valid&&pair.baseline.ledger_ok&&pair.mixed.ledger_ok;
    pairs.push(pair);
  }
  const result={synthetic:true,scope:'fresh local PostgreSQL TCP only',server_version:version,
    configuration:{seed_events:SEED,ingest_workers:INGEST_WORKERS,report_workers:REPORT_WORKERS,
      handler_instances:2,batch_size:BATCH,batches_per_worker:BATCHES,pool_max:POOL,server_max_connections:24,
      report_think_ms:15,observer_interval_ms:20},probes:checks,
    ...(compareSplit?{comparison_scope:'TCP pool experiment only; probes use the shared pool',blocks,
      measurement_valid:blocks.length===4&&blocks.every(block=>block.valid),activation_approved:false}:
      {pairs,measurement_valid:pairs.every(p=>p.valid),activation_approved:false})};
  console.log(JSON.stringify(result));if(!result.measurement_valid)process.exitCode=2;
} catch(e) {
  // Do not print driver messages/DSNs or the password. Report the failed stage generically.
  console.error('Local dashboard benchmark failed during '+stage+'; no valid measurement. '+(e?.code==='ERR_ASSERTION'?'Assertion failed.':''));
  process.exitCode=1;
} finally {
  await Promise.allSettled([pool?.end(),reportPool?.end(),observer?.end(),admin?.end()]);
  let stopped=true;
  if(server&&server.exitCode===null&&server.pid) {
    try{command('pg_ctl',['-D',pgData,'-m','fast','-w','-t','30','stop'],40000);}catch{stopped=false;process.exitCode=1;}
  }
  if(stopped)await rm(dataDir,{recursive:true,force:true});
  else console.error('Owned local cluster shutdown failed; use pg_ctl -D '+JSON.stringify(pgData)+' -m fast stop before deleting it.');
  delete process.env.DATABASE_URL;delete process.env.ENVIRONMENT;
  process.off('SIGINT',stop);process.off('SIGTERM',stop);
}
