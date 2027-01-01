// Exhaustive finite admission × HTTP/gating model using independently tagged fixtures.
import assert from "node:assert/strict";
import { mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { stage } from "../../services/dashboard/snapshot-site/stage.mjs";

const scratch=mkdtempSync(join(tmpdir(),"agentops-snapshot-")), root=join(scratch,"package");
const NOW=new Date("2026-12-15T08:00:00.000Z");
const DEPLOYMENT_ENV=["AGENT_OPS_VERCEL_SNAPSHOT_MODE","AGENT_OPS_VERCEL_SNAPSHOT_HOST",
  "AGENT_OPS_VERCEL_SNAPSHOT_URL","AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN"];
const encode=x=>new TextEncoder().encode(x);
const bytes=x=>encode(JSON.stringify(x));
const baseline={
  schema_version:1,month:"2026-12",captured_at:"2026-12-15T07:45:00.000Z",published_at:"2026-12-15T07:49:00.000Z",
  usage:{totals:{usage_events:"90071992547409931",input_tokens:"0",output_tokens:null},
    rows:[{model:"Claude",usage_events:"90071992547409931",input_tokens:"0",output_tokens:null}]},
  costs:{totals:{unpriced_events:"10"},rows:[{model:"Claude",known_amount:"0.0005",currency:"USD",priced_events:"5",unpriced_events:"10"}]},
};
const change=(modify)=>{ const x=structuredClone(baseline); modify(x); return bytes(x); };
const cases=[
  ["complete",bytes(baseline),true],
  ["entirely empty",change(x=>{x.usage={totals:{usage_events:"0",input_tokens:null,output_tokens:null},rows:[]};x.costs={totals:{unpriced_events:"0"},rows:[]};}),true],
  ["before expiry",change(x=>{x.captured_at="2026-12-15T07:00:00.001Z";x.published_at="2026-12-15T07:10:00.001Z";}),true],
  ["at expiry",change(x=>{x.captured_at="2026-12-15T07:00:00.000Z";x.published_at="2026-12-15T07:10:00.000Z";}),false],
  ["publication too slow",change(x=>{x.published_at="2026-12-15T07:55:00.001Z";}),false],
  ["future",change(x=>{x.published_at="2026-12-15T08:00:00.001Z";}),false],
  ["reversed",change(x=>{x.published_at="2026-12-15T07:44:59.999Z";}),false],
  ["timestamp not canonical",change(x=>{x.captured_at="2026-12-15T07:45:00Z";}),false],
  ["false month",change(x=>{x.month="2026-11";}),false],
  ["partial",change(x=>{delete x.costs;}),false],
  ["private metadata",change(x=>{x.usage.rows[0].device_id="fixture-private";}),false],
  ["raw model",change(x=>{x.usage.rows[0].model="unreviewed-model-id";}),false],
  ["currency injection",change(x=>{x.costs.rows[0].currency="USD\n";}),false],
  ["currency without amount",change(x=>{x.costs.rows[0].known_amount=null;}),false],
  ["unpriced total mismatch",change(x=>{x.costs.totals.unpriced_events="11";}),false],
  ["unsafe precision numeric",change(x=>{x.usage.rows[0].usage_events=90071992547409931;}),false],
  ["noncanonical decimal",change(x=>{x.costs.rows[0].known_amount="01.25";}),false],
  ["unknown instead of zero",change(x=>{x.usage.totals.input_tokens=null;}),false],
  ["zero instead of unknown",change(x=>{x.usage.totals.output_tokens="0";}),false],
  ["duplicate models",change(x=>{x.usage.rows.push(x.usage.rows[0]);x.usage.totals.usage_events="180143985094819862";}),false],
  ["duplicate currencies",change(x=>{x.costs.rows.push(x.costs.rows[0]);x.costs.totals.unpriced_events="20";}),false],
  ["oversize",new Uint8Array(65_537).fill(32),false],
  ["duplicate wire keys",encode(JSON.stringify(baseline).replace('"schema_version":1','"schema_version":2,"schema_version":1')),false],
  ["malformed UTF-8",Uint8Array.from([0xff,0xfe]),false],
  ["empty bytes",new Uint8Array(),false],
  ["storage string instead of bytes",JSON.stringify(baseline),false],
];
const methods=["GET","POST","HEAD","OPTIONS"];
const paths=[["/",true],["/api/dashboard",true],["/api/dashboard/",false],["/v1/dashboard/snapshot",false]];
const query=[["",true],["?month=2026-12&group=model&usage_page=1&cost_page=1",true],
  ["?group=day",false],["?month=2026-11",false],["?usage_page=2",false],
  ["?state=live",false],["?group=model&group=model",false]];
async function request(make,method,path,q,mode,value,expected,{clock=()=>NOW}={}) {
  let calls=0;
  const params={clock};
  if(mode!=="fixture") params.loadSnapshot=arg=>{
    calls++;
    assert.deepEqual(Object.keys(arg),["signal"]);
    assert.ok(arg.signal instanceof AbortSignal);
    if(mode==="throw") throw Error("private storage details");
    return value;
  };
  const req={method,url:"https://app.fixture.example"+path+q,
    get headers() {throw Error("caller headers accessed");},
    get body() {throw Error("caller body accessed");}};
  const res=await make(params)(req);
  assert.equal(res.status,expected);
  assert.equal(res.headers.get("cache-control"),"private, no-store");
  assert.equal(calls,mode!=="fixture" && [200,503].includes(expected)?1:0);
  const body=await res.text();
  assert.doesNotMatch(body,/private storage details|unreviewed-model-id|fixture-private/);
  if (expected===200) {
    assert.match(body,mode==="fixture"?/Dữ liệu giả lập/:/Bản tổng hợp gần nhất/);
    assert.doesNotMatch(body,/aria-label="Phân nhóm"|Xem báo cáo|Trang sau/);
    assert.match(body,/Không phải dữ liệu trực tiếp/);
  } else assert.doesNotMatch(body,/Dữ liệu giả lập|Bản tổng hợp gần nhất/);
  return body;
}
const realFetch=globalThis.fetch;
let ambientFetches=0;
globalThis.fetch=()=>{ambientFetches++;throw Error("ambient network used");};
try {
  stage(root);
  assert.deepEqual(readdirSync(root).sort(),["api","history","public","site","snapshot-site","vercel.json"]);
  assert.deepEqual(readdirSync(join(root,"history")).sort(),["archive.mjs","boundary.mjs","page.mjs","read.mjs"]);
  assert.deepEqual(readdirSync(join(root,"site")).sort(),["view.mjs","window.mjs"]);
  assert.deepEqual(readdirSync(join(root,"api")),["dashboard.mjs"]);
  assert.deepEqual(readdirSync(join(root,"snapshot-site")).sort(),["entry.mjs","read.mjs","snapshot.mjs","vercel.mjs"]);
  assert.deepEqual(readdirSync(join(root,"public")),["robots.txt"]);
  assert.throws(()=>stage(root),/EEXIST/);
  const file=join(root,"snapshot-site/entry.mjs"), policyFile=join(root,"snapshot-site/snapshot.mjs");
  const {createHandler}=await import(pathToFileURL(file));
  const savedDeploymentEnv=DEPLOYMENT_ENV.map(name=>[name,process.env[name]]);
  for(const name of DEPLOYMENT_ENV) delete process.env[name];
  let actualDefault;
  try {
    const {default:web}=await import(pathToFileURL(join(root,"api/dashboard.mjs")));
    actualDefault=await web.fetch(new Request("https://app.fixture.example/"));
  } finally {
    for(const [name,value] of savedDeploymentEnv) {
      if(value===undefined) delete process.env[name]; else process.env[name]=value;
    }
  }
  assert.equal(actualDefault.status,200);
  assert.match(await actualDefault.text(),/Dữ liệu giả lập/);
  const {admitSnapshot}=await import(pathToFileURL(policyFile));
  for(const [name,raw,valid] of cases) assert.equal(admitSnapshot(raw,NOW)!==null,valid,name);
  const counts={200:0,400:0,404:0,405:0,503:0};
  for(const method of methods) for(const [path,routeOk] of paths) for(const [q,queryOk] of query)
  for(const mode of ["fixture","provider","throw"]) for(const [,raw,valid] of cases) {
    const expected=method!=="GET"?405:!routeOk?404:!queryOk?400:mode==="fixture"||mode==="provider"&&valid?200:503;
    await request(createHandler,method,path,q,mode,raw,expected);
    counts[expected]++;
  }
  for(const count of Object.values(counts)) assert.ok(count>0);
  const page=await request(createHandler,"GET","/","", "provider",bytes(baseline),200);
  assert.match(page,/90,071,992,547,409,931/);
  assert.match(page,/<time>2026-12-15T07:45:00.000Z<\/time>/);
  // Consumer was asked for December; storage may complete after ICT rollover.
  const before=new Date("2026-12-31T16:59:59.999Z"),after=new Date("2026-12-31T17:00:00.000Z");
  const rollover=change(x=>{x.month="2027-01";x.captured_at=after.toISOString();x.published_at=after.toISOString();});
  assert.ok(admitSnapshot(rollover,after),"new month valid after rollover");
  const across=make=>{let seen=0;return request(make,"GET","/","", "provider",rollover,503,{clock:()=>seen++?after:before});};
  await across(createHandler);
  // Deadline is independent of adapter cooperation. Shorten the timer in this
  // control but verify the production timeout value and observe the real signal.
  const deadline=AbortSignal.timeout;
  AbortSignal.timeout=ms=>{assert.equal(ms,2500);return deadline(1);};
  const keepNodeAlive=setTimeout(()=>{},100);
  try {
    const stalled=createHandler({clock:()=>NOW,loadSnapshot:()=>new Promise(()=>{})});
    const stopped=await stalled(new Request("https://app.fixture.example/"));
    assert.equal(stopped.status,503);
    assert.doesNotMatch(await stopped.text(),/Dữ liệu giả lập|Bản tổng hợp gần nhất/);
  } finally { clearTimeout(keepNodeAlive); AbortSignal.timeout=deadline; }

  const policy=readFileSync(policyFile,"utf8"), entry=readFileSync(file,"utf8");
  for(const [i,[from,to,label]] of [
    ["time-start>=FRESHNESS_MS","time-start>FRESHNESS_MS","at expiry"],
    ["Object.keys(x).length === expected.length && ","","private metadata"],
    ["families.has(r.model) && count(r.usage_events)","count(r.usage_events)","raw model"],
    ["if (JSON.stringify(x)!==serialized) return null;","","duplicate wire keys"],
    ['return known.length ? sum(known,key) : null;','return known.length ? sum(known,key) : "0";',"zero instead of unknown"],
  ].entries()) {
    const name=join(root,"snapshot-site","policy-"+i+".mjs");
    assert.notEqual(policy.replace(from,to),policy);
    writeFileSync(name,policy.replace(from,to));
    const {admitSnapshot:mutated}=await import(pathToFileURL(name));
    const [,raw,valid]=cases.find(c=>c[0]===label);
    assert.equal(valid,false);
    assert.ok(mutated(raw,NOW),"intended denial no longer holds: "+label);
  }
  for(const [i,[from,to,check]] of [
    ['snapshot.month!==view.key','false',across],
    ['if (!snapshot || snapshot.month!==view.key) return fail(503);',
      'if (!snapshot || snapshot.month!==view.key) return html("Dữ liệu giả lập");',
      make=>request(make,"GET","/","", "provider",new Uint8Array(),503)],
    ['view.group!=="model" || ','',
      make=>request(make,"GET","/","?group=day","fixture",undefined,400)],
  ].entries()) {
    const name=join(root,"snapshot-site","entry-"+i+".mjs");
    assert.notEqual(entry.replace(from,to),entry);
    writeFileSync(name,entry.replace(from,to));
    const {createHandler:mutated}=await import(pathToFileURL(name));
    await assert.rejects(check(mutated),assert.AssertionError);
  }
  assert.equal(ambientFetches,0);
  console.log("Dashboard snapshot:",counts,"; 26 wire/freshness classes, 8 rejected mutants; rollover/timeout and exact thirteen-file stage pass.");
} finally {
  globalThis.fetch=realFetch;
  rmSync(scratch,{recursive:true,force:true});
}
