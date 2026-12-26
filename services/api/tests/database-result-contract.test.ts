import {describe,expect,it,vi} from 'vitest';
import {createHandler,digest} from '../src/index.js';
import {batch,environment,event,fixture} from './helpers.js';

const unavailable={code:'service_unavailable'};
const attestation={schema_version:1,event_id:fixture.event.event_id,
  processing_tier:'standard',verified_input_tokens:272000,
  verification_source:'operator_reviewed_provider_request',evidence_sha256:'a'.repeat(64)};

async function adminRequest() {
  const env=await environment();
  env.TOKEN_REGISTRY=JSON.stringify([...JSON.parse(env.TOKEN_REGISTRY), {
    hash:await digest('synthetic-admin-token'),device_id:null,scopes:['admin:write'],revoked:false,
  }]);
  const request=new Request('http://localhost/v1/pricing/attest',{method:'POST',
    headers:{'Authorization':'Bearer synthetic-admin-token','Content-Type':'application/json'},
    body:JSON.stringify(attestation)});
  return {env,request};
}
describe('database result admission boundary',()=>{
  it('does not acknowledge malformed or ambiguous administrative results',async()=>{
    for(const rows of [[],[{result:null}],[{result:[]}],[{result:'wrong'}],
      [{result:{duplicate:false}},{result:{duplicate:true}}],[{wrong:{duplicate:false}}]]) {
      const query=vi.fn().mockResolvedValue(rows);const handler=createHandler({query});
      const {env,request}=await adminRequest();
      const response=await handler(request,env);
      expect(response.status).toBe(503);
      expect(await response.json()).toEqual(unavailable);
      expect(query).toHaveBeenCalledTimes(1);
    }
    const query=vi.fn().mockResolvedValue([{result:{duplicate:false}}]);
    const {env,request}=await adminRequest();
    const response=await createHandler({query})(request,env);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({duplicate:false});
  });
  it('does not emit a successful budget list for a non-array database result',async()=>{
    const env=await environment();
    const request=()=>new Request('http://localhost/v1/budgets/status',
      {headers:{Authorization:'Bearer synthetic-report-token'}});
    for(const rows of [[{result:null}],[{result:{}}],[{result:[null]}],[{result:[]},{result:[]}]]) {
      const response=await createHandler({query:vi.fn().mockResolvedValue(rows)})(request(),env);
      expect(response.status).toBe(503);
      expect(await response.json()).toEqual(unavailable);
    }
    const response=await createHandler({query:vi.fn().mockResolvedValue([{result:[]}])})(request(),env);
    expect(response.status).toBe(200);
    expect(await response.json()).toEqual({coverage:'received_events_only',rows:[]});
  });
  it('accepts canonical database UUIDs for mixed-case request IDs',async()=>{
    const env=await environment();
    const a=event({event_id:'A1B2C3D4-E5F6-4A7B-8C9D-0E1F2A3B4C5D'});
    const b=event({event_id:'f1E2d3C4-B5a6-4789-8ABC-0D1e2F3a4B5c'});
    const expected=[a,b].map(e=>({event_id:e.event_id.toLowerCase(),status:'accepted'}));
    const query=vi.fn().mockResolvedValue([{results:expected}]);
    const response=await createHandler({query})(batch([a,b]),env);
    expect(response.status).toBe(200);
    expect((await response.json()).results).toEqual(expected);
    const noncanonical=[{...expected[0],event_id:a.event_id},expected[1]];
    const bad=await createHandler({query:vi.fn().mockResolvedValue([{results:noncanonical}])})(batch([a,b]),env);
    expect(bad.status).toBe(503);
    expect(await bad.json()).toEqual(unavailable);
  });
  it('does not acknowledge incomplete, duplicate, foreign or invalid event results',async()=>{
    const env=await environment();const a=event(),b=event(),foreign=event();
    const okA={event_id:a.event_id,status:'accepted'};
    const okB={event_id:b.event_id,status:'duplicate'};
    for(const results of [[],[okA],[okA,okA],[okA,{...okB,event_id:foreign.event_id}],
      [okA,{...okB,status:'unknown'}],[okA,{...okB,extra:'fixture'}]]) {
      const response=await createHandler({query:vi.fn().mockResolvedValue([{results}])})(batch([a,b]),env);
      expect(response.status).toBe(503);
      expect(await response.json()).toEqual(unavailable);
    }
    const response=await createHandler({query:vi.fn().mockResolvedValue([{results:[okB,okA]}])})(batch([a,b]),env);
    expect(response.status).toBe(200);
    expect((await response.json()).results).toEqual([okB,okA]);
  });
});
