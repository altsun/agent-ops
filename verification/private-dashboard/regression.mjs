import assert from "node:assert/strict";
import test from "node:test";
import { createHandler, monthOptions } from "../../services/dashboard/worker.mjs";
import { env, context, NOW, fakeReport } from "./fixtures.mjs";

const req = (path, init) => new Request("https://dashboard.example.test" + path, init);
test("live HTML uses two exact read-only routes, masks unknowns and preserves precise values", async () => {
  const calls=[];
  const handler=createHandler({clock:()=>NOW,transport:(url,options)=>{
    calls.push([new URL(url),options]);
    return fakeReport(url);
  }});
  const response=await handler(req("/?group=project&month=2026-12"),env,context);
  const body=await response.text();
  assert.equal(response.status,200);
  assert.equal(response.headers.get("cache-control"),"private, no-store");
  assert.match(response.headers.get("content-security-policy"), /frame-ancestors 'none'/);
  assert.match(body,/Demo &lt;example&gt;/);
  assert.match(body,/90,071,992,547,409,930,001/);
  assert.match(body,/1\.123456789012345678901234 USD/);
  assert.match(body,/Chưa biết/);
  for (const banned of ["11111111-1111-4111-8111-111111111111",env.DASHBOARD_REPORT_TOKEN,"private-unrelated-field","owner@example.test","<script"])
    assert.ok(!body.includes(banned));
  assert.deepEqual(calls.map(([url])=>url.pathname),["/v1/dashboard/usage","/v1/dashboard/costs"]);
  for(const [url,opts] of calls) {
    assert.equal(url.origin,env.DASHBOARD_REPORT_ORIGIN);
    assert.equal(opts.method,"GET");
    assert.equal(opts.redirect,"error");
    assert.equal(opts.headers.Authorization,`Bearer ${env.DASHBOARD_REPORT_TOKEN}`);
  }
  assert.equal(calls[0][0].searchParams.get("from"),"2026-11-30T17:00:00.000Z");
  assert.equal(calls[0][0].searchParams.get("to"),"2026-12-31T17:00:00.000Z");
});

test("month window crosses the Vietnam boundary and leap February exactly", () => {
  assert.deepEqual(monthOptions(new Date("2028-02-29T16:59:59Z"))[0], {
    key:"2028-02",from:"2028-01-31T17:00:00.000Z",to:"2028-02-29T17:00:00.000Z",
  });
  assert.equal(monthOptions(new Date("2028-02-29T17:00:00Z"))[0].key,"2028-03");
  assert.equal(monthOptions(NOW)[0].key,"2027-01");
});

test("spoofed request credentials, token failure and invalid configuration do not disclose reports", async () => {
  let calls=0;
  const handler=createHandler({clock:()=>NOW,transport:()=>{calls++;throw Error("secret");}});
  const forged=req("/",{headers:{"cf-access-authenticated-user-email":env.DASHBOARD_OWNER_EMAIL,
    "cf-access-jwt-assertion":"fixture-only",authorization:`Bearer ${env.DASHBOARD_REPORT_TOKEN}`}});
  for(const [given,status] of [[undefined,403],[{access:{aud:env.DASHBOARD_ACCESS_AUD,getIdentity(){throw Error("secret");}}},403],[context,503]]) {
    const response=await handler(forged,env,given);
    assert.equal(response.status,status);
    assert.doesNotMatch(await response.text(), /fixture-only|secret|owner@/);
  }
  assert.equal(calls,2); // only the authenticated request attempts reports
  for(const origin of ["http://reports.example.test","https://example.test/path","https://example.test?query","https://user@example.test"]) {
    assert.equal((await handler(req("/"),{...env,DASHBOARD_REPORT_ORIGIN:origin},context)).status,503);
  }
  assert.equal(calls,2);
});

test("bad upstream responses fail closed instead of falling back to sample data", async () => {
  const cases=[
    () => Response.redirect("https://elsewhere.example.test/"),
    () => new Response("unredacted upstream failure",{status:500}),
    () => new Response("unredacted wrong type"),
    () => Response.json({scope:"synthetic",rows:[]}),
    () => new Response(" ".repeat(1024*1024+1),{headers:{"content-type":"application/json"}}),
    url => {const u=new URL(url);u.searchParams.set("from","mismatched");return fakeReport(u.toString());},
  ];
  for(const transport of cases) {
    const handler=createHandler({clock:()=>NOW,transport});
    const response=await handler(req("/"),env,context);
    assert.equal(response.status,503);
    assert.doesNotMatch(await response.text(), /unredacted|Dữ liệu giả lập|elsewhere/);
  }
});

test("synthetic presentation remains protected and never calls the transport", async () => {
  let calls=0;
  const handler=createHandler({clock:()=>NOW,transport:()=>{calls++;throw Error("no network");}});
  const sample={...env,DASHBOARD_MODE:"synthetic"};
  const response=await handler(req("/?group=day"),sample,context);
  assert.match(await response.text(),/Dữ liệu giả lập/);
  assert.equal((await handler(req("/"),sample,{})).status,403);
  assert.equal(calls,0);
});

test("page links preserve the other section and totals come from the entire month", async () => {
  const calls=[];
  const handler=createHandler({clock:()=>NOW,transport:async url=>{
    const u=new URL(url);
    const result=await fakeReport(url).json();
    calls.push([result.metric,result.page]);
    if(result.metric==="usage" && result.page===2) {
      result.rows=Array.from({length:100},()=>({...result.rows[0],usage_events:"1"}));
      result.has_more=true;
    }
    return Response.json(result);
  }});
  const response=await handler(req("/?group=project&month=2026-12&usage_page=2&cost_page=3"),env,context);
  assert.equal(response.status,200);
  const body=await response.text();
  assert.deepEqual(calls,[["usage",2],["api_equivalent",3]]);
  assert.match(body,/<small>Lượt đã nhận<\/small><strong>15<\/strong>/);
  assert.match(body,/<small>Lượt chưa có giá<\/small><strong>5<\/strong>/);
  assert.match(body,/rel="next" href="\?group=project&amp;month=2026-12&amp;usage_page=3&amp;cost_page=3#usage"/);
  assert.match(body,/rel="prev" href="\?group=project&amp;month=2026-12&amp;usage_page=2&amp;cost_page=2#cost"/);
  for(const untrusted of ["0","001","-1","1.0","1%0A","1e2","10000000000","1&usage_page=2"]) {
    assert.equal((await handler(req("/?usage_page="+untrusted),env,context)).status,400);
  }
  assert.equal(calls.length,2,"invalid requests must not call the reporting API");
});
