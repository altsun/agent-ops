import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import { admitArchive, buildArchive, historyMonths, historyView, previewPageState, serveHistoryPreview } from "./history-preview.mjs";
import { admitSnapshot } from "../../../services/dashboard/snapshot-site/snapshot.mjs";
import { projectSnapshot } from "../../../services/dashboard/local-snapshot/project.mjs";

const ambient=globalThis.fetch;
globalThis.fetch=()=>{throw Error("ambient network forbidden");};
const B=x=>Buffer.from(JSON.stringify(x));
const hash=x=>createHash("sha256").update(x).digest("hex");
const decode=x=>JSON.parse(Buffer.from(x).toString("utf8"));
function rebind(row){const {receipt_sha256:_,...unsigned}=row;return B({...unsigned,receipt_sha256:hash(B(unsigned))});}
const now=new Date("2027-01-01T00:32:00.000Z");
const captured="2027-01-01T00:30:00.000Z",published="2027-01-01T00:31:00.000Z";
const dec=["2026-11-30T17:00:00.000Z","2026-12-31T17:00:00.000Z"];
const nov=["2026-10-31T17:00:00.000Z","2026-11-30T17:00:00.000Z"];
const host="history.fixture.example",endpoint="https://"+host+"/v1/history/2026-12";
const roles=Object.fromEntries([["reader",10],["writer",11],["other",12]].map(([k,n])=>[k,Buffer.alloc(32,n).toString("base64url")]));
const privateLabel="gpt-private-source-only-fixture";
const approved="gpt-6.2-astra";
function reports(edges=dec,empty=false){
  const common={schema_version:1,from:edges[0],to:edges[1],timezone:"Asia/Ho_Chi_Minh",coverage:"received_events_only",page:1,has_more:false};
  return {usage:{...common,metric:"usage",totals:{usage_events:empty?"0":"5",input_tokens:empty?null:"90071992547409931",output_tokens:null},rows:empty?[]:[
    {group_key:privateLabel,project_label:null,usage_events:"3",input_tokens:"90071992547409931",output_tokens:null},
    {group_key:approved,project_label:null,usage_events:"2",input_tokens:null,output_tokens:null}
  ]},costs:{...common,metric:"api_estimate",totals:{unpriced_events:empty?"0":"2"},rows:empty?[]:[
    {group_key:privateLabel,project_label:null,known_amount:"1.000000000000000000000001",currency:"USD",priced_events:"3",unpriced_events:"0"},
    {group_key:approved,project_label:null,known_amount:null,currency:null,priced_events:"0",unpriced_events:"2"}
  ]}};
}
const valid=buildArchive({month:"2026-12",capturedAt:captured,publishedAt:published,...reports()},now);
const empty=buildArchive({month:"2026-12",capturedAt:captured,publishedAt:published,...reports(dec,true)},now);
const validNov=buildArchive({month:"2026-11",capturedAt:captured,publishedAt:published,...reports(nov)},now);
const corrupt=B({...decode(valid),receipt_sha256:"0".repeat(64)});
const validRow=decode(valid);
assert.equal(validRow.usage.totals.input_tokens,"90071992547409931");
assert.equal(validRow.costs.rows.find(r=>r.model==="GPT").known_amount,"1.000000000000000000000001");
assert.doesNotMatch(Buffer.from(valid).toString("utf8"),/private-source-only|project_label|group_key/);
assert.ok(validRow.usage.rows.some(r=>r.model===approved));
assert.equal(decode(empty).usage.totals.usage_events,"0");
assert.equal(decode(empty).usage.totals.input_tokens,null);

