import {describe,it,expect,vi} from 'vitest';
import {readFileSync} from 'node:fs';
import {batch,environment,event,fixture} from './helpers.js';
import {createHandler,validEvent} from '../src/index.js';
import {managementWrite} from '../src/management.js';

describe('canonical contract and security boundary',()=>{
  it('validates the pricing attestation contract before querying the database',async()=>{
    const path='/v1/pricing/attest';
    const syntheticAttestation={schema_version:1,event_id:fixture.event.event_id,
      processing_tier:'standard',verified_input_tokens:272000,
      verification_source:'operator_reviewed_provider_request',evidence_sha256:'a'.repeat(64)};
    const query=vi.fn().mockResolvedValue([{result:{duplicate:false}}]);
    for(const change of [{schema_version:2},{event_id:'invalid'},{processing_tier:'ultrafast'},
      {verified_input_tokens:272001},{verified_input_tokens:0.5},
      {evidence_sha256:'A'.repeat(64)},{verification_source:undefined},{unexpected:true}]) {
      const response=await managementWrite(path,{...syntheticAttestation,...change},()=>({query}),true);
      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({code:'invalid_pricing_attestation'});
    }
    expect(query).not.toHaveBeenCalled();
    expect((await managementWrite(path,syntheticAttestation,()=>({query}),true)).status).toBe(200);
    expect(query).toHaveBeenCalledWith('SELECT attest_pricing_context($1::jsonb) AS result',
      [JSON.stringify(syntheticAttestation)]);
  });
  it('validates DeepSeek scheduled pricing import and activation before querying the database',async()=>{
    const importBody=JSON.parse(readFileSync('config/deepseek-pricing-import.2026-12-21.json','utf8'));
    const query=vi.fn().mockResolvedValue([{result:{imported:2,duplicate:false}}]);
    for(const change of [{schema_version:2},{import_id:'invalid'},
      {pricing_evidence_sha256:'missing'},{catalog:{...importBody.catalog,prototype_only:true}}]) {
      const response=await managementWrite('/v1/pricing/deepseek/import',
        {...importBody,...change},()=>({query}),true);
      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({code:'invalid_deepseek_pricing_import'});
    }
    expect(query).not.toHaveBeenCalled();
    expect((await managementWrite('/v1/pricing/deepseek/import',importBody,()=>({query}),true)).status)
      .toBe(200);
    expect(query).toHaveBeenCalledWith('SELECT import_deepseek_scheduled_pricing($1::jsonb) AS result',
      [JSON.stringify(importBody)]);
    query.mockClear();
    const action={schema_version:1,action_id:'00000000-0000-0000-0000-000000000001',
      version_id:'deepseek-flash-2026-12-05',action:'activate',review_sha256:'a'.repeat(64)};
    for(const change of [{schema_version:0},{action_id:'invalid'},{version_id:'has space'},
      {action:'delete'},{review_sha256:'A'.repeat(64)},{extra:true}]) {
      const response=await managementWrite('/v1/pricing/deepseek/status',
        {...action,...change},()=>({query}),true);
      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({code:'invalid_deepseek_pricing_activation'});
    }
    expect(query).not.toHaveBeenCalled();
    expect((await managementWrite('/v1/pricing/deepseek/status',action,()=>({query}),true)).status)
      .toBe(200);
    expect(query).toHaveBeenCalledWith('SELECT set_deepseek_rate_version_status($1::jsonb) AS result',
      [JSON.stringify(action)]);
    query.mockClear();
    const declaration={schema_version:1,
      declaration_id:'00000000-0000-0000-0000-000000000002',
      project_id:'00000000-0000-0000-0000-000000000003',billing_mode:'api_metered',
      effective_from:'2026-12-01T00:00:00Z',effective_to:null,review_sha256:'a'.repeat(64)};
    for(const change of [{billing_mode:'chatgpt_subscription'},{effective_from:'yesterday'},
      {effective_to:'2026-12-01T00:00:00'},{project_id:'invalid'},{extra:true}]) {
      const response=await managementWrite('/v1/pricing/deepseek/declare-billing',
        {...declaration,...change},()=>({query}),true);
      expect(response.status).toBe(400);
      expect(await response.json()).toEqual({code:'invalid_deepseek_pricing_declaration'});
    }
    expect(query).not.toHaveBeenCalled();
    expect((await managementWrite('/v1/pricing/deepseek/declare-billing',declaration,
      ()=>({query}),true)).status).toBe(200);
    expect(query).toHaveBeenCalledWith('SELECT declare_deepseek_billing_mode($1::jsonb) AS result',
      [JSON.stringify(declaration)]);
  });
  it('fixture metadata is explicitly synthetic outside the envelope',()=>{
    expect(fixture.synthetic).toBe(true); expect(validEvent(fixture.event)).toBe(true);
    expect(validEvent({...fixture.event,synthetic:true})).toBe(false);
  });
  it.each([
    {usage:null}, {model:null},
    {usage:{...fixture.event.usage,input_tokens:null,output_tokens:null,cached_input_tokens:null}}
  ])('accepts unknown values without coercing zero',change=>expect(validEvent(event(change))).toBe(true));
  it.each([
    {prompt:'secret'}, {occurred_at:'yesterday'}, {usage:{}},
    {usage:{...fixture.event.usage,input_tokens:-1}},
    {usage:{...fixture.event.usage,input_tokens:9007199254740992}},
    {usage:{...fixture.event.usage,cached_input_tokens:12001}},
    {usage:{...fixture.event.usage,reasoning_output_tokens:2501}},
    {usage:{...fixture.event.usage,cache_write_input_tokens:-1}},
    {usage:{...fixture.event.usage,cache_write_input_tokens:true}},
    {usage:{...fixture.event.usage,cache_write_input_tokens:4001}},
    {event_kind:'session.ended'}
  ])('rejects malformed or unsafe event',change=>expect(validEvent(event(change))).toBe(false));
  it('accepts cache writes and legacy usage without a write count',()=>{
    expect(validEvent(event({usage:{...fixture.event.usage,cache_write_input_tokens:3000}})))
      .toBe(true);
    const {cache_write_input_tokens,...legacy}=fixture.event.usage;
    expect(validEvent(event({usage:legacy}))).toBe(true);
    expect(validEvent(event({usage:{...legacy,cache_write_input_tokens:null}}))).toBe(true);
  });
  it('accepts the DeepSeek Harness import provider and rejects unknown providers',()=>{
    expect(validEvent(event({agent_provider:'deepseek_harness',source:'normalized_import'})))
      .toBe(true);
    expect(validEvent(event({agent_provider:'other_harness'}))).toBe(false);
    expect(validEvent(event({agent_provider:null}))).toBe(false);
  });
  it('does not query DB for health, invalid/revoked auth, device mismatch or invalid schema',async()=>{
    const query=vi.fn(); const handler=createHandler({query}); const env=await environment();
    expect((await handler(new Request('http://localhost/healthz'),env)).status).toBe(200);
    for(const secret of ['bad','revoked-token'])
      expect((await handler(batch([event()],secret),env)).status).toBe(401);
    const bad=await (await handler(batch([event({prompt:'DO NOT STORE'})]),env)).json();
    expect(bad.results[0].code).toBe('invalid_event');
    const mismatch=await (await handler(batch([event({device_id:crypto.randomUUID()})]),env)).json();
    expect(mismatch.results[0].code).toBe('device_mismatch');
    expect(query).not.toHaveBeenCalled();
  });
  it('rejects unsafe metadata before storage and omits unsafe legacy exports',async()=>{
    const query=vi.fn(); const handler=createHandler({query}); const env=await environment();
    const safe=event();
    const unsafe=[event({project_slug:'/home/synthetic/private'}),
      event({model:'sk-synthetic-secret'}),event({account_alias:'synthetic@example.invalid'})];
    const ingest=await (await handler(batch(unsafe),env)).json();
    expect(ingest.results.map((row: {code:string})=>row.code)).toEqual(
      ['invalid_event','invalid_event','invalid_event']);
    expect(query).not.toHaveBeenCalled();

    const as_of='2026-12-01T12:34:56.123456Z';
    query.mockResolvedValue([...unsafe,safe].map(envelope=>({event_id:envelope.event_id,envelope,as_of})));
    const exported=await handler(new Request(
      'http://localhost/v1/events/export?from=2026-11-01T00:00:00Z&to=2026-12-01T00:00:00Z',
      {headers:{authorization:'Bearer synthetic-report-token'}}),env);
    expect(exported.status).toBe(200);
    expect(await exported.json()).toMatchObject({events:[safe],as_of,next_cursor:null});
  });
  it('enforces body limits and read scope before database access',async()=>{
    const query=vi.fn(); const handler=createHandler({query}); const env=await environment();
    const req=new Request('http://localhost/v1/events/batch',{method:'POST',headers:{
      authorization:'Bearer synthetic-upload-token','content-type':'application/json'},body:' '.repeat(131073)});
    expect((await handler(req,env)).status).toBe(413);
    expect((await handler(new Request('http://localhost/v1/costs',{
      headers:{authorization:'Bearer synthetic-upload-token'}}),env)).status).toBe(403);
    expect(query).not.toHaveBeenCalled();
  });
  it('rejects same-batch conflicting IDs before DB and collapses equal ones',async()=>{
    const a=event();
    const query=vi.fn().mockResolvedValue([{results:[{event_id:a.event_id,status:'accepted'}]}]);
    const handler=createHandler({query}); const env=await environment();
    const conflict=await (await handler(batch([a,{...a,model:'different'}]),env)).json();
    expect(conflict.results[0].code).toBe('event_id_conflict');
    expect(query).not.toHaveBeenCalled();
    expect((await handler(batch([a,a]),env)).status).toBe(200);
    expect(JSON.parse(query.mock.calls[0]![1][0])).toHaveLength(1);
  });
  it('returns no ACK when commit fails and does not expose error text',async()=>{
    const handler=createHandler({query:async()=>{throw new Error('secret connection URL');}});
    const result=await handler(batch([event()]),await environment());
    expect(result.status).toBe(503);
    expect(await result.text()).not.toContain('secret');
  });
  it('rejects malformed report ranges and calendar dates before database access',async()=>{
    const query=vi.fn(); const handler=createHandler({query}); const env=await environment();
    for(const from of ['2026-02-30T00:00:00Z','2026-11-01T00:00Z','yesterday']) {
      const request=new Request('http://localhost/v1/costs?from='+encodeURIComponent(from)+
        '&to=2026-12-01T00:00:00Z',{headers:{authorization:'Bearer synthetic-report-token'}});
      expect((await handler(request,env)).status).toBe(400);
    }
    expect(query).not.toHaveBeenCalled();
  });
});
