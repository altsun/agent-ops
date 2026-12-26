import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { assertNoPgStartupOptions, probeSnapshotReadOnly, productionReadPoolConfig, snapshotApi, verifyReadOnly } from "../../services/dashboard/local-snapshot/listen.ts";
import { tcpDatabase } from "../../services/api/src/database.ts";
import { createSnapshotSourceAdmission } from "../../services/dashboard/local-snapshot/source-policy.mjs";

const NOW=new Date("2026-12-31T17:00:00.000Z");
const edges={from:"2026-12-31T17:00:00.000Z",to:"2027-01-31T17:00:00.000Z"};
const prior={from:"2026-11-30T17:00:00.000Z",to:"2026-12-31T17:00:00.000Z"};
const authority="127.0.0.1:8789", addr="127.0.0.1";
const token="synthetic-source-bearer-fixture";
const hash=createHash("sha256").update(token).digest("hex");
const q = (overrides={})=>"?"+new URLSearchParams({...edges,metric:"api_equivalent",group_by:"model",
  timezone:"Asia/Ho_Chi_Minh",page:"1",...overrides});
const paths=[["/v1/dashboard/usage",true],["/v1/dashboard/costs",true],["/v1/dashboard/projects",false],
  ["/healthz",false],["/v1/events/batch",false],["/v1/admin/config",false],["/v1/fake/../dashboard/usage",false],
  ["http://127.0.0.1:8789/v1/dashboard/usage",false]];
const query=[ [q(),true], [q({metric:"api_estimate"}),true], [q(prior),false], [q({group_by:"day"}),false], [q({group_by:"project"}),false],
  [q({metric:"actual"}),false],[q({timezone:"UTC"}),false],[q({page:"2"}),false],[q({page:"01"}),false],
  [q().replace("&page=1",""),false],[q()+"&page=1",false],[q()+"&device_id=anything",false],
  [q({from:"2026-12-31T17:00:01.000Z"}),false] ];
const authorities=[[authority,addr,true],["127.0.0.1:8787",addr,false],["elsewhere.example",addr,false],
  [authority,"::1",false]];
const tokens=[[token,true],["wrong-synthetic-source",false],[undefined,false]];
function readHandler() {
  const calls=[];
  const handle=snapshotApi({
    query:()=>assert.fail("legacy adapter reached"),
    dashboardQuery:async(sql,params)=>{
      calls.push({sql,params});
      const usage=sql.includes("count(*) AS usage_events");
      const totals=usage?{usage_events:"0",input_tokens:null,output_tokens:null}:{unpriced_events:"0"};
      return [{totals,rows:[]}];
    },
  },hash,()=>NOW);
  return {handle,calls};
}
const counts={200:0,400:0,401:0,404:0,405:0};
const {handle,calls}=readHandler();
for(const method of ["GET","POST","HEAD"]) for(const [origin,address,correctAuthority] of authorities)
for(const [path,correctPath] of paths) for(const [search,correctQuery] of query) for(const [auth,known] of tokens) {
  const targetMetric=new URLSearchParams(search.slice(1)).get("metric");
  const expectedMetric=path.endsWith("/usage")?"api_equivalent":"api_estimate";
  const expected=!correctAuthority?404:method!=="GET"?405:!correctPath?404:!correctQuery||targetMetric!==expectedMetric?400:!known?401:200;
  const before=calls.length;
  const response=await handle({method,target:path+search,address,headers:{
    host:origin,authorization:auth===undefined?undefined:"Bearer "+auth,
  }});
  assert.equal(response.status,expected);
  assert.equal(response.headers.get("cache-control"),"private, no-store");
  assert.equal(calls.length-before,expected===200?1:0);
  const body=await response.text();
  assert.ok(!body.includes(token) && !body.includes("wrong-synthetic-source"));
  if(expected===200) {
    const output=JSON.parse(body);
    assert.equal(output.metric,path.endsWith("/usage")?"usage":"api_estimate");
    assert.deepEqual([output.from,output.to,output.page,output.coverage],[edges.from,edges.to,1,"received_events_only"]);
    assert.deepEqual(calls.at(-1).params,[edges.from,edges.to,"Asia/Ho_Chi_Minh",101,0,false,
      ...(path.endsWith("/usage")?[]:["api_estimate"])]);
  }
  counts[expected]++;
}
for(const count of Object.values(counts)) assert.ok(count>0);
const good={method:"GET",target:paths[0][0]+q(),address:addr,headers:{host:authority,authorization:"Bearer "+token}};
for(const headers of [{origin:"https://foreign.example"},{"transfer-encoding":"chunked"},{"content-length":"1"}]) {
  const denied=await handle({...good,headers:{...good.headers,...headers}});
  assert.ok([400,404].includes(denied.status));
}