function fixture(previous=null,mode="distinct",fail=false){
  const effects=[],values=new Map(previous===null?[]:[["history-v1:2026-12",previous]]);
  return {effects,values,kind:"inert-history-fixture",readDigest:hash(roles.reader),writeDigest:mode==="missing"?undefined:hash(mode==="same"?roles.reader:roles.writer),kv:{
    async get(key){effects.push(["read",key]);if(fail)throw Error("inert store");return values.get(key)??null;},
    async put(key,data,opts){effects.push(["write",key,opts.expiration]);if(fail)throw Error("inert store");values.set(key,Buffer.from(data));}
  }};
}
function request(url,method,role,raw=valid,extra={}){
  const headers=new Headers(extra);
  if(role)headers.set("Authorization","Bearer "+(roles[role]??role));
  if(method==="PUT"&&!headers.has("Content-Type"))headers.set("Content-Type","application/json");
  return new Request(url,{method,headers,...(method==="PUT"?{body:raw,duplex:"half"}:{})});
}
const clock=()=>now;
async function checkResponse(implementation,req,f,status,effects,when=clock){
  const r=await implementation(req,f,when);
  assert.equal(r.status,status);
  assert.match(r.headers.get("Cache-Control"),/no-store/);
  assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);
  assert.deepEqual(f.effects.map(x=>x.slice(0,2)),effects);
  const raw=Buffer.from(await r.arrayBuffer());
  if(status!==200)assert.equal(raw.length,0);
  return raw;
}

// Separate oracle: ICU civil month labels, independent linear month-index
// arithmetic for previous labels; boundary instants from literal +07 edges.
function oracleMonths(t){
  const parts=new Intl.DateTimeFormat("en-US",{timeZone:"Asia/Ho_Chi_Minh",year:"numeric",month:"2-digit"}).formatToParts(t);
  const y=Number(parts.find(x=>x.type==="year").value),m=Number(parts.find(x=>x.type==="month").value);
  const base=12*y+m-1;
  return [0,1,2].map(i=>{const n=base-i;return String(Math.floor(n/12)).padStart(4,"0")+"-"+String(n%12+1).padStart(2,"0");});
}
let calendarWorlds=0,calendarFP=0,calendarFN=0;
for(const year of [2024,2026,2027])for(let month=1;month<=12;month++){
  const edge=Date.parse(`${year}-${String(month).padStart(2,"0")}-01T00:00:00+07:00`);
  for(const delta of [-1,0,1]){
    const date=new Date(edge+delta),expected=oracleMonths(date),actual=historyMonths(date);
    assert.deepEqual(actual,expected);
    const y=year+(month===12?1:0),m=month===12?1:month+1;
    for(const value of [...expected,`${y}-${String(m).padStart(2,"0")}`,"2026-01-extra",null]){
      const wanted=expected.includes(value);
      const outcome=historyView({month:value,archiveStatus:404},date);
      const observed=outcome.status!=="invalid_month";
      calendarFP+=Number(observed&&!wanted);calendarFN+=Number(wanted&&!observed);calendarWorlds++;
    }
  }
}
assert.deepEqual(historyMonths(new Date("2026-12-31T16:59:59.999Z")),["2026-12","2026-11","2026-10"]);
assert.deepEqual(historyMonths(new Date("2026-12-31T17:00:00.000Z")),["2027-01","2026-12","2026-11"]);
assert.deepEqual(historyMonths(new Date("2024-02-29T17:00:00.000Z")),["2024-03","2024-02","2024-01"]);
assert.equal(calendarFP+calendarFN,0);

// Archive current+two closed cap and expiry at 2027-03-01 ICT.
assert.ok(admitArchive(valid,"2026-12",new Date("2027-02-28T16:59:59.999Z")));
assert.equal(admitArchive(valid,"2026-12",new Date("2027-02-28T17:00:00.000Z")),null);
assert.ok(admitArchive(validNov,"2026-11",new Date("2027-01-31T16:59:59.999Z")));
assert.equal(admitArchive(validNov,"2026-11",new Date("2027-01-31T17:00:00.000Z")),null);
assert.ok(admitArchive(valid,"2026-12",new Date("2027-01-02T00:00:00.000Z")));
assert.equal(admitArchive(valid,"2026-12",new Date("2027-01-02T00:00:00.000Z"),true),null);

