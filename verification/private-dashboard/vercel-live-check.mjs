import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { stage } from "../../services/dashboard/live-site/stage.mjs";

const sandbox = mkdtempSync(join(tmpdir(),"dashboard-live-verification-"));
const bundle = join(sandbox,"deploy");
const HOST = "reports.fixture.example";
const ORIGIN = "https://"+HOST;
const TOKEN = "synthetic-test-key-no-real-credential";
const NOW = new Date("2026-12-31T17:01:00.000Z");
const FROM = "2026-12-31T17:00:00.000Z";
const TO = "2027-01-31T17:00:00.000Z";
const ZONE = "Asia/Ho_Chi_Minh";
const fixture = (isUsage, page) => ({
  schema_version:1,metric:isUsage?"usage":"api_equivalent",from:FROM,to:TO,timezone:ZONE,
  coverage:"received_events_only",page,has_more:false,
  totals:isUsage?{usage_events:"14",input_tokens:"23",output_tokens:null}:{unpriced_events:"4"},
  rows:isUsage?[{group_key:"fixture <unsafe>",project_label:"fixture <unsafe>",usage_events:"14",
    input_tokens:"23",output_tokens:null}]:[{group_key:"fixture <unsafe>",project_label:"fixture <unsafe>",
    known_amount:"0.005",currency:"USD",priced_events:"10",unpriced_events:"4"}],
});

const originCases = [
  [HOST,ORIGIN,true],[HOST,"https://elsewhere.fixture.example",false],[HOST,"http://"+HOST,false],
  [HOST,ORIGIN+":443",false],[HOST,ORIGIN+"/",false],[HOST,ORIGIN+"?x=1",false],
  [HOST,"https://fixture@"+HOST,false],["127.0.0.1","https://127.0.0.1",false],
  ["local.test","https://local.test",false],[undefined,ORIGIN,false],[HOST,undefined,false],
];
const tokens = [[TOKEN,true],[undefined,false],["short",false],["a".repeat(257),false]];
const modes = [[undefined,"sample"],["synthetic","sample"],["live","live"],["","invalid"],["LIVE","invalid"]];
const queryCases = [
  {query:"",group:"model",pages:[1,1],valid:true},
  {query:"?group=project&usage_page=2&cost_page=3&month=2027-01",group:"project",pages:[2,3],valid:true},
  {query:"?group=device",valid:false},{query:"?mode=live",valid:false},{query:"?usage_page=2&usage_page=3",valid:false},
];
const upstream = ["fixture","wrong-window","wrong-metric","wrong-page","extra-field","401","redirect","mime","size","has-more","stream-size","utf8","fail"];

function answer(kind,i,page) {
  const normal=fixture(i===0,page);
  if (i===1) return Response.json(normal);
  switch(kind) {
    case "fixture": return Response.json(normal);
    case "wrong-window": return Response.json({...normal,to:FROM});
    case "wrong-metric": return Response.json({...normal,metric:"api_equivalent"});
    case "wrong-page": return Response.json({...normal,page:page+1});
    case "extra-field": return Response.json({...normal,unexpected:"do-not-render"});
    case "401": return new Response("upstream-private-error",{status:401});
    case "redirect": return Response.redirect("https://redirect.fixture.example");
    case "mime": return new Response(JSON.stringify(normal),{headers:{"content-type":"text/plain"}});
    case "size": return new Response("{}",{headers:{"content-type":"application/json","content-length":"1048577"}});
    case "has-more": return Response.json({...normal,has_more:true});
    case "stream-size": return new Response(new Uint8Array(1048577),{headers:{"content-type":"application/json"}});
    case "utf8": return new Response(Uint8Array.from([255]),{headers:{"content-type":"application/json"}});
    case "fail": throw Error("upstream-private-error");
    default: throw Error("unknown fixture");
  }
}

const model = (scenario) => {
  const {method,allowed,query,mode,origin,token,result} = scenario;
  // Precedence from the deployment contract, with declarative fixture values.
  if (method!=="GET") return [405,0,"error"];
  if (!allowed) return [404,0,"error"];
  if (!query.valid) return [400,0,"error"];
  if (mode[1]==="sample") return [200,0,"sample"];
  if (mode[1]==="invalid" || !origin[2] || !token[1]) return [503,0,"error"];
  return result==="fixture" ? [200,2,"live"] : [503,2,"error"];
};

