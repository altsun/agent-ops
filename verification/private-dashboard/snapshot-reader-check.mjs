import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { stage } from "../../services/dashboard/snapshot-site/stage.mjs";

const tmp=mkdtempSync(join(tmpdir(),"agentops-snapshot-reader-"));
const root=join(tmp,"deploy");
const host="store.fixture.example", endpoint="https://store.fixture.example/v1/snapshot";
const read=Buffer.alloc(32,3).toString("base64url"), source=Buffer.alloc(32,4).toString("base64url");
const now=new Date("2026-12-19T12:00:00.000Z");
const deploymentEnv=["AGENT_OPS_VERCEL_SNAPSHOT_MODE","AGENT_OPS_VERCEL_SNAPSHOT_HOST",
  "AGENT_OPS_VERCEL_SNAPSHOT_URL","AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN"];
const allowed={AGENT_OPS_VERCEL_SNAPSHOT_MODE:"snapshot",AGENT_OPS_VERCEL_SNAPSHOT_HOST:host,
  AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint,AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN:read,
  AGENT_OPS_VERCEL_REPORT_TOKEN:source};
const fixture={schema_version:1,month:"2026-12",captured_at:"2026-12-19T11:45:00.000Z",published_at:"2026-12-19T11:49:00.000Z",
  usage:{totals:{usage_events:"22",input_tokens:"1800",output_tokens:null},
    rows:[{model:"Claude",usage_events:"22",input_tokens:"1800",output_tokens:null}]},
  costs:{totals:{unpriced_events:"22"},rows:[{model:"Claude",known_amount:null,currency:null,priced_events:"0",unpriced_events:"22"}]}};
const body=JSON.stringify(fixture);
const reply=(payload,options={},where=endpoint,redirected=false)=>{
  const response=new Response(payload,options);
  Object.defineProperties(response,{url:{value:where},redirected:{value:redirected}});
  return response;
};
const json=(payload=body,config={})=>reply(payload,{headers:{"content-type":"application/json",...config}});
const conditions=[
  ["good",()=>json(),true],
  ["canonical length",()=>json(body,{"content-length":String(new TextEncoder().encode(body).length)}),true],
  ["redirect status",()=>reply(null,{status:302,headers:{location:"https://other.fixture.example/v1/snapshot"}}),false],
  ["followed redirect",()=>reply(body,{headers:{"content-type":"application/json"}},endpoint,true),false],
  ["response wrong host",()=>reply(body,{headers:{"content-type":"application/json"}},"https://other.fixture.example/v1/snapshot"),false],
  ["response wrong path",()=>reply(body,{headers:{"content-type":"application/json"}},endpoint+"/"),false],
  ["missing",()=>reply(null,{status:404}),false],
  ["auth denied",()=>reply("private-upstream-output",{status:401}),false],
  ["bad envelope",()=>json(JSON.stringify({...fixture, private:"private-upstream-output"})),false],
  ["stale envelope",()=>json(JSON.stringify({...fixture,captured_at:"2026-12-19T10:45:00.000Z",published_at:"2026-12-19T10:49:00.000Z"})),false],
  ["oversize declared",()=>json(body,{"content-length":"65537"}),false],
  ["size mismatch",()=>json(body,{"content-length":"1"}),false],
  ["oversize actual",()=>json(new Uint8Array(65_537)),false],
  ["bad content type",()=>reply(body,{headers:{"content-type":"text/html"}}),false],
  ["unexpected encoding",()=>json(body,{"content-encoding":"gzip"}),false],
  ["transport failure",()=>{throw Error("private-upstream-output");},false],
];
const modes=[
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_MODE:undefined},"synthetic"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_MODE:"synthetic"},"synthetic"],
  [allowed,"snapshot"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_MODE:"live"},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_HOST:undefined},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_URL:"https://other.fixture.example/v1/snapshot"},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint+"/"},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint+"?select=anything"},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint.replace("https:","http:")},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint.replace(host,host+":443")},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint.replace(host,"partial@"+host)},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN:"invalid"},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN:undefined},"invalid"],
  [{...allowed,AGENT_OPS_VERCEL_SNAPSHOT_HOST:"127.0.0.1",AGENT_OPS_VERCEL_SNAPSHOT_URL:"https://127.0.0.1/v1/snapshot"},"invalid"],
];
const paths=[["/",true],["/api/dashboard",true],["/v1/snapshot",false]];
const queries=[["",true],["?usage_page=2",false],["?origin=https://other.fixture.example",false]];
async function check(make,method,path,routeOkay,query,queryOkay,config,type,condition) {
  const authorized=method==="GET"&&routeOkay&&queryOkay&&type==="snapshot";
  const expected=method!=="GET"?405:!routeOkay?404:!queryOkay?400:type==="synthetic"||authorized&&condition[2]?200:503;
  const calls=[];
  const transport=(...input)=>{calls.push(input);return condition[1]();};
  const handler=make({env:config,clock:()=>now,transport});
  const response=await handler({method,url:"https://dashboard.fixture.example"+path+query,
    get headers(){throw Error("untrusted headers accessed");},
    get body(){throw Error("untrusted body accessed");}});
  assert.equal(response.status,expected,condition[0]);
  assert.equal(response.headers.get("cache-control"),"private, no-store");
  assert.equal(calls.length,authorized?1:0,"fixture/invalid request made an upstream call");
  for(const [url,options] of calls) {
    assert.equal(url,endpoint);
    assert.equal(options.method,"GET");
    assert.equal(options.redirect,"error");
    assert.equal(options.cache,"no-store");
    assert.equal(options.credentials,"omit");
    assert.ok(options.signal instanceof AbortSignal);
    assert.equal(options.headers.Authorization,"Bearer "+read);
    assert.equal(options.headers["Accept-Encoding"],"identity");
    assert.equal(options.body,undefined);
  }
  const rendered=await response.text();
  assert.ok(!rendered.includes(read) && !rendered.includes(source) && !rendered.includes("private-upstream-output"));
  if(expected===200) assert.match(rendered,type==="synthetic"?/Dữ liệu giả lập/:/Bản tổng hợp gần nhất/);
  else assert.doesNotMatch(rendered,/Dữ liệu giả lập|Bản tổng hợp gần nhất/);
}