const resources=[
  [endpoint,true],[endpoint+"?x=1",false],[endpoint+"?",false],[endpoint+"/",false],
  [endpoint.replace(host,"wrong.example.test"),false],[endpoint.replace("2026-12","2027-01"),false],
  [endpoint.replace("2026-12","2026-10"),false],[endpoint.replace("2026-12","2027-02"),false],
];
const operations={reader:new Set(["GET"]),writer:new Set(["PUT"]),other:new Set()};
const k="history-v1:2026-12";
let routeWorlds=0,routeFP=0,routeFN=0,witnesses=0;
for(const [url,belongs] of resources)for(const method of ["GET","PUT","HEAD","POST"])for(const role of [null,"reader","writer","other"])
for(const mode of ["distinct","same","missing"])for(const [previous,kind] of [[null,"absent"],[valid,"same"],[empty,"other"],[corrupt,"corrupt"]])
for(const [body,bodyOk] of [[valid,true],[corrupt,false]]){
  const f=fixture(previous,mode);
  const allowed=belongs&&mode==="distinct"&&operations[role]?.has(method);
  const read=allowed&&method==="GET",writeIntent=allowed&&method==="PUT"&&bodyOk;
  const write=writeIntent&&kind==="absent";
  const expected=!belongs?404:!(method==="GET"||method==="PUT")?405:mode!=="distinct"?503:!allowed?401:
    read?(kind==="absent"?404:kind==="corrupt"?503:200):!bodyOk?422:kind==="absent"||kind==="same"?204:409;
  const effects=read||writeIntent?[["read",k],...(write?[["write",k]]:[])]:[];
  const r=await serveHistoryPreview(request(url,method,role,body),f,clock);
  routeFP+=Number((r.status===200||r.status===204)&&!(expected===200||expected===204));
  routeFN+=Number((expected===200||expected===204)&&!(r.status===200||r.status===204));
  assert.equal(r.status,expected);
  assert.deepEqual(f.effects.map(x=>x.slice(0,2)),effects);
  if(write)assert.equal(f.effects[1][2],Date.parse("2027-02-28T17:00:00.000Z")/1000);
  if(!write)assert.equal(f.values.get(k),previous??undefined);
  assert.match(r.headers.get("Cache-Control"),/no-store/);
  assert.equal(r.headers.get("Access-Control-Allow-Origin"),null);
  const bytes=Buffer.from(await r.arrayBuffer());
  if(expected===200)assert.deepEqual(bytes,Buffer.from(previous));else assert.equal(bytes.length,0);
  if(expected===200||expected===204)witnesses++;
  routeWorlds++;
}
assert.equal(routeFP+routeFN,0);assert.ok(witnesses>0);

