// Evidence-only orchestration and driver-boundary topology oracle.
import assert from 'node:assert/strict';

// Four-arm Williams square: every arm appears at every position exactly
// once and every distinct ordered adjacency appears exactly once.
export const armOrder=Object.freeze([
  Object.freeze(['shared-base','shared-mixed','split-mixed','split-base']),
  Object.freeze(['shared-mixed','split-base','shared-base','split-mixed']),
  Object.freeze(['split-base','split-mixed','shared-mixed','shared-base']),
  Object.freeze(['split-mixed','shared-base','split-base','shared-mixed']),
]);
export function armSpec(topology) {
  assert.ok(topology==='shared'||topology==='split','Unknown topology');
  return topology==='shared'?{ingress:8,report:0}:{ingress:6,report:2};
}

// The independent oracle reads the destination's own pg.Pool options at
// the call boundary, not the handler name and not the routing decision.
// The observer label is never one of the timed destinations.
export function observePool(target,scope,oracle,app) {
  return new Proxy(target,{get(pool,property){
    const value=Reflect.get(pool,property,pool);
    if(property==='query'||property==='connect') return (...args)=>{
      const context=scope.getStore();
      if(context) {
        const label=pool.options.application_name,max=pool.options.max;
        const seat=label===app?'primary':label===app+'-report'?'secondary':'other';
        oracle.observe(context,seat,max);
      }
      return value.apply(pool,args);
    };
    return typeof value==='function'?value.bind(pool):value;
  }});
}

export function createRoutingOracle(topology,mixed) {
  assert.ok(topology==='shared'||topology==='split','Unknown topology');
  assert.equal(typeof mixed,'boolean');
  const calls={ingress:0,report:0},positive={ingress:0,report:0};
  const faults={unexpected_destination:0,missing_success_route:0};
  return {
    observe(context,seat,max){
      context.touches++;
      const lane=context.lane;
      if(lane==='ingress'||lane==='report') calls[lane]++;
      // This table is the operation-to-physical-pool contract. It does
      // not call armSpec and does not trust a route-returned identifier.
      const allowed=topology==='shared'
        ?(lane==='ingress'||(lane==='report'&&mixed))&&seat==='primary'&&max===8
        :(lane==='ingress'&&seat==='primary'&&max===6)||
          (mixed&&lane==='report'&&seat==='secondary'&&max===2);
      if(!allowed) faults.unexpected_destination++;
    },
    complete(context,success){
      if(!success)return; // A denied report may correctly make no DB call.
      if((context.lane!=='ingress'&&context.lane!=='report')||context.touches===0) {
        faults.missing_success_route++;return;
      }
      positive[context.lane]++;
    },
    receipt(){
      return {calls:{...calls},successful_routes:{...positive},faults:{...faults},
        valid:faults.unexpected_destination===0&&faults.missing_success_route===0&&
          positive.ingress>0&&(mixed?positive.report>0:(calls.report===0&&positive.report===0))};
    },
  };
}

export function screenBlock(measurementValid,ingressSpare) {
  assert.equal(typeof measurementValid,'boolean');
  assert.ok(Number.isInteger(ingressSpare)&&ingressSpare>=0);
  if(!measurementValid) return 'INVALID_MEASUREMENT';
  if(ingressSpare===0) return 'FAIL_INGRESS_HEADROOM';
  // No performance/availability SLO or activation can be inferred.
  return 'HEADROOM_OBSERVED_PERFORMANCE_AND_AVAILABILITY_UNAPPROVED';
}
