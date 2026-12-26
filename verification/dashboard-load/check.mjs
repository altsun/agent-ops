import assert from 'node:assert/strict';
import {latency,summarize,compare} from './metrics.mjs';

// Independent rank oracle: select the minimum value with enough observations
// at or below it. Do not sort or reuse the nearest-rank implementation.
const oracle=(xs,p)=>xs.length?Math.min(...xs.filter(v=>xs.filter(x=>x<=v).length>=p*xs.length)):null;
let vectors=0;
function visit(xs) {
  const m=latency(xs);
  assert.deepEqual(m,{n:xs.length,p50_ms:oracle(xs,.5),p95_ms:oracle(xs,.95)}); vectors++;
  if(xs.length<6) for(const v of [0,1,4,9]) visit([...xs,v]);
}
visit([]);
assert.equal(latency([1,2,3,100]).p95_ms,100);
assert.notEqual([1,2,3,100].reduce((a,b)=>a+b)/4,oracle([1,2,3,100],.95));
assert.notEqual(latency([1,2,3]).p95_ms,oracle([1,2,3,100],.95));

// Explicit arithmetic oracle for metrics and accounting over outcome patterns.
let accounting=0;
for(let a=0;a<=2;a++) for(let b=0;b<=2;b++) for(const outcome of ['ok','capacity','timeout','pre_adapter_503','pool_timeout','client_timeout','other']) {
  const input={ingest:[{ms:1,attempted:2,accepted:a},{ms:9,attempted:2,accepted:b}],
    reports:[{ms:8,outcome}],elapsedMs:2000,poolMax:4,
    poolSamples:[{total:2,idle:2,waiting:0},{total:3,idle:0,waiting:2}],
    serverSamples:[{connections:5,headroom:9,slots:0,ingestInFlight:true},
      {connections:7,headroom:7,slots:2,ingestInFlight:true}]};
  const m=summarize(input);
  assert.equal(m.ingestion.accepted_events,a+b);
  assert.equal(m.ingestion.failed_events,4-a-b);
  assert.equal(m.ingestion.events_per_second,(a+b)/2);
  assert.equal(m.ingestion.all_attempts.p95_ms,9);
  assert.equal(m.reports.outcomes[outcome],1);
  assert.equal(m.reports.attempts_per_second,.5);assert.equal(m.reports.successful_per_second,outcome === 'ok' ? 0.5 : 0);
  assert.equal(Object.values(m.reports.outcomes).reduce((x,y)=>x+y,0),1);
  assert.equal(m.pool.min_headroom,1); assert.equal(m.pool.peak_waiting,2);
  assert.equal(m.server.min_nonreserved_headroom,7);
  assert.equal(m.server.two_slots_with_ingest_samples,1);
  const base=summarize({...input,reports:[]});
  assert.equal(compare(base,m).workload_valid,a+b===4 && outcome==='ok');
  accounting++;
}
const reference={ingest:[{ms:1,attempted:2,accepted:2},{ms:9,attempted:2,accepted:1}],
  reports:[{ms:1,outcome:'ok'},{ms:100,outcome:'timeout'}],elapsedMs:2000,poolMax:4,
  poolSamples:[{total:3,idle:0,waiting:1}],serverSamples:[{connections:6,headroom:8,slots:2,ingestInFlight:true}]};
const measured=summarize(reference);
const metricControls=[
  [measured.reports.all_attempts.p95_ms,latency([1]).p95_ms,'drop timeout'],
  [measured.ingestion.events_per_second,4/2,'count attempts as accepted'],
  [measured.ingestion.events_per_second,3/2000,'milliseconds as seconds'],
  [measured.pool.min_headroom,0,'idle count as headroom'],
  [measured.ingestion.failed_events,0,'hide rejected events'],
];
for(const [expected,mutant,name] of metricControls) assert.notEqual(expected,mutant,name);
assert.throws(()=>summarize({...reference,poolSamples:[{total:5,idle:0,waiting:0}]}));
assert.throws(()=>summarize({...reference,reports:[{ms:1,outcome:'unknown'}]}));
// Regression: large samples must not be passed as function arguments to Math.max/min.
const largeSamples=Array.from({length:200000},()=>({total:3,idle:0,waiting:1}));
const largeSummary=summarize({...reference,poolSamples:largeSamples,
  serverSamples:Array.from({length:200000},()=>({connections:6,headroom:8,slots:2,ingestInFlight:true}))});
assert.equal(largeSummary.pool.peak_total,3);assert.equal(largeSummary.pool.peak_busy,3);
assert.equal(largeSummary.pool.peak_waiting,1);assert.equal(largeSummary.server.peak_connections,6);
assert.equal(largeSummary.server.peak_slots,2);assert.equal(largeSummary.server.min_nonreserved_headroom,8);