// Explicit source admission refusal, no false zero/finality, raw-label scrubbing.
let direct=0;
for(const [side,patch] of [["usage",{has_more:true}],["usage",{page:2}],["costs",{metric:"api_equivalent"}],["usage",{coverage:"all_events"}],
  ["costs",{from:nov[0]}],["costs",{timezone:"UTC"}],["usage",{totals:{usage_events:"4",input_tokens:"90071992547409931",output_tokens:null}}],
  ["usage",{rows:[{...reports().usage.rows[0],project_label:"fixture private project"},reports().usage.rows[1]]}]]){
  const r=reports();r[side]={...r[side],...patch};
  assert.throws(()=>buildArchive({month:"2026-12",capturedAt:captured,publishedAt:published,...r},now));direct++;
}
for(const [month,cap,pub] of [["2027-01",captured,published],["2026-10",captured,published],["2026-12","2026-12-31T16:59:59.999Z","2026-12-31T17:00:00.000Z"],
  ["2026-12",captured,"2027-01-01T00:29:59.999Z"],["2026-12",captured,"2027-01-01T00:40:00.001Z"]]){
  assert.throws(()=>buildArchive({month,capturedAt:cap,publishedAt:pub,...reports()},now));direct++;
}
for(const mutate of [
  x=>({...x,coverage:"all_events"}),x=>({...x,scope:"project"}),x=>({...x,month:"2026-11"}),
  x=>({...x,from:nov[0]}),x=>({...x,captured_at:"2026-12-31T16:59:59.999Z",published_at:"2026-12-31T17:00:00.000Z"}),
  x=>({...x,usage:{...x.usage,totals:{...x.usage.totals,usage_events:"4"}}}),
  x=>({...x,usage:{...x.usage,totals:{...x.usage.totals,output_tokens:"0"}}}),
  x=>({...x,costs:{...x.costs,rows:x.costs.rows.map((r,i)=>i===0?{...r,currency:"EUR",known_amount:null}:r)}}),
  x=>({...x,usage:{...x.usage,rows:x.usage.rows.map((r,i)=>i===0?{...r,model:"private-unknown"}:r)},costs:{...x.costs,rows:x.costs.rows.map((r,i)=>i===0?{...r,model:"private-unknown"}:r)}}),
  x=>({...x,usage:{...x.usage,rows:[...x.usage.rows,x.usage.rows[0]]}}),x=>({...x,extra:"private"})
]){
  assert.equal(admitArchive(rebind(mutate(decode(valid))),"2026-12",now),null);direct++;
}
assert.equal(admitArchive(corrupt,"2026-12",now),null);direct++;
assert.equal(admitArchive(Buffer.concat([valid,Buffer.from("\n")]),"2026-12",now),null);direct++;
assert.equal(admitArchive(Buffer.from(Buffer.from(valid).toString("utf8").replace('"month":"2026-12"','"month":"2026-12","month":"2026-12"')),"2026-12",now),null);direct++;
assert.equal(admitArchive(Buffer.alloc(65537),"2026-12",now),null);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",validNov),fixture(),422,[]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader",valid,{Origin:"https://decoy.example"}),fixture(valid),404,[]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",Buffer.alloc(65537)),fixture(),413,[]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid,{"Content-Type":"text/plain"}),fixture(),415,[]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid,{"Content-Length":"1"}),fixture(),400,[]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid),fixture(null,"distinct",true),503,[["read",k]]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader"),fixture(valid,"distinct",true),503,[["read",k]]);direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid),fixture(),422,[],()=>new Date("2027-01-02T00:00:00.000Z"));direct++;

// Actual handler clock and uncertain-write failure controls. No cross-call
// durable/CAS claim; one bounded injected write only, never retry on failure.
function clockSequence(...dates){let i=0;return ()=>dates[Math.min(i++,dates.length-1)];}
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid),fixture(),503,[],
  clockSequence(now,new Date(now.getTime()-1)));direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid),fixture(),422,[["read",k]],
  clockSequence(now,now,new Date("2027-02-28T17:00:00.000Z")));direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader"),fixture(valid),503,[["read",k]],
  clockSequence(now,new Date("2027-02-28T17:00:00.000Z")));direct++;
// Null is not exempt from freshness/monotonic observation. Literal UTC
// instants represent the ICT boundary independently of the handler arithmetic.
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader"),fixture(),503,[["read",k]],
  clockSequence(now,new Date(now.getTime()-1)));direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader"),fixture(),503,[["read",k]],
  clockSequence(new Date("2027-02-28T16:59:59.999Z"),new Date("2027-02-28T17:00:00.000Z")));direct++;
const novEndpoint=endpoint.replace("2026-12","2026-11"),novKey="history-v1:2026-11";
await checkResponse(serveHistoryPreview,request(novEndpoint,"GET","reader"),fixture(),503,[["read",novKey]],
  clockSequence(new Date("2027-01-31T16:59:59.999Z"),new Date("2027-01-31T17:00:00.000Z")));direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader"),fixture(),404,[["read",k]],
  clockSequence(new Date("2027-01-31T16:59:59.999Z"),new Date("2027-01-31T17:00:00.000Z")));direct++;
