import assert from 'node:assert/strict';
import {AsyncLocalStorage} from 'node:async_hooks';
import {armOrder,armSpec,createRoutingOracle,observePool,screenBlock} from './topology.mjs';

const names=['shared-base','shared-mixed','split-base','split-mixed'];
for(let i=0;i<4;i++) assert.deepEqual(armOrder.map(order=>order[i]).sort(),names);
for(const block of armOrder) assert.deepEqual([...block].sort(),names);
const adjacency=new Set(armOrder.flatMap(row=>row.slice(1).map((arm,i)=>row[i]+' -> '+arm)));
assert.deepEqual(adjacency,new Set(names.flatMap(a=>names.filter(b=>b!==a).map(b=>a+' -> '+b))));
assert.deepEqual(armSpec('shared'),{ingress:8,report:0});
assert.deepEqual(armSpec('split'),{ingress:6,report:2});
assert.throws(()=>armSpec('unknown'),/Unknown topology/);

// Independent truth-table model: authorized (lane, app seat, capacity)
// triples per arm; probe every bounded combination against the oracle.
const cases=[
  ['shared',false,new Set(['ingress/primary/8'])],
  ['shared',true,new Set(['ingress/primary/8','report/primary/8'])],
  ['split',false,new Set(['ingress/primary/6'])],
  ['split',true,new Set(['ingress/primary/6','report/secondary/2'])],
];
let domain=0,allowed=0;
for(const [topology,mixed,truth] of cases) for(const lane of ['ingress','report','other'])
  for(const seat of ['primary','secondary','other']) for(const max of [0,1,2,6,8,9]) {
    const oracle=createRoutingOracle(topology,mixed),context={lane,touches:0};
    oracle.observe(context,seat,max);
    assert.equal(context.touches,1);
    const permits=truth.has(`${lane}/${seat}/${max}`);
    assert.equal(oracle.receipt().faults.unexpected_destination,permits?0:1);
    domain++;if(permits)allowed++;
  }
assert.equal(allowed,6);

const app='synthetic-app',scope=new AsyncLocalStorage();
const makePool=(application_name,max)=>({options:{application_name,max},
  query(){assert.equal(this.options.application_name,application_name);return 'query result';},
  connect(){assert.equal(this.options.application_name,application_name);return 'client';}});
function witness(topology,mixed,mutant) {
  const oracle=createRoutingOracle(topology,mixed),planned=armSpec(topology);
  const primary=observePool(makePool(app,planned.ingress),scope,oracle,app);
  const secondary=observePool(makePool(app+'-report',mutant==='capacity'?3:planned.report),scope,oracle,app);
  const ingress={lane:'ingress',touches:0};
  assert.equal(scope.run(ingress,()=>primary.query()),'query result');
  oracle.complete(ingress,true);
  if(mixed&&mutant!=='no-report') {
    const report={lane:'report',touches:0};
    const destination=topology==='shared'||mutant==='wrong-pool'?primary:secondary;
    if(mutant!=='no-route') assert.equal(scope.run(report,()=>destination.connect()),'client');
    oracle.complete(report,true);
  }
  return oracle.receipt();
}
for(const [kind,mixed] of cases) assert.equal(witness(kind,mixed).valid,true);
const wrong=witness('split',true,'wrong-pool');
assert.equal(wrong.valid,false);assert.equal(wrong.faults.unexpected_destination,1);
const over=witness('split',true,'capacity');
assert.equal(over.valid,false);assert.equal(over.faults.unexpected_destination,1);
const absent=witness('split',true,'no-route');
assert.equal(absent.valid,false);assert.equal(absent.faults.missing_success_route,1);
const vacuous=witness('split',true,'no-report');
assert.equal(vacuous.valid,false);assert.equal(vacuous.successful_routes.report,0);
assert.equal(screenBlock(false,2),'INVALID_MEASUREMENT');
assert.equal(screenBlock(true,0),'FAIL_INGRESS_HEADROOM');
assert.equal(screenBlock(true,2),'HEADROOM_OBSERVED_PERFORMANCE_AND_AVAILABILITY_UNAPPROVED');
console.log(JSON.stringify({route_cases:domain,route_allowed:allowed,positions:16,adjacencies:12,
  positive_arms:4,rejected_controls:['wrong pool','report capacity drift','missing successful route','no report witness'],
  result:'PASS',scope:'bounded route identity, ordering and screening only; PostgreSQL not exercised'}));