const ambient=globalThis.fetch;
let ambientCalls=0;
globalThis.fetch=()=>{ambientCalls++;throw Error("ambient network forbidden");};
try {
  stage(root);
  const folder=join(root,"snapshot-site"), webFile=join(folder,"vercel.mjs"), readFile=join(folder,"read.mjs");
  const savedDeploymentEnv=deploymentEnv.map(name=>[name,process.env[name]]);
  for(const name of deploymentEnv) delete process.env[name];
  let createWebHandler, counts;
  try {
    ({createWebHandler}=await import(pathToFileURL(webFile)));
    counts={total:0};
    for(const method of ["GET","POST","HEAD"]) for(const [path,routeOkay] of paths)
    for(const [query,queryOkay] of queries) for(const [env,type] of modes) for(const condition of conditions) {
      await check(createWebHandler,method,path,routeOkay,query,queryOkay,env,type,condition);
      counts.total++;
    }
    const defaultWeb=(await import(pathToFileURL(join(root,"api/dashboard.mjs")))).default;
    const fallback=await defaultWeb.fetch(new Request("https://dashboard.fixture.example/"));
    assert.equal(fallback.status,200);
    assert.match(await fallback.text(), /Dữ liệu giả lập/);
  } finally {
    for(const [name,value] of savedDeploymentEnv) {
      if(value===undefined) delete process.env[name]; else process.env[name]=value;
    }
  }
  assert.equal(ambientCalls,0);
  const webCode=readFileSync(webFile,"utf8"), readerCode=readFileSync(readFile,"utf8");
  for(const [i,[target,old,changed,config,type,condition]] of [
    ["read",'endpoint!==','false && endpoint!==',modes[5][0],"invalid",conditions[0]],
    ["read",'redirect:"error"','redirect:"follow"',allowed,"snapshot",conditions[0]],
    ["read",'response.redirected || ','',allowed,"snapshot",conditions[3]],
    ["read",'response.url!==endpoint || ','',allowed,"snapshot",conditions[4]],
    ["web",'credential:env.AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN','credential:env.AGENT_OPS_VERCEL_REPORT_TOKEN',allowed,"snapshot",conditions[0]],
  ].entries()) {
    let altered;
    if(target==="read") {
      altered=webCode.replace("./read.mjs","./reader-mutant-"+i+".mjs");
      const mutant=readerCode.replace(old,changed);
      assert.notEqual(mutant,readerCode);
      writeFileSync(join(folder,"reader-mutant-"+i+".mjs"),mutant);
    } else {
      altered=webCode.replace(old,changed);
      assert.notEqual(altered,webCode);
    }
    const out=join(folder,"web-mutant-"+i+".mjs");
    writeFileSync(out,altered);
    const {createWebHandler:mutated}=await import(pathToFileURL(out));
    await assert.rejects(check(mutated,"GET","/",true,"",true,config,type,condition),assert.AssertionError);
  }
  // Independent wire/stream cap: the shared envelope validator would otherwise
  // mask a widened transport limit by rejecting oversized bytes later.
  const {createStoreReader}=await import(pathToFileURL(readFile));
  const opts={hostname:host,endpoint,credential:read,transport:()=>json(new Uint8Array(65_537))};
  await assert.rejects(createStoreReader(opts)({signal:new AbortController().signal}),/snapshot size/);
  const readMutant=join(folder,"reader-mutant-cap.mjs");
  assert.ok(readerCode.includes("new Uint8Array(MAX_SNAPSHOT_BYTES)"));
  writeFileSync(readMutant,readerCode.replace("new Uint8Array(MAX_SNAPSHOT_BYTES)","new Uint8Array(MAX_SNAPSHOT_BYTES+1)"));
  const {createStoreReader:widened}=await import(pathToFileURL(readMutant));
  assert.equal((await widened(opts)({signal:new AbortController().signal})).byteLength,65_537);
  assert.equal(ambientCalls,0);
  console.log("Vercel private snapshot loader:",counts.total,"states, 6 rejected mutants, exact source/credential, staged fixture unaffected.");
} finally {
  globalThis.fetch=ambient;
  rmSync(tmp,{recursive:true,force:true});
}