await checkResponse(serveHistoryPreview,request(endpoint,"GET","reader"),fixture(),404,[["read",k]],
  clockSequence(now,new Date("2027-02-28T16:59:59.999Z")));direct++;
const uncertain=fixture();
uncertain.kv.put=async (key,raw,opts)=>{uncertain.effects.push(["write",key,opts.expiration]);uncertain.values.set(key,Buffer.from(raw));throw Error("inert ambiguous ACK");};
await checkResponse(serveHistoryPreview,request(endpoint,"PUT","writer",valid),uncertain,503,[["read",k],["write",k]]);direct++;
assert.deepEqual(uncertain.values.get(k),Buffer.from(valid));

// Model independently checks stale current and historical availability, no
// fallback. A valid empty receipt is data, a missing snapshot has no report.
const live=(capture,pub)=>B({...projectSnapshot("2027-01",capture,reports().usage,reports().costs,true),published_at:pub});
const freshLive=live("2027-01-01T00:00:00.000Z","2027-01-01T00:01:00.000Z");
const staleLive=live("2027-01-01T00:00:00.000Z","2027-01-01T00:01:00.000Z");
assert.equal(historyView({month:"2027-01",currentBytes:freshLive,archiveStatus:200,archiveBytes:valid},now).status,"current_fresh");direct++;
const stale=historyView({month:"2027-01",currentBytes:staleLive,archiveStatus:200,archiveBytes:valid},new Date("2027-01-01T01:00:00.000Z"));
assert.equal(stale.status,"current_unavailable");assert.equal(stale.report,null);direct++;
const missing=historyView({month:"2026-12",archiveStatus:404,archiveBytes:valid},now);
assert.equal(missing.status,"archive_missing");assert.equal(missing.report,null);direct++;
const zero=historyView({month:"2026-12",archiveStatus:200,archiveBytes:empty},now);
assert.equal(zero.status,"archived_as_of");assert.equal(zero.report.usage.totals.usage_events,"0");assert.equal(zero.report.usage.totals.input_tokens,null);direct++;
const wrong=historyView({month:"2026-11",archiveStatus:200,archiveBytes:valid},now);
assert.equal(wrong.status,"archive_unavailable");assert.equal(wrong.report,null);direct++;
assert.equal(historyView({month:"2026-12",archiveStatus:503},now).status,"archive_unavailable");direct++;
assert.equal(historyView({month:"2026-10",archiveStatus:200,archiveBytes:valid},now).status,"invalid_month");direct++;

// Independent owner-only page-selector permission table. No authenticated
// owner read is inferred from a header/URL. These are actual Request objects.
let pageWorlds=0,pageFP=0,pageFN=0;
const pageBase="https://dashboard.fixture.example/";
const pageFixture=owner=>({kind:"inert-history-view-fixture",ownerAuthorized:owner,currentBytes:freshLive,archiveStatus:200,archiveBytes:valid});
for(const [url,allowed,selected] of [[pageBase,true,"2027-01"],[pageBase+"?month=2026-12",true,"2026-12"],
  [pageBase+"?month=2026-11",true,"2026-11"],[pageBase+"?month=2026-10",false,null],
  [pageBase+"?month=2026-12&month=2026-11",false,null],[pageBase+"?group=project",false,null],
  [pageBase+"?month=2026-12&usage_page=2",false,null],[pageBase+"?month=2026%2D12",false,null],
  [pageBase+"?",false,null],[pageBase+"?month=",false,null],[pageBase.replace("dashboard","decoy"),false,null]])