async function prove(createHandler, scenario) {
  const {method,path,query,mode,origin,token,result} = scenario;
  const [status,requests,phase] = model(scenario);
  const calls=[];
  deadlines.length=0;
  const env={
    AGENT_OPS_VERCEL_REPORT_MODE:mode[0],AGENT_OPS_VERCEL_REPORT_HOST:origin[0],
    AGENT_OPS_VERCEL_REPORT_ORIGIN:origin[1],AGENT_OPS_VERCEL_REPORT_TOKEN:token[0],
  };
  const transport=(target,options)=>{
    const i=calls.push({target,options})-1;
    if (!requests) throw Error("unexpected transport");
    return answer(result,i,query.pages[i]);
  };
  const request = new Request("https://dashboard.fixture.example"+path+query.query,{method,
    headers:{authorization:"Bearer untrusted-input", "x-forwarded-host":"wrong.fixture.example"}});
  const response=await createHandler({env,transport,clock:()=>NOW})(request);
  assert.equal(response.status,status);
  assert.equal(response.headers.get("cache-control"),"private, no-store");
  assert.equal(calls.length,requests,"read report capability only when explicitly admitted");
  assert.deepEqual(deadlines.map(item=>item.ms),requests===2?[7000]:[],"one shared seven-second deadline");
  calls.forEach(({target,options},i)=>{
    const url = new URL(target);
    assert.equal(url.origin,ORIGIN);
    assert.equal(url.pathname,i===0?"/v1/dashboard/usage":"/v1/dashboard/costs");
    assert.equal(url.hash,"");
    assert.deepEqual(Object.fromEntries(url.searchParams),{
      from:FROM,to:TO,metric:"api_equivalent",group_by:query.group,timezone:ZONE,page:String(query.pages[i]),
    });
    assert.equal(options.method,"GET");
    assert.equal(options.redirect,"error");
    assert.equal(options.body,undefined);
    assert.equal(options.signal,deadlines[0].signal);
    assert.deepEqual(options.headers,{Authorization:"Bearer "+TOKEN,Accept:"application/json","Cache-Control":"no-store"});
  });
  const body=await response.text();
  assert.doesNotMatch(body,/untrusted-input|upstream-private-error|do-not-render|synthetic-test-key|reports\.fixture\.example/);
  if (phase==="sample") assert.match(body,/Dữ liệu giả lập/);
  else if (phase==="live") {
    assert.match(body,/Báo cáo đã nhận/);
    if (query.group==="project") assert.match(body,/fixture &lt;unsafe&gt;/);
    assert.doesNotMatch(body,/Dữ liệu giả lập|<unsafe>/);
  } else assert.doesNotMatch(body,/Dữ liệu giả lập|Báo cáo đã nhận|fixture/);
}

const origFetch=globalThis.fetch;
const origTimeout=AbortSignal.timeout;
const deadlines=[];
AbortSignal.timeout = ms => {
  const signal=origTimeout(ms);
  deadlines.push({ms,signal});
  return signal;
};
let realCalls=0;
globalThis.fetch=()=>{realCalls++;throw Error("uncontrolled-network-use");};
try {
  stage(bundle);
  assert.deepEqual(readdirSync(bundle).sort(),["api","public","runtime","vercel.json"]);
  assert.deepEqual(readdirSync(join(bundle,"api")),["dashboard.mjs"]);
  assert.deepEqual(readdirSync(join(bundle,"public")),["robots.txt"]);
  assert.throws(()=>stage(bundle),/EEXIST/);
  const addr = join(bundle,"api/dashboard.mjs");
  const {createHandler}=await import(pathToFileURL(addr));
  const counts={200:0,400:0,404:0,405:0,503:0};
  for(const method of ["GET","POST","HEAD"])
  for(const [path,allowed] of [["/",true],["/api/dashboard",true],["/api/dashboard/",false]])
  for(const query of queryCases) for(const mode of modes) for(const origin of originCases)
  for(const token of tokens) for(const result of upstream) {
    const scenario={method,path,allowed,query,mode,origin,token,result};
    await prove(createHandler,scenario);
    counts[model(scenario)[0]]++;
  }
  const yes = {method:"GET",path:"/",allowed:true,query:queryCases[1],mode:modes[2],origin:originCases[0],token:tokens[0],result:"fixture"};
  const source=readFileSync(addr,"utf8");
  const reportAddr=join(bundle,"runtime/dashboard/report-client.mjs");
  const reportSource=readFileSync(reportAddr,"utf8");
  const variants=[
    [source, 'request.method !== "GET"', 'false', {...yes,method:"POST"}],
    [source, 'mode === undefined || mode === "synthetic"', 'false', {...yes,mode:modes[0]}],
    [source, 'origin !== ', 'false && origin !== ', {...yes,origin:originCases[1]}],
    [source, 'return fail(503);\n    }','return html("Dữ liệu giả lập");\n    }',{...yes,result:"401"}],
    [reportSource,'redirect:"error"','redirect:"follow"',yes],
    [reportSource,'result.page !== page','false',{...yes,result:"wrong-page"}],
    [reportSource,'timeout(7000)','timeout(9000)',yes],
  ];
  for (const [i,[original,before,after,bad]] of variants.entries()) {
    const mutant=original.replace(before,after);
    assert.notEqual(mutant,original);
    const name="case-"+i+".mjs";
    const altered=i<4?mutant:source.replace("report-client.mjs",name);
    if(i>=4) writeFileSync(join(bundle,"runtime/dashboard",name),mutant);
    const alteredAddr=join(bundle,"api",name);
    writeFileSync(alteredAddr,altered);
    const {createHandler:make}=await import(pathToFileURL(alteredAddr));
    await assert.rejects(prove(make,bad),assert.AssertionError);
  }
  assert.equal(realCalls,0);
  for(const count of Object.values(counts)) assert.ok(count>0);
  console.log("Vercel live fixture model:",counts,"; 7 rejected mutations; no ambient network; staged package imported.");
} finally {
  globalThis.fetch=origFetch;
  AbortSignal.timeout=origTimeout;
  rmSync(sandbox,{recursive:true,force:true});
}