async function proveNoQueue(make) {
  let release, nativeCalls=0;
  const hold=new Promise(resolve=>{release=resolve;});
  const verify=make(async()=>{
    nativeCalls++;
    await hold;
    return new Response("{}");
  },()=>NOW);
  const first=verify(good);
  try {
    const competitor=verify(good);
    assert.equal(nativeCalls,1,"competing request must not enter DB handler");
    assert.equal((await competitor).status,503);
  } finally { release(); }
  assert.equal((await first).status,200);
  assert.equal((await verify(good)).status,200);
  assert.equal(nativeCalls,2);
}
await proveNoQueue(createSnapshotSourceAdmission);

const link=new URL("../../services/dashboard/local-snapshot/source-policy.mjs",import.meta.url);
const source=readFileSync(link,"utf8").replace("../report-policy.mjs",new URL("../report-policy.mjs",link).href);
async function mutate(before,after) {
  assert.ok(source.includes(before),before);
  const mutant=source.replace(before,after);
  return (await import("data:text/javascript;base64,"+Buffer.from(mutant).toString("base64"))).createSnapshotSourceAdmission;
}
for(const [before,after,req,denial] of [
  ['headers.host!==SOURCE_AUTHORITY','false',{...good,headers:{host:"wrong.fixture.example"}},404],
  ['method!=="GET"','false',{...good,method:"POST"},405],
  ['permission.from!==current.from','false || permission.from!==current.from && permission.to===current.to',
     {...good,target:paths[0][0]+q(prior)},400],
  ['permission.page!==1 || permission.metric!==expectedMetric ||\n      url.searchParams.get("page")!=="1"','permission.metric!==expectedMetric',
    {...good,target:paths[0][0]+q({page:"2"})},400],
  ['permission.metric!==expectedMetric','false',
    {...good,target:"/v1/dashboard/costs"+q(),headers:{...good.headers}},400],
]) {
  // The prior-window mutation removes both versioned edges so the test proves
  // genuine reachability within the broader existing dashboard policy.
  const make=before==='permission.from!==current.from'?
    await mutate('permission.from!==current.from ||\n      permission.to!==current.to','false'):
    await mutate(before,after);
  await assert.rejects(async()=>assert.equal((await make(()=>new Response("{}"),()=>NOW)(req)).status,denial),
    assert.AssertionError);
}
await assert.rejects(proveNoQueue(await mutate("if (busy)","if (false)")),assert.AssertionError);

const config={ENVIRONMENT:"production",DATABASE_URL:"postgresql://fixture:fake-password@ep-fixture.neon.tech/fixture?sslmode=verify-full"};
const admitted=productionReadPoolConfig(config);
assert.equal(admitted.max,1);
assert.equal(admitted.options,undefined);
assert.deepEqual(admitted.ssl,{rejectUnauthorized:true,servername:"ep-fixture.neon.tech"});
const boundaryHost = n => [63,63,63,n].map(size=>"a".repeat(size)).join(".")+".neon.tech";
const boundedConfig = host => ({...config,DATABASE_URL:config.DATABASE_URL.replace("ep-fixture.neon.tech",host)});
assert.equal(boundaryHost(51).length,253);
assert.equal(boundaryHost(52).length,254);
assert.doesNotThrow(()=>productionReadPoolConfig(boundedConfig(boundaryHost(51))));
assert.throws(()=>productionReadPoolConfig(boundedConfig(boundaryHost(52))),/production_neon_verify_full_required/);