for(const method of ["GET","POST"])for(const owner of [true,false,undefined]){
  const wantPage=owner===true&&method==="GET"&&allowed;
  const r=previewPageState(new Request(url,{method,headers:{"X-Owner":"true"}}),pageFixture(owner),now);
  pageFP+=Number(r.httpStatus===200&&!wantPage);pageFN+=Number(wantPage&&r.httpStatus!==200);
  if(wantPage){
    assert.equal(r.httpStatus,200);assert.deepEqual(r.view.months,oracleMonths(now));
    assert.equal(r.view.status,selected==="2027-01"?"current_fresh":selected==="2026-12"?"archived_as_of":"archive_unavailable");
  }else assert.equal(r.view,null);
  pageWorlds++;
}
assert.equal(pageFP+pageFN,0);
// Compare duplicated prospective structural clauses against actual unchanged
// v2 live validator using wholly synthetic valid current-month timestamps.
// Independent controlled content mutations, not an archive timestamp bypass.
for(const candidate of [valid,empty,corrupt,...[
  x=>({...x,usage:{...x.usage,totals:{...x.usage.totals,usage_events:"4"}}}),
  x=>({...x,usage:{...x.usage,totals:{...x.usage.totals,output_tokens:"0"}}}),
  x=>({...x,costs:{...x.costs,rows:x.costs.rows.map((r,i)=>i===0?{...r,known_amount:null}:r)}}),
  x=>({...x,usage:{...x.usage,rows:[...x.usage.rows,x.usage.rows[0]]}}),
].map(m=>rebind(m(decode(valid))))]){
  const row=decode(candidate),current=B({schema_version:2,month:"2027-01",captured_at:captured,published_at:published,usage:row.usage,costs:row.costs});
  if(candidate===corrupt){assert.ok(admitSnapshot(current,now));assert.equal(admitArchive(candidate,"2026-12",now),null);}
  else assert.equal(!!admitArchive(candidate,"2026-12",now),!!admitSnapshot(current,now));
  direct++;
}

// Actual omission mutants via data URL; no writes outside the inert Map.
const sourceUrl=new URL("./history-preview.mjs",import.meta.url);
let src=await readFile(sourceUrl,"utf8");
src=src.replaceAll(/from "(\.\.\/[^"]+)";/g,(_,rel)=>'from "'+new URL(rel,sourceUrl).href+'";');
const preClose=rebind({...decode(valid),captured_at:"2026-12-31T16:59:59.999Z",published_at:"2026-12-31T17:00:00.000Z"});
const privateRows=rebind({...decode(valid),usage:{...validRow.usage,rows:validRow.usage.rows.map(r=>r.model==="GPT"?{...r,model:"private-unknown"}:r)},
  costs:{...validRow.costs,rows:validRow.costs.rows.map(r=>r.model==="GPT"?{...r,model:"private-unknown"}:r)}});
