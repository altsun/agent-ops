import { describe, expect, test, vi } from 'vitest';
import { createHandler, digest, type Key } from '../src/index.js';
import type { Database } from '../src/database.js';
import { createHandler as createDashboard } from '../../dashboard/worker.mjs';

const now = new Date('2026-12-31T17:00:01.000Z');
const api = 'https://synthetic-api.example.test';
const from = '2026-12-31T17:00:00.000Z', to = '2027-01-31T17:00:00.000Z';
const timezone = 'Asia/Ho_Chi_Minh';
const filters = new URLSearchParams({from,to,timezone,metric:'api_equivalent',group_by:'model'});
const names = {
  scoped:'synthetic-dashboard-scope-token-0000', mixed:'synthetic-dashboard-mixed-token-0000',
  legacy:'synthetic-cli-report-token-0000', device:'synthetic-dashboard-device-token-0000',
  revoked:'synthetic-dashboard-revoked-token-0000',
};
async function fixture() {
  const record = {id:'11111111-1111-4111-8111-111111111111',slug:'Demo project',group_key:'11111111-1111-4111-8111-111111111111',
    usage_events:'12',input_tokens:'340',output_tokens:null,known_amount:'1.00001',currency:'USD',
    priced_events:'7',unpriced_events:'5',as_of_received_at:'synthetic-not-dashboard-data',
    created_at:'synthetic-not-dashboard-data'};
  const query=vi.fn<Database['query']>().mockResolvedValue([record]);
  const dashboardQuery=vi.fn<NonNullable<Database['dashboardQuery']>>().mockImplementation(async text=>{
    const {group_key,usage_events,input_tokens,output_tokens,known_amount,currency,priced_events,unpriced_events,slug}=record;
    if (text.includes('SELECT id,slug FROM projects')) return [record];
    if (text.includes('count(*) AS usage_events')) return [{
      totals:{usage_events,input_tokens,output_tokens},
      rows:[{group_key,project_label:slug,usage_events,input_tokens,output_tokens}],
    }];
    return [{totals:{unpriced_events},rows:[{group_key,project_label:slug,known_amount,currency,priced_events,unpriced_events}]}];
  });
  const handler=createHandler({query,dashboardQuery},()=>now);
  const keys: Key[] = [
    {hash:await digest(names.scoped),scopes:['dashboard:read'],device_id:null,revoked:false},
    {hash:await digest(names.mixed),scopes:['dashboard:read','reports:read'],device_id:null,revoked:false},
    {hash:await digest(names.legacy),scopes:['reports:read'],device_id:null,revoked:false},
    {hash:await digest(names.device),scopes:['dashboard:read'],device_id:'fixture-device',revoked:false},
    {hash:await digest(names.revoked),scopes:['dashboard:read'],device_id:null,revoked:true},
  ];
  const env={DATABASE_URL:'synthetic-unused',TOKEN_REGISTRY:JSON.stringify(keys),ENVIRONMENT:'test' as const};
  const send=(path:string,token:string=names.scoped,method='GET')=>handler(
    new Request(api+path,{method,headers:{authorization:`Bearer ${token}`}}),env);
  return {send,query,dashboardQuery,handler,env};
}
describe('private dashboard-only capability',()=>{
  test('returns a private 503 before reaching the adapter when both local slots are occupied',async()=>{
    const {send,dashboardQuery}=await fixture();
    const record={id:'11111111-1111-4111-8111-111111111111',slug:'Demo'};
    let markEntered=()=>{}, unblock=()=>{};
    const entered=new Promise<void>(resolve=>{markEntered=resolve;});
    const release=new Promise<void>(resolve=>{unblock=resolve;});
    dashboardQuery.mockImplementation(async ()=>{
      if (dashboardQuery.mock.calls.length===2) markEntered();
      await release;
      return [record];
    });
    const path='/v1/dashboard/projects';
    const pending=[send(path),send(path)];
    try {
      await entered;
      const rejected=await send(path);
      expect(rejected.status).toBe(503);
      expect(rejected.headers.get('cache-control')).toBe('private, no-store');
      await expect(rejected.json()).resolves.toEqual({code:'service_unavailable'});
      expect(dashboardQuery).toHaveBeenCalledTimes(2);
    } finally {
      unblock();
      await expect(Promise.all(pending).then(r=>r.map(v=>v.status))).resolves.toEqual([200,200]);
    }
    expect((await send(path)).status).toBe(200);
  });
  test('admits only summaries and project labels with field projection',async()=>{
    const {send,query,dashboardQuery}=await fixture();
    const summary=await send(`/v1/dashboard/usage?${filters}`);
    expect(summary.status).toBe(200);
    expect(summary.headers.get('cache-control')).toBe('private, no-store');
    await expect(summary.json()).resolves.toEqual({schema_version:1,metric:'usage',from,to,timezone,
      coverage:'received_events_only',page:1,has_more:false,totals:{usage_events:'12',input_tokens:'340',output_tokens:null},rows:[
        {project_label:'Demo project',group_key:'11111111-1111-4111-8111-111111111111',usage_events:'12',input_tokens:'340',output_tokens:null},
      ]});
    const costs=await send(`/v1/dashboard/costs?${filters}`);
    expect((await costs.json()).rows).toEqual([
      {project_label:'Demo project',group_key:'11111111-1111-4111-8111-111111111111',known_amount:'1.00001',currency:'USD',priced_events:'7',unpriced_events:'5'},
    ]);
    const projects=await send('/v1/dashboard/projects');
    expect((await projects.json()).rows).toEqual([{id:'11111111-1111-4111-8111-111111111111',slug:'Demo project'}]);
    expect(dashboardQuery.mock.calls[0]?.[0]).toMatch(/FROM telemetry_events e[\s\S]+GROUP BY 1/);
    expect(dashboardQuery.mock.calls[0]?.[0]).not.toMatch(/currency|cost_evaluations/);
    expect(dashboardQuery.mock.calls[1]?.[0]).toMatch(/LEFT JOIN current_cost_evaluations[\s\S]+GROUP BY 1,2/);
    expect(dashboardQuery.mock.calls[0]?.[1]).toEqual([from,to,timezone,101,0,false]);
    expect(dashboardQuery.mock.calls[1]?.[1]).toEqual([from,to,timezone,101,0,false,'api_equivalent']);
    expect(dashboardQuery).toHaveBeenCalledTimes(3);
    expect(query).not.toHaveBeenCalled();
    expect((await send(`/v1/dashboard/usage?${filters}&page=2`)).status).toBe(200);
    expect(dashboardQuery.mock.lastCall?.[1]).toEqual([from,to,timezone,101,100,false]);
  });
  test('cost summaries select the requested metric without mixing',async()=>{
    const {send,dashboardQuery}=await fixture();
    const estimate=new URLSearchParams(filters); estimate.set('metric','api_estimate');
    const usage=await send(`/v1/dashboard/usage?${estimate}`);
    expect(usage.status).toBe(403);
    expect(dashboardQuery).not.toHaveBeenCalled();
    const cost=await send(`/v1/dashboard/costs?${estimate}`);
    expect(cost.status).toBe(200);
    expect(await cost.json()).toMatchObject({schema_version:1,metric:'api_estimate',from,to,timezone,
      coverage:'received_events_only',page:1,has_more:false});
    expect(dashboardQuery).toHaveBeenCalledTimes(1);
    expect(dashboardQuery.mock.calls[0]?.[0]).toContain('c.metric=$7');
    expect(dashboardQuery.mock.calls[0]?.[1]).toEqual([from,to,timezone,101,0,false,'api_estimate']);
    const invalid=new URLSearchParams(filters); invalid.set('metric','actual');
    expect((await send(`/v1/dashboard/costs?${invalid}`)).status).toBe(403);
    expect(dashboardQuery).toHaveBeenCalledTimes(1);
  });
  test('a malformed database projection fails closed',async()=>{
    const {send,query,dashboardQuery}=await fixture();
    dashboardQuery.mockResolvedValueOnce([{group_key:'synthetic',usage_events:5,input_tokens:'9',output_tokens:null}]);
    const response=await send(`/v1/dashboard/usage?${filters}`);
    expect(response.status).toBe(503);
    expect(await response.json()).toEqual({code:'service_unavailable'});
    expect(response.headers.get('cache-control')).toBe('private, no-store');
  });
  test('denials cannot query the database, and legacy CLI access still works',async()=>{
    const {send,query,dashboardQuery}=await fixture();
    const dashboardPath=`/v1/dashboard/usage?${filters}`;
    for(const path of ['/v1/projects','/v1/devices','/v1/expenses','/v1/events/export','/v1/quality','/v1/budgets/status',
      `/v1/usage?${filters}`,`/v1/costs?${filters}`,'/v1/dashboard/devices',
      dashboardPath+'&device_id=synthetic',dashboardPath+'&project_id=synthetic',
      dashboardPath.replace('model','device'),dashboardPath.replace('2026-12-31','2025-12-31'),
      '/v1/dashboard/projects?limit=10']) {
      expect((await send(path)).status).toBe(403);
    }
    for (const token of [names.legacy,names.device,names.mixed]) {
      expect((await send(dashboardPath,token)).status).toBe(403);
    }
    expect((await send('/v1/devices',names.mixed)).status).toBe(403);
    expect((await send(dashboardPath,names.revoked)).status).toBe(401);
    expect((await send(dashboardPath,names.scoped,'POST')).status).toBe(403);
    expect((await send('/v1/events/batch',names.scoped,'POST')).status).toBe(403);
    expect(query).not.toHaveBeenCalled();
    expect(dashboardQuery).not.toHaveBeenCalled();
    expect((await send(`/v1/usage?${filters}`,names.legacy)).status).toBe(200);
    expect((await send('/v1/projects',names.legacy)).status).toBe(200);
    expect(query).toHaveBeenCalledTimes(2);
  });
  test('the Worker uses only the dedicated routes and cannot use a CLI token',async()=>{
    const {handler,env,dashboardQuery}=await fixture();
    const urls: string[]=[];
    const transport: typeof fetch = async (target,init)=>{
      const request=new Request(target,init);
      urls.push(new URL(request.url).pathname);
      return handler(request,env);
    };
    const worker=createDashboard({transport,clock:()=>now});
    const aud='a'.repeat(64), owner='owner@example.test';
    const webEnv={DASHBOARD_ACCESS_AUD:aud,DASHBOARD_OWNER_EMAIL:owner,DASHBOARD_MODE:'live',
      DASHBOARD_REPORT_ORIGIN:api,DASHBOARD_REPORT_TOKEN:names.scoped};
    const ctx={access:{aud,async getIdentity(){return {email:owner};}}};
    const request=new Request('https://synthetic-dashboard.example.test/?group=project');
    const response=await worker(request,webEnv,ctx);
    expect(response.status).toBe(200);
    const html=await response.text();
    expect(html).toContain('Demo project');
    expect(html).not.toContain(names.scoped);
    expect(urls).toEqual(['/v1/dashboard/usage','/v1/dashboard/costs']);
    expect(dashboardQuery).toHaveBeenCalledTimes(2);
    const wrong=await worker(request,{...webEnv,DASHBOARD_REPORT_TOKEN:names.legacy},ctx);
    expect(wrong.status).toBe(503);
    expect(dashboardQuery).toHaveBeenCalledTimes(2);
  });
});