for(const bad of [
  {...config,ENVIRONMENT:"test"},
  {...config,DATABASE_URL:config.DATABASE_URL.replace("verify-full","require")},
  {...config,DATABASE_URL:config.DATABASE_URL.replace("ep-fixture.neon.tech","127.0.0.1")},
  {...config,DATABASE_URL:config.DATABASE_URL.replace("/fixture?","/fixture_test?")},
  {...config,DATABASE_URL:config.DATABASE_URL+"&options=unsafe"},
  {...config,DATABASE_URL:config.DATABASE_URL+"&channel_binding=require"},
  {...config,DATABASE_URL:config.DATABASE_URL+"&sslmode=disable"},
]) assert.throws(()=>productionReadPoolConfig(bad),/production_neon_verify_full_required/);
const fake=rows=>({query:async()=>({rows})});
await verifyReadOnly(fake([{readonly_actual:"on"}]));
for(const rows of [[],[{readonly_actual:"off"}],[{readonly_actual:"on"},{readonly_actual:"off"}]])
  await assert.rejects(verifyReadOnly(fake(rows)),/snapshot_source_not_read_only/);
console.log("Source listener:",counts,"; 6 rejected route/admission mutants, TLS/read-only controls, no queue.");

// Independent trace oracle: one leased client, explicit server mode proof,
// local timeout, and cleanup. Failures cannot reach the report statement.
const setupTrace=["CONNECT","BEGIN READ ONLY","VERIFY","SET LOCAL"];
const guardTrace=[
  {kind:"probe",mode:"on",outcome:"pass",operations:[...setupTrace,"ROLLBACK","RELEASE:false"]},
  {kind:"probe",mode:"off",outcome:"reject",operations:["CONNECT","BEGIN READ ONLY","VERIFY","ROLLBACK","RELEASE:true"]},
  {kind:"probe",rollbackError:true,outcome:"reject",operations:[...setupTrace,"ROLLBACK","RELEASE:true"]},
  {kind:"report",mode:"on",outcome:"pass",operations:[...setupTrace,"REPORT","COMMIT","RELEASE:false"]},
  {kind:"report",mode:"off",outcome:"reject",operations:["CONNECT","BEGIN READ ONLY","VERIFY","ROLLBACK","RELEASE:false"]},
  {kind:"report",timeoutError:true,outcome:"reject",operations:[...setupTrace,"ROLLBACK","RELEASE:false"]},
  {kind:"report",mode:"off",rollbackError:true,outcome:"reject",operations:["CONNECT","BEGIN READ ONLY","VERIFY","ROLLBACK","RELEASE:true"]},
];
for(const scenario of guardTrace) {
  const actual=[];
  let pinned=false;
  const client={
    async query(sql){
      assert.ok(pinned,"query must use the leased client");
      if(sql.startsWith("SELECT current_setting(")) {
        assert.equal(sql,"SELECT current_setting('transaction_read_only') AS readonly_actual");
        actual.push("VERIFY");
        return {rows:[{readonly_actual:scenario.mode??"on"}]};
      }
      if(sql.startsWith("SET LOCAL")) {
        assert.equal(sql,"SET LOCAL statement_timeout = '4000ms'");
        actual.push("SET LOCAL");
        if(scenario.timeoutError) throw Error("synthetic_timeout_error");
        return {};
      }
      if(sql.includes("independent_report_marker")) {
        actual.push("REPORT");
        return {rows:[{report_rows:[{verified:1}]}]};
      }
      actual.push(sql);
      if(sql==="ROLLBACK" && scenario.rollbackError) throw Error("synthetic_rollback_failure");
      return {};
    },
    release(broken){assert.ok(pinned);pinned=false;actual.push("RELEASE:"+broken);},
  };
  const pool={async connect(){assert.ok(!pinned);pinned=true;actual.push("CONNECT");return client;}};
  const action = scenario.kind==="probe"?probeSnapshotReadOnly(pool):
    tcpDatabase(pool,verifyReadOnly).dashboardQuery("SELECT 1 AS independent_report_marker",[]);
  if(scenario.outcome==="reject") await assert.rejects(action);
  else await action;
  assert.deepEqual(actual,scenario.operations);
  assert.equal(pinned,false);
}
assert.doesNotThrow(()=>assertNoPgStartupOptions({}));
assert.throws(()=>assertNoPgStartupOptions({PGOPTIONS:"-c statement_timeout=1"}),/snapshot_source_ambient_pgoptions/);
console.log("Pooler source: 7 independent pinned transaction traces, no startup options, reject on guard/timeout/rollback.");
