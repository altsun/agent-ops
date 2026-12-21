import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {dashboardReadPolicy,monthOptions} from "../../services/dashboard/report-policy.mjs";

const base = "https://synthetic-api.example.test";
const scopes = [["dashboard:read"],["reports:read"],["events:write"],[],
  ["dashboard:read","reports:read"],["dashboard:read","admin:write"],["dashboard:read","dashboard:read"]];
const methods = ["GET","HEAD","POST","OPTIONS"];
const paths = ["/v1/dashboard/usage","/v1/dashboard/costs","/v1/dashboard/projects",
  "/v1/usage","/v1/costs","/v1/projects","/v1/events/export","/v1/devices","/v1/expenses","/v1/dashboard/devices"];
const clocks = [
  {now:"2026-12-31T16:59:59Z", locals:["2026-12","2026-11","2026-10"]},
  {now:"2026-12-31T17:00:00Z", locals:["2027-01","2026-12","2026-11"]},
  {now:"2028-02-29T16:59:59Z", locals:["2028-02","2028-01","2027-12"]},
];
const hcm = "Asia/Ho_Chi_Minh";
// Independent epoch oracle: derive midnight on each explicit month edge and
// subtract UTC+07. Do not use the implementation to generate expected inputs.
const windowFor = key => {
  const [year,month]=key.split("-").map(Number);
  return [month-1,month].map(m=>new Date(Date.UTC(year,m,1,0)-25200000).toISOString());
};
const query = ([from,to],group="model",metric="api_equivalent",timezone=hcm) =>
  new URLSearchParams({from,to,group_by:group,metric,timezone}).toString();
function scenario(fn, ctx, method, path, queryCase, key) {
  const url = new URL(path+(queryCase.value?`?${queryCase.value}`:""),base);
  const namespaceRead=path==="/v1/dashboard/usage"||path==="/v1/dashboard/costs";
  const kind=path.endsWith("usage")?"usage":"costs";
  const admitted=typeof queryCase.admitted==="boolean"?queryCase.admitted:!!queryCase.admitted?.[kind];
  const expected=method==="GET"&&key.scopes.join("|")==="dashboard:read"&&key.device_id===null&&(
    (namespaceRead&&admitted)|| (path==="/v1/dashboard/projects"&&!queryCase.value));
  const result=fn(method,url,key,new Date(ctx.now));
  assert.equal(!!result,expected);
  if(expected&&namespaceRead) assert.deepEqual(result,{
    kind,group:queryCase.group,from:queryCase.from,to:queryCase.to,page:queryCase.page??1,metric:queryCase.metric??"api_equivalent"});
  else if(expected) assert.deepEqual(result,{kind:"projects"});
}
function cases(ctx) {
  const valid = ctx.locals.map(windowFor);
  const first = valid[0];
  return [
    ...valid.flatMap(w=>["model","project","day"].flatMap(group=>[
      {value:query(w,group),admitted:{usage:true,costs:true},group,from:w[0],to:w[1],metric:"api_equivalent"},
      {value:query(w,group,"api_estimate"),admitted:{usage:false,costs:true},group,from:w[0],to:w[1],metric:"api_estimate"},
    ])),
    ...[1,2,9999999999].map(page=>({value:query(first)+"&page="+page,admitted:{usage:true,costs:true},page,group:"model",from:first[0],to:first[1],metric:"api_equivalent"})),
    {value:query(first,"model","api_estimate")+"&page=2",admitted:{usage:false,costs:true},page:2,group:"model",from:first[0],to:first[1],metric:"api_estimate"},
    ...["",query(first,"device"),query(first,"config_revision"),query(first,"model","actual"),
      query(first,"model","usage"),
      query(first,"model","api_equivalent","UTC"),query(first)+"&device_id=synthetic",
      query(first)+"&project_id=synthetic",query(first)+"&group_by=model",
      ...["0","01","-1","1.2","1e2","10000000000","1%0A","1&page=2",""].map(page=>query(first)+"&page="+page),
      query(windowFor("2026-02")),query([first[0],valid[1][1]]),
      query([first[0].replace("17:00","17:01"),first[1]])]
      .map(value=>({value,admitted:false})),
  ];
}
let checked=0;
for(const ctx of clocks) {
  assert.deepEqual(monthOptions(new Date(ctx.now)).map(m=>[m.key,m.from,m.to]),ctx.locals.map(k=>[k,...windowFor(k)]));
  for(const method of methods) for(const path of paths) for(const queryCase of cases(ctx))
  for(const scope of scopes) for(const device_id of [null,"synthetic-device"]) {
    scenario(dashboardReadPolicy,ctx,method,path,queryCase,{scopes:scope,device_id});
    checked++;
  }
}
const policyURL=new URL("../../services/dashboard/report-policy.mjs",import.meta.url);
const windowURL=new URL("./site/window.mjs",policyURL);
const windowSource=readFileSync(windowURL,"utf8");
const source=readFileSync(policyURL,"utf8").replaceAll('"./site/window.mjs"',JSON.stringify(windowURL.href));
const ctx=clocks[0], [valid]=cases(ctx), dashboard={scopes:["dashboard:read"],device_id:null};
for(const [old,bad,method,path,queryCase,key] of [
  ['key.scopes.length !== 1 || ', '',"GET","/v1/dashboard/usage",valid,{scopes:["dashboard:read","reports:read"],device_id:null}],
  ['method !== "GET" || ', '',"POST","/v1/dashboard/costs",valid,dashboard],
  ['key.device_id !== null ||','false ||',"GET","/v1/dashboard/usage",valid,{...dashboard,device_id:"device"}],
  ['params.get("timezone") !== DASHBOARD_TIMEZONE', 'false',"GET","/v1/dashboard/usage",{value:query(windowFor(ctx.locals[0]),"model","api_equivalent","UTC")},dashboard],
  ['w => params.get("from") === w.from && params.get("to") === w.to','() => true',"GET","/v1/dashboard/costs",{value:query(windowFor("2024-01"))},dashboard],
  ['if (value === null) return 1;', 'if (value === null || value === "0") return 1;',"GET","/v1/dashboard/usage",{value:query(windowFor(ctx.locals[0]))+"&page=0"},dashboard],
  ['return url.search ? null : {kind:"projects"}','return {kind:"projects"}',"GET","/v1/dashboard/projects",{value:"device_id=test"},dashboard],
  ['metric === "api_equivalent";\n  if (!allowedMetric)', 'metric === "api_equivalent" || metric === "api_estimate";\n  if (!allowedMetric)',
    "GET","/v1/dashboard/usage",{value:query(windowFor(ctx.locals[0]),"model","api_estimate"),group:"model",from:windowFor(ctx.locals[0])[0],to:windowFor(ctx.locals[0])[1],metric:"api_estimate"},dashboard],
]) {
  const dataURL = code => "data:text/javascript;base64,"+Buffer.from(code).toString("base64");
  const mutant = old.startsWith("if (value") ?
    source.replaceAll(JSON.stringify(windowURL.href),JSON.stringify(dataURL(windowSource.replace(old,bad)))) :
    source.replace(old,bad);
  if (old.startsWith("if (value")) assert.ok(windowSource.includes(old));
  assert.notEqual(mutant,source);
  const badPolicy=(await import("data:text/javascript;base64,"+Buffer.from(mutant).toString("base64"))).dashboardReadPolicy;
  assert.throws(()=>scenario(badPolicy,ctx,method,path,queryCase,key),assert.AssertionError);
}
console.log(`Dashboard API scope: ${checked} bounded states and eight rejected mutants; Vietnam calendar oracle passed.`);
