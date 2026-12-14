// Synthetic bounded model for the dashboard-only admission policy.
import assert from 'node:assert/strict';
import {admittedDashboardSql,makeDashboardAdmission,unwrapDashboardRows} from '../../services/api/src/dashboard-admission.mjs';

const N = 4;
const query = admittedDashboardSql('SELECT $1::text AS fixture');
const keys = [...query.matchAll(/pg_try_advisory_xact_lock\((\d+), (\d+)\)/g)].map(([,family,slot])=>family+':'+slot);
assert.equal(keys.length,2);
assert.equal(new Set(keys).size,2);
assert.match(query,/CASE WHEN[\s\S]+THEN to_jsonb\(ARRAY\(SELECT[\s\S]+ELSE NULL::jsonb END/);

function check(mode) {
  // 0: new, 1: active, 2: client gone but transaction unsettled, 3: done or denied.
  const initial={requests:Array(N).fill(0),slots:Array(keys.length).fill(-1)};
  const queue=[[initial,[]]];
  const seen=new Set([JSON.stringify(initial)]);
  let transitions=0;
  for(let j=0;j<queue.length;j++) {
    const [state,trace]=queue[j];
    const {requests,slots}=state;
    const active=requests.flatMap((v,i)=>v===1||v===2?[i]:[]);
    if(active.length>keys.length || active.some(i=>!slots.includes(i)) ||
      slots.some(i=>i!==-1&&!active.includes(i))) return {trace,states:seen.size,transitions};
    for(let i=0;i<N;i++) {
      const next={requests:[...requests],slots:[...slots]};
      if(requests[i]===0) {
        const slot=slots.indexOf(-1);
        const allowed=mode==='per-instance'
          ?active.filter(id=>id%2===i%2).length<keys.length:slot!==-1;
        next.requests[i]=allowed?1:3;
        if(allowed && slot!==-1) next.slots[slot]=i;
      } else if(requests[i]===1) {
        next.requests[i]=2;
        if(mode==='release-on-disconnect') next.slots[slots.indexOf(i)]=-1;
      } else if(requests[i]===2) {
        next.requests[i]=3;
        next.slots[slots.indexOf(i)]=-1;
      } else continue;
      transitions++;
      const key=JSON.stringify(next);
      if(!seen.has(key)) {seen.add(key);queue.push([next,[...trace,[i,requests[i],next.requests[i]]]]);}
      // Settlement without a disconnect is also possible.
      if(requests[i]===1) {
        const settled={requests:[...requests],slots:[...slots]};
        settled.requests[i]=3; settled.slots[slots.indexOf(i)]=-1;
        transitions++;
        const key=JSON.stringify(settled);
        if(!seen.has(key)){seen.add(key);queue.push([settled,[...trace,[i,1,3]]]);}
      }
    }
  }
  return {trace:null,states:seen.size,transitions};
}

const result=check('shared');
assert.equal(result.trace,null);
for (const mode of ['per-instance','release-on-disconnect']) assert.ok(check(mode).trace,mode);
const admit=makeDashboardAdmission();
let resolve,reject;
const a=admit(()=>new Promise(done=>{resolve=done;}));
const b=admit(()=>new Promise((_,fail)=>{reject=fail;}));
await assert.rejects(admit(()=>assert.fail('did not block before invoking work')),/dashboard_capacity/);
reject(Error('synthetic adapter failure'));
await assert.rejects(b,/synthetic adapter failure/);
await admit(async()=>1);
resolve(2);
assert.equal(await a,2);
assert.throws(()=>unwrapDashboardRows([{report_rows:null}]),/dashboard_capacity/);
assert.deepEqual(unwrapDashboardRows([{report_rows:[]}]),[]);
console.log(`Dashboard admission: ${result.states} states, ${result.transitions} transitions; two rejected controls.`);
