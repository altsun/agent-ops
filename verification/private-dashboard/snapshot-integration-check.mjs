// Offline end-to-end seam test: synthetic loopback-shaped report pair →
// real source redaction → authorized Worker store → staged Vercel render.
import assert from "node:assert/strict";
import { createHash, timingSafeEqual } from "node:crypto";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { projectSnapshot } from "../../services/dashboard/local-snapshot/project.mjs";
import { serveSnapshot } from "../../services/dashboard/snapshot-store/worker.mjs";
import { stage } from "../../services/dashboard/snapshot-site/stage.mjs";

const path=join(mkdtempSync(join(tmpdir(),"snapshot-integrated-")),"app");
const parent=join(path,"..");
const host="snapshot.fixture.example";
const endpoint="https://"+host+"/v1/snapshot";
const digest=b=>createHash("sha256").update(b).digest();
const credentials=Object.fromEntries(["read","write"].map((k,i)=>[k,Buffer.alloc(32,i+7).toString("base64url")]));
const capture="2026-12-15T06:30:00.000Z";
let now=new Date("2026-12-15T06:31:00.000Z"), persisted=null, writes=0, reads=0;
const env={
  SNAPSHOT_HOST:host,
  SNAPSHOT_READ_TOKEN_SHA256:digest(credentials.read).toString("hex"),
  SNAPSHOT_WRITE_TOKEN_SHA256:digest(credentials.write).toString("hex"),
  SNAPSHOT:{
    async get(key,opts) {
      assert.equal(key,"snapshot-v1");
      assert.equal(opts.type,"stream");
      reads++;
      return persisted?new Response(persisted).body:null;
    },
    async put(key,payload,opts){
      assert.equal(key,"snapshot-v1");
      assert.deepEqual(opts,{expiration:Date.parse("2026-12-15T07:30:00.000Z")/1000});
      writes++;
      persisted=payload;
    },
  },
};
const context={now:()=>now,digest,sameBytes:timingSafeEqual};
const fetchStore=(method,role,body)=>serveSnapshot(new Request(endpoint,{method,body,headers:{
  authorization:"Bearer "+credentials[role],"content-type":"application/json",
}}),env,context);
const usage={page:1,has_more:false,totals:{usage_events:"13",input_tokens:"90071992547409931",output_tokens:null},
  rows:[{group_key:"gpt-sensitive-source-label",project_label:null,usage_events:"11",
    input_tokens:"90071992547409931",output_tokens:null},
  {group_key:"source-unknown-private",project_label:null,usage_events:"2",input_tokens:null,output_tokens:null}]};
const costs={page:1,has_more:false,totals:{unpriced_events:"3"},rows:[
  {group_key:"gpt-sensitive-source-label",project_label:null,known_amount:"1.000000000000000000000001",currency:"USD",
    priced_events:"10",unpriced_events:"0"},
  {group_key:"gpt-sensitive-source-label",project_label:null,known_amount:null,currency:null,priced_events:"0",unpriced_events:"1"},
  {group_key:"source-unknown-private",project_label:null,known_amount:null,currency:null,priced_events:"0",unpriced_events:"2"},
]};
const bodyFor=(u,c)=>new TextEncoder().encode(JSON.stringify({
  ...projectSnapshot("2026-12",capture,u,c),published_at:now.toISOString(),
}));
const ambient=globalThis.fetch;
globalThis.fetch=()=>{throw Error("ambient network forbidden");};
try {
  stage(path);
  const {createWebHandler}=await import(pathToFileURL(join(path,"snapshot-site/vercel.mjs")));
  const handler=createWebHandler({clock:()=>now,env:{
    AGENT_OPS_VERCEL_SNAPSHOT_MODE:"snapshot",AGENT_OPS_VERCEL_SNAPSHOT_HOST:host,
    AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint,AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN:credentials.read,
  },transport:async (target, options)=>{
    assert.equal(target,endpoint);
    assert.equal(options.method,"GET");
    assert.equal(options.redirect,"error");
    assert.equal(options.headers.Authorization,"Bearer "+credentials.read);
    assert.ok(options.signal instanceof AbortSignal && !options.signal.aborted);
    const response=await serveSnapshot(new Request(target,options),env,context);
    Object.defineProperty(response,"url",{value:target});
    return response;
  }});
  const request=route=>new Request("https://dashboard.fixture.example.test"+route);
  assert.equal((await handler(request("/"))).status,503);
  assert.throws(()=>bodyFor({...usage,has_more:true},costs),/snapshot_incomplete/);
  assert.equal(writes,0);
  const bytes=bodyFor(usage,costs);
  assert.doesNotMatch(new TextDecoder().decode(bytes),/sensitive-source|unknown-private|group_key|project_label/);
  assert.equal((await fetchStore("GET","write")).status,401);
  assert.equal((await fetchStore("PUT","read",bytes)).status,401);
  assert.equal(writes,0);
  assert.equal(reads,1,"wrong-role read touched KV");
  assert.equal((await fetchStore("PUT","write",bytes)).status,204);
  assert.equal(writes,1);
  const display=await handler(request("/api/dashboard"));
  assert.equal(display.status,200);
  assert.equal(display.headers.get("cache-control"),"private, no-store");
  const html=await display.text();
  assert.match(html,/90,071,992,547,409,931/);
  assert.match(html,/1\.000000000000000000000001 USD/);
  assert.match(html,/Bản tổng hợp gần nhất/);
  assert.match(html,/Chi phí API ước tính/);
  assert.doesNotMatch(html,/Chi phí API quy đổi/);
  assert.match(html,/Khác/);
  assert.doesNotMatch(html,/sensitive-source|unknown-private|Dữ liệu giả lập/);
  now=new Date("2026-12-15T07:30:00.000Z");
  assert.ok(persisted,"fixture emulates a stale KV edge retaining bytes after expiry");
  assert.equal((await fetchStore("GET","read")).status,404);
  const expired=await handler(request("/"));
  assert.equal(expired.status,503);
  assert.doesNotMatch(await expired.text(),/Dữ liệu giả lập|Bản tổng hợp gần nhất|storage failure/);
  console.log("Snapshot seam PASS: synthetic projection → role-gated KV → private rendering; missing/truncated/cross-role/expired guarded.");
} finally {
  globalThis.fetch=ambient;
  rmSync(parent,{recursive:true,force:true});
}