// Finite transition system: three reporting callers and one ingestion caller,
// shared pool size three, two transaction slots. Requests may disconnect after
// admission but still occupy their connection and slot until settlement.
// phase: new, checked, running, detached, done. Independent oracle derives
// required ownership from phase and checks exact sets; model tracks ownership
// explicitly. A checked report can consume a connection without owning a slot.
const R=3,I=3,P=3,S=2;
function explore(mode) {
  const initial={phase:Array(4).fill('new'),conn:[],slots:[]};
  const queue=[[initial,[]]],seen=new Set([JSON.stringify(initial)]);
  let edges=0,exhaustion=false;
  for(let q=0;q<queue.length;q++) {
    const [st,trace]=queue[q];
    const expectedConn=st.phase.flatMap((p,i)=>['checked','running','detached'].includes(p)?[i]:[]);
    const expectedSlots=st.phase.flatMap((p,i)=>i<R&&['running','detached'].includes(p)?[i]:[]);
    if(st.conn.length>P||st.slots.length>S||JSON.stringify(st.conn)!==JSON.stringify(expectedConn)||
      JSON.stringify(st.slots)!==JSON.stringify(expectedSlots)) return {counterexample:trace,states:seen.size,edges};
    if(st.conn.length===P&&st.slots.length<=S&&st.phase[I]==='new') exhaustion=true;
    for(let i=0;i<=I;i++) {
      const p=st.phase[i];
      const emit=(phase,conn=st.conn,slots=st.slots)=>{
        const next={phase:[...st.phase],conn:[...conn].sort((a,b)=>a-b),slots:[...slots].sort((a,b)=>a-b)};
        next.phase[i]=phase; edges++; const key=JSON.stringify(next);
        if(!seen.has(key)){seen.add(key);queue.push([next,[...trace,[i,p,phase]]]);}
      };
      if(p==='new'&&st.conn.length<P) emit('checked',[...st.conn,i]);
      if(p==='checked') {
        if(i===I) emit('running');
        else if(st.slots.length<S||mode==='third-slot') emit('running',st.conn,[...st.slots,i]);
        else emit('done',st.conn.filter(x=>x!==i));
      }
      if(p==='running'&&i<R) emit('detached',mode==='release-on-disconnect'?st.conn.filter(x=>x!==i):st.conn,
        mode==='release-on-disconnect'?st.slots.filter(x=>x!==i):st.slots);
      if(p==='running'||p==='detached') emit('done',mode==='leak-connection'?st.conn:st.conn.filter(x=>x!==i),
        mode==='leak-slot'?st.slots:st.slots.filter(x=>x!==i));
    }
  }
  return {counterexample:null,states:seen.size,edges,exhaustion};
}
const model=explore('correct');assert.equal(model.counterexample,null);assert.ok(model.exhaustion);
const modelControls=['third-slot','release-on-disconnect','leak-connection','leak-slot'].map(name=>{
  const r=explore(name);assert.ok(r.counterexample,name);return {name,trace:r.counterexample};
});
const results={synthetic:true,rank_vectors:vectors,accounting_cases:accounting,
  model,metric_controls:metricControls.map(x=>x[2]),model_controls:modelControls,
  scope:'bounded abstract ownership and metric arithmetic; not PostgreSQL or Neon timing'};

// Actual fixture oracle rejects duplicate/foreign ACKs, corrupted costs,
// dropped ledger rows, wrong identities and page-only/incorrect totals.
const {uuid,verifyAck,checkReport,checkLedgerRows}=await import('./oracle.mjs');
const events=[{event_id:uuid(1)},{event_id:uuid(2)}];
const acks=events.map(e=>({...e,status:'accepted'}));
assert.equal(verifyAck(acks,events),2);
assert.equal(verifyAck([acks[0],{...acks[1],status:'rejected'}],events),1);
const golden=events.map(e=>({id:e.event_id,input:'12000',output:'2500',amount:'0.029600000000',status:'priced',metric:'api_equivalent',currency:'USD'}));
checkLedgerRows(golden,2);
const usage={rows:[{group_key:'synthetic-model',usage_events:'2',input_tokens:'24000',output_tokens:'5000'}],
  totals:{usage_events:'2',input_tokens:'24000',output_tokens:'5000'},has_more:false};
const costs={rows:[{group_key:'synthetic-model',priced_events:'2',unpriced_events:'0',currency:'USD',known_amount:'0.059200000000'}],
  totals:{unpriced_events:'0'},has_more:false};
checkReport(usage,'usage',2,2);checkReport(costs,'costs',2,2);
const fixtureControls=[
  ['duplicate ACK',()=>verifyAck([acks[0],acks[0]],events)],
  ['foreign ACK',()=>verifyAck([acks[0],{...acks[1],event_id:uuid(3)}],events)],
  ['missing ACK',()=>verifyAck([acks[0]],events)],
  ['missing ledger row',()=>checkLedgerRows(golden.slice(0,1),2)],
  ['wrong ledger identity',()=>checkLedgerRows([golden[0],{...golden[1],id:uuid(3)}],2)],
  ['wrong exact cost',()=>checkLedgerRows([golden[0],{...golden[1],amount:'0.296000000000'}],2)],
  ['wrong usage totals',()=>checkReport({...usage,totals:{...usage.totals,input_tokens:'12000'}},'usage',2,2)],
  ['wrong report amount',()=>checkReport({...costs,rows:[{...costs.rows[0],known_amount:'0.029600000000'}]},'costs',2,2)],
  ['stale report count',()=>checkReport(usage,'usage',3,4)],
];
for(const [name,run] of fixtureControls)assert.throws(run,undefined,name);
console.log(JSON.stringify({...results,fixture_oracle_controls:fixtureControls.map(x=>x[0]),fixture_oracle_positive_cases:5},null,2));