const mutants=[
  ["current-month-route",[['windows(now).slice(1).find','windows(now).find']],async m=>{const f=fixture();const r=await m.serveHistoryPreview(request(endpoint.replace("2026-12","2027-01"),"GET","reader"),f,clock);return r.status!==404||f.effects.length!==0;}],
  ["pre-close-compound",[['start>=Date.parse(w.to)','true'],['!!closedWindow(row.month,new Date(start))','true']],async m=>!!m.admitArchive(preClose,"2026-12",now)],
  ["receipt",[['receipt_sha256!==hash(encode(unsigned))','false']],async m=>!!m.admitArchive(corrupt,"2026-12",now)],
  ["coverage",[['row.coverage!=="received_events_only"','false']],async m=>!!m.admitArchive(rebind({...validRow,coverage:"all_events"}),"2026-12",now)],
  ["month-transplant",[['row.month!==month','false']],async m=>!!m.admitArchive(validNov,"2026-12",now)],
  ["private-model-compound",[['LABELS.has(r.model)','true','all']],async m=>!!m.admitArchive(privateRows,"2026-12",now)],
  ["query-alias",[['request.url!==`https://${HOST}${PATH}${month}`','false']],async m=>{const f=fixture(valid);const r=await m.serveHistoryPreview(request(endpoint+"?list=1","GET","reader"),f,clock);return r.status!==404||f.effects.length!==0;}],
  ["cross-role",[['request.method==="GET"?readDigest:writeDigest','readDigest']],async m=>{const f=fixture();const r=await m.serveHistoryPreview(request(endpoint,"PUT","reader"),f,clock);return r.status!==401||f.effects.length!==0;}],
  ["conflicting-existing",[['||!Buffer.from(prior).equals(Buffer.from(b.raw))','']],async m=>{const r=await m.serveHistoryPreview(request(endpoint,"PUT","writer"),fixture(empty),clock);return r.status!==409;}],
  ["missing-fabricated-zero",[['status:"archive_missing",months,report:null','status:"archive_missing",months,report:{usage:{totals:{usage_events:"0"}}}']],async m=>m.historyView({month:"2026-12",archiveStatus:404},now).report!==null],
  ["stale-write",[['t-start<FRESHNESS_MS&&','']],async m=>!!m.admitArchive(valid,"2026-12",new Date("2027-01-02T00:00:00.000Z"),true)],
  ["clock-rollback-omission",[['||current.getTime()<last','']],async m=>{const f=fixture();const r=await m.serveHistoryPreview(request(endpoint,"PUT","writer",valid),f,clockSequence(now,new Date(now.getTime()-1)));return r.status!==503||f.effects.length!==0;}],
  ["post-read-expiry-omission",[['if(!admitArchive(b.raw,month,observeNow(),true))return response(422);','']],async m=>{const f=fixture();const r=await m.serveHistoryPreview(request(endpoint,"PUT","writer",valid),f,clockSequence(now,now,new Date("2027-02-28T17:00:00.000Z")));return r.status!==422||f.effects.some(x=>x[0]==="write");}],
  ["missing-post-read-clock-omission",[['const afterRead=observeNow();','const afterRead=now;']],async m=>{const f=fixture();const r=await m.serveHistoryPreview(request(endpoint,"GET","reader"),f,clockSequence(now,new Date(now.getTime()-1)));return r.status!==503||JSON.stringify(f.effects)!==JSON.stringify([["read",k]]);}],
  ["missing-post-read-window-omission",[['if(!closedWindow(month,afterRead))return response(503);','']],async m=>{const f=fixture();const r=await m.serveHistoryPreview(request(endpoint,"GET","reader"),f,clockSequence(new Date("2027-02-28T16:59:59.999Z"),new Date("2027-02-28T17:00:00.000Z")));return r.status!==503||JSON.stringify(f.effects)!==JSON.stringify([["read",k]]);}],
  ["page-owner-omission",[['||fixture.ownerAuthorized!==true','']],async m=>m.previewPageState(new Request(pageBase),pageFixture(false),now).httpStatus===200],
  ["page-query-omission",[['||request.url!==(url.search?base+"?month="+month:base)','']],async m=>m.previewPageState(new Request(pageBase+"?month=2026-12&group=project"),pageFixture(true),now).httpStatus===200],
];
const original={admitArchive,serveHistoryPreview,historyView,previewPageState};
for(const [name,edits,detect] of mutants){
  assert.equal(await detect(original),false,`original negative ${name}`);
  let changed=src;
  for(const [old,replacement,all] of edits){
    assert.ok(changed.includes(old),`anchor ${name}`);
    changed=all?changed.replaceAll(old,replacement):changed.replace(old,replacement);
  }
  const m=await import("data:text/javascript;base64,"+Buffer.from(changed).toString("base64"));
  assert.equal(await detect(m),true,`mutant survives ${name}`);
}
globalThis.fetch=ambient;
console.log(JSON.stringify({calendarWorlds,calendarFP,calendarFN,routeWorlds,routeFP,routeFN,pageWorlds,pageFP,pageFN,witnesses,directControls:direct,mutantsRejected:mutants.length,syntheticOnly:true,liveAuthority:false,production:false}));
