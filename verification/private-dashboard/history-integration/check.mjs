import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createArchiveStore } from "../../../services/dashboard/history/store.mjs";
import { createClosedSourceAdmission,createClosedArchiveCapture,buildArchive } from "../../../services/dashboard/history/source.mjs";
import { createHistoryReader } from "../../../services/dashboard/history/read.mjs";
import { serveHistoryPage } from "../../../services/dashboard/history/page.mjs";
import { admitArchive,hash } from "../../../services/dashboard/history/archive.mjs";
import { buildArchive as previewBuild,admitArchive as previewAdmit } from "../history-preview/history-preview.mjs";
import { NOW,MONTH,ROOT,STORE,LIVE,B,decode,tokens,dec,nov,clock,sequence,grant,reports,archive,valid,empty,invalid,live,stale,response,request,storeFixture,pageFixture } from "./fixtures.mjs";
const ambient=globalThis.fetch;globalThis.fetch=()=>{throw Error("ambient network forbidden");};
// Bind reused V2 formal model clauses exactly to the actual extracted wire
// core (only imports, fixture response constants and export declarations differ).
const proofCore=(await readFile(new URL("../history-preview/history-preview.mjs",import.meta.url),"utf8")).replaceAll("\r\n","\n");
const actualCore=(await readFile(new URL("../../../services/dashboard/history/archive.mjs",import.meta.url),"utf8")).replaceAll("\r\n","\n");
const normalize=s=>s.slice(s.indexOf("const MAX_PUBLISH_MS")).split("\n").filter(x=>!x.startsWith("const H = ")&&!x.startsWith("const response = ")).join("\n").replaceAll("export const ","const ").replaceAll("export function closedWindow(","function closedWindow(").trim();
assert.equal(normalize(actualCore),normalize(proofCore.slice(0,proofCore.indexOf("function sourceReport("))),"actual archive wire core diverges from exact V2 clauses");

const url=STORE+"/v1/history/"+MONTH,key="history-v1:"+MONTH;
const yes=new Set([200,204]);let pageWorlds=0,pageFP=0,pageFN=0,storeWorlds=0,storeFP=0,storeFN=0,sourceWorlds=0,sourceFP=0,sourceFN=0,controls=0,witnesses=0;
const queries=[["","2027-01"],["?month=2027-01","2027-01"],["?month=2026-12",MONTH],["?month=2026-11","2026-11"],["?month=2026-10",null],["?month=2026-12&group=model",null],["?month=%32%30%32%36-12",null],["?month=2026-12&month=2026-12",null],["?",null]];
// Independently declared literal ICT months, exact routes and status table.
// No implementation window or branch logic serves as the oracle.
for(const [path,known] of [["/",true],["/api/dashboard",true],["/unknown",false]])for(const [q,month] of queries)
for(const method of ["GET","POST","HEAD"])for(const owner of [true,false])for(const config of [true,false])
for(const current of [live,stale])for(const [prior,archiveKind] of [[valid,"full"],[empty,"empty"],[null,"missing"],[invalid,"corrupt"]]){
  const f=pageFixture({owner,current,prior,archiveReader:config?undefined:{credential:tokens.liveRead}});
  const eligible=config&&owner&&method==="GET"&&known&&month!==null;
  const currentSelected=month==="2027-01",state=currentSelected?(current===live?"current_fresh":"current_unavailable"):
    month==="2026-11"||archiveKind==="missing"?"archive_missing":archiveKind==="corrupt"?"archive_unavailable":"archived_as_of";
  const expected=!config?503:!owner?403:method!=="GET"?405:!known?404:month===null?400:state.endsWith("unavailable")?503:200;
  const r=await f.handle(new Request(ROOT+path+q,{method,headers:{"X-Owner":"true","Authorization":"forged fixture assertion"}}));
  pageWorlds++;pageFP+=Number(r.status===200&&expected!==200);pageFN+=Number(r.status!==200&&expected===200);
  assert.equal(r.status,expected);assert.equal(f.calls.length,eligible?1:0);assert.equal(r.headers.get("Cache-Control"),"private, no-store");
  if(eligible){const endpoint=currentSelected?LIVE:STORE+"/v1/history/"+month;assert.deepEqual(f.calls,[[endpoint,"GET","Bearer "+tokens[currentSelected?"liveRead":"reader"]]]);}
  const html=await r.text();assert.doesNotMatch(html,/gpt-private-fixture-secret-label|forged fixture assertion|Bearer /);
  if(eligible){assert.match(html,new RegExp(`data-history-state="${state}"`));assert.equal((html.match(/<option/g)||[]).length,3);
    assert.match(html,/<select name="month">/);assert.doesNotMatch(html,/name="group"|name="usage_page"/);
    if(state==="archived_as_of"||state==="current_fresh"){
      assert.match(html,/class="cards"/);if(archiveKind!=="empty"||currentSelected)assert.match(html,/<h3>gpt-6\.2-astra<\/h3>/);witnesses++;
    }else assert.doesNotMatch(html,/class="cards"|<time>/);
    if(state==="archive_missing")assert.match(html,/Không thể kết luận số lượt là 0/);
  }else assert.doesNotMatch(html,/data-history-state|class="cards"/);
}
// Store exact read/write effect oracle with literal target and grant table.
for(const [endpoint,scope] of [[url,true],[url+"?x=1",false],[url.replace(MONTH,"2027-01"),false]])
for(const method of ["GET","PUT","POST"])for(const role of ["reader","writer","liveRead","liveWrite",null])
for(const enabled of [true,false])for(const [prior,kind] of [[null,"absent"],[valid,"same"],[empty,"other"]])for(const [body,bodyOk] of [[valid,true],[invalid,false]]){
  const f=storeFixture(prior,{writeEnabled:enabled});
  const permitted=scope&&(method==="GET"&&role==="reader"||method==="PUT"&&role==="writer");
  const write=permitted&&method==="PUT"&&enabled&&bodyOk&&kind==="absent";
  const expected=!scope?404:method==="POST"?405:!permitted?401:method==="GET"?(kind==="absent"?404:200):!enabled?503:!bodyOk?422:kind==="other"?409:204;
  const effects=permitted&&(method==="GET"||enabled&&bodyOk)?[["read",key],...(write?[["write",key]]:[])]:[];
  const r=await f.handle(request(endpoint,method,role,body));storeWorlds++;storeFP+=Number(yes.has(r.status)&&!yes.has(expected));storeFN+=Number(!yes.has(r.status)&&yes.has(expected));assert.equal(r.status,expected);
  assert.deepEqual(f.effects.map(x=>x.slice(0,2)),effects);if(write)assert.equal(f.effects[1][2].expiration,Date.parse("2027-02-28T17:00:00.000Z")/1000);
  if(!write)assert.deepEqual(f.values.get(key),prior??undefined);if(yes.has(r.status))witnesses++;
}
const usageTarget="/v1/dashboard/usage?from=2026-11-30T17%3A00%3A00.000Z&to=2026-12-31T17%3A00%3A00.000Z&metric=api_equivalent&group_by=model&timezone=Asia%2FHo_Chi_Minh&page=1";
const costTarget=usageTarget.replace("/usage?","/costs?").replace("api_equivalent","api_estimate");
function sourceFixture({g=grant,when=clock,responseKind="valid",make=createClosedSourceAdmission}={}){
 const calls=[],r=reports(),handle=make({grant:g,historyDigest:hash(tokens.source),currentDigest:hash(tokens.currentSource),clock:when,handler:async req=>{
  calls.push(req.url);const row=req.url.includes("/usage?")?r.usage:r.costs;
  return response(B(responseKind==="partial"?{...row,has_more:true}:row),200,req.url);
 }});return {calls,handle};
}
const srcReq=(target=usageTarget,role="source",method="GET",address="127.0.0.1",host="127.0.0.1:8789")=>({method,target,address,headers:{host,authorization:"Bearer "+tokens[role]}});
for(const [target,canonical] of [[usageTarget,true],[costTarget,false],[usageTarget.replace("group_by=model","group_by=project"),false],[usageTarget+"&page=1",false],[usageTarget.replace("2026-11-30","2026-12-31"),false]])
for(const role of ["source","currentSource","other"])for(const method of ["GET","POST"])for(const address of ["127.0.0.1","::1"])for(const host of ["127.0.0.1:8789","127.0.0.1:8787"])for(const enabled of [true,false]){
  const f=sourceFixture({g:{...grant,enabled}}),expected=!enabled?503:address!=="127.0.0.1"||host!=="127.0.0.1:8789"?404:method!=="GET"?405:!canonical?400:role!=="source"?401:200;
  const r=await f.handle(srcReq(target,role,method,address,host));sourceWorlds++;sourceFP+=Number(r.status===200&&expected!==200);sourceFN+=Number(r.status!==200&&expected===200);assert.equal(r.status,expected);assert.equal(f.calls.length,expected===200?1:0);if(expected===200)witnesses++;
}
assert.equal(pageFP+pageFN+storeFP+storeFN+sourceFP+sourceFN,0);assert.ok(witnesses>0);
// Actual integrated chain, no real service: exact source pair -> archive ->
// distinct store -> bounded fixed GET -> existing renderer.
const sf=sourceFixture(),captureTransport=async(url,opts)=>{
 const u=new URL(url);assert.equal(u.origin,"http://127.0.0.1:8789");assert.equal(opts.redirect,"error");assert.equal(opts.credentials,"omit");
 const r=await sf.handle({method:opts.method,target:u.pathname+u.search,address:"127.0.0.1",headers:{host:u.host,authorization:opts.headers.Authorization}});
 Object.defineProperties(r,{url:{value:url},redirected:{value:false}});return r;
};
const capture=createClosedArchiveCapture({grant,credential:tokens.source,currentCredential:tokens.currentSource,transport:captureTransport,clock});
const bytes=await capture();assert.deepEqual(sf.calls,["http://127.0.0.1:8789"+usageTarget,"http://127.0.0.1:8789"+costTarget]);assert.ok(admitArchive(bytes,MONTH,NOW));assert.doesNotMatch(new TextDecoder().decode(bytes),/private-fixture-secret-label|project_label|group_key/);controls++;
await assert.rejects(capture);assert.equal(sf.calls.length,2);controls++;
assert.equal((await sf.handle(srcReq(costTarget))).status,400);assert.equal(sf.calls.length,2);controls++;
const chain=storeFixture(null,{writeEnabled:true,writeGrant:{month:MONTH,bytesSha256:hash(bytes),issuedAt:grant.issuedAt,expiresAt:grant.expiresAt}});
assert.equal((await chain.handle(request(url,"PUT","writer",bytes))).status,204);assert.equal((await chain.handle(request(url,"PUT","writer",bytes))).status,503);assert.equal(chain.effects.filter(x=>x[0]==="write").length,1);controls++;
const read=await chain.handle(request(url));assert.equal(read.status,200);assert.deepEqual(new Uint8Array(await read.arrayBuffer()),bytes);controls++;
const page=pageFixture({prior:bytes}),rendered=await page.handle(new Request(ROOT+"/?month="+MONTH));assert.equal(rendered.status,200);assert.match(await rendered.text(),/Bản lưu sau khi tháng đóng/);controls++;
for(const [month,edges] of [[MONTH,dec],["2026-11",nov]])for(const isEmpty of [true,false]){
 const r=reports(edges,isEmpty),args={month,capturedAt:"2027-01-01T00:30:00.000Z",publishedAt:"2027-01-01T00:31:00.000Z",...r};
 const a=buildArchive(args,NOW),b=previewBuild(args,NOW);assert.deepEqual(a,b);assert.deepEqual(admitArchive(a,month,NOW),previewAdmit(a,month,NOW));controls++;
}
for(const kind of ["redirect","oversize","false-missing","empty-stream"]){const f=pageFixture({kind}),r=await f.handle(new Request(ROOT+"/?month="+MONTH));assert.equal(r.status,kind==="empty-stream"?200:503);const h=await r.text();assert.match(h,kind==="empty-stream"?/archive_missing/:/archive_unavailable/);assert.doesNotMatch(h,/private response body|class="cards"/);controls++;}
const old=pageFixture({history:false}),oldResponse=await old.handle(new Request(ROOT));assert.equal(oldResponse.status,200);assert.doesNotMatch(await oldResponse.text(),/data-history-state|<select name="month">/);controls++;
assert.equal((await old.handle(new Request(ROOT+"/?month="+MONTH))).status,400);controls++;
for(const when of [sequence(NOW,new Date(NOW.getTime()-1)),sequence(new Date("2027-02-28T16:59:59.999Z"),new Date("2027-02-28T17:00:00.000Z"))]){const f=storeFixture();const r=await createArchiveStore(f.config,when)(request(url));assert.equal(r.status,503);assert.equal(f.effects.length,1);controls++;}
for(const when of [sequence(NOW,new Date(NOW.getTime()-1)),sequence(new Date("2027-02-28T16:59:59.999Z"),new Date("2027-02-28T17:00:00.000Z"))]){const f=pageFixture({prior:null,when});const r=await f.handle(new Request(ROOT+"/?month="+MONTH));assert.equal(r.status,503);assert.doesNotMatch(await r.text(),/archive_missing/);controls++;}
// A retained December request across February rollover must use the new
// selector, never retain January's previous-month options. Failed I/O obeys
// the same post-observation window and monotonic fence.
const rollover=pageFixture({prior:null,when:sequence(new Date("2027-01-31T16:59:59.999Z"),new Date("2027-01-31T17:00:00.000Z"))});
const rollResult=await rollover.handle(new Request(ROOT+"/?month="+MONTH));assert.equal(rollResult.status,200);const rollHtml=await rollResult.text();assert.match(rollHtml,/<option>2027-02<\/option>/);assert.doesNotMatch(rollHtml,/<option[^>]*>2026-11<\/option>/);controls++;
const failRollover=pageFixture({kind:"redirect",when:sequence(new Date("2027-02-28T16:59:59.999Z"),new Date("2027-02-28T17:00:00.000Z"))});
const failResult=await failRollover.handle(new Request(ROOT+"/?month="+MONTH));assert.equal(failResult.status,503);assert.doesNotMatch(await failResult.text(),/data-history-state/);controls++;
for(const edit of [r=>new TextEncoder().encode(new TextDecoder().decode(r).replace('"page":1','"page":2,"page":1')),r=>new TextEncoder().encode(new TextDecoder().decode(r)+"\n")]){
 let calls=0;const fn=createClosedArchiveCapture({grant,credential:tokens.source,currentCredential:tokens.currentSource,clock,transport:async url=>{calls++;return response(edit(B(reports().usage)),200,url);}});await assert.rejects(fn);assert.equal(calls,1);controls++;
}
// Representative actual handler/body deadlines. The independent watchdog is
// only a finite witness bound; it releases the inert hung operation afterward.
const yieldTurn=()=>new Promise(resolve=>setImmediate(resolve));
async function boundedWitness(pending,ms=3300){let timer;const marker=Symbol("watchdog");try{const result=await Promise.race([pending,new Promise(resolve=>{timer=setTimeout(()=>resolve(marker),ms);})]);return {timely:result!==marker,result};}finally{clearTimeout(timer);}}
async function hungHandler(make){
 let release,calls=0,observed,reads=0,cancels=0;
 const wait=new Promise(resolve=>{release=resolve;});
 const handle=make({grant,historyDigest:hash(tokens.source),currentDigest:hash(tokens.currentSource),clock,handler:req=>{calls++;observed=req.signal;return wait;}});
 const start=performance.now(),pending=handle(srcReq()),result=await boundedWitness(pending),elapsed=Math.round(performance.now()-start),aborted=observed?.aborted===true;
 release({status:200,headers:new Headers({"Content-Type":"application/json"}),body:{cancel:async()=>{cancels++;},getReader(){reads++;return new Response(B(reports().usage)).body.getReader();}}});
 const settled=await pending;await yieldTurn();const second=await handle(srcReq(costTarget));
 return {timely:result.timely,status:settled.status,aborted,reads,cancels,calls,second:second.status,elapsed};
}
const hung=await hungHandler(createClosedSourceAdmission);assert.equal(hung.timely,true);assert.equal(hung.status,503);assert.equal(hung.aborted,true);assert.equal(hung.reads,0);assert.equal(hung.cancels,1);assert.equal(hung.calls,1);assert.equal(hung.second,503);assert.ok(hung.elapsed>=2300&&hung.elapsed<3300);controls++;
async function hungBody(make){
 let calls=0,observed,cancels=0,streamController;
 const handle=make({grant,historyDigest:hash(tokens.source),currentDigest:hash(tokens.currentSource),clock,handler:async req=>{calls++;observed=req.signal;await new Promise(resolve=>setTimeout(resolve,1500));
  const body=new ReadableStream({start(c){streamController=c;},cancel(){cancels++;}});return new Response(body,{headers:{"Content-Type":"application/json"}});
 }});
 const start=performance.now(),pending=handle(srcReq()),result=await boundedWitness(pending),elapsed=Math.round(performance.now()-start);await yieldTurn();
 const observedCancel=cancels,aborted=observed?.aborted===true;
 // Release a mutant's uncooperative stream without affecting the oracle.
 try{streamController?.close();}catch{}const settled=await pending;const second=await handle(srcReq(costTarget));
 return {timely:result.timely,status:settled.status,aborted,cancels:observedCancel,calls,second:second.status,elapsed};
}
const bodyHung=await hungBody(createClosedSourceAdmission);assert.equal(bodyHung.timely,true);assert.equal(bodyHung.status,503);assert.equal(bodyHung.aborted,true);assert.equal(bodyHung.cancels,1);assert.equal(bodyHung.calls,1);assert.equal(bodyHung.second,503);assert.ok(bodyHung.elapsed>=2300&&bodyHung.elapsed<3300);controls++;
for(const after of [new Date(grant.expiresAt),new Date(NOW.getTime()-1)]){
 let reads=0,calls=0;const handle=createClosedSourceAdmission({grant,historyDigest:hash(tokens.source),currentDigest:hash(tokens.currentSource),clock:sequence(NOW,after),handler:()=>{calls++;return {status:200,headers:new Headers({"Content-Type":"application/json"}),body:{cancel:async()=>{},getReader(){reads++;return new Response(B(reports().usage)).body.getReader();}}};}});
 assert.equal((await handle(srcReq())).status,503);assert.equal(reads,0);assert.equal((await handle(srcReq(costTarget))).status,503);assert.equal(calls,1);controls++;
}
const partial=sourceFixture({responseKind:"partial"});assert.equal((await partial.handle(srcReq())).status,503);assert.equal((await partial.handle(srcReq(costTarget))).status,503);assert.equal(partial.calls.length,1);controls++;
for(const bad of [{...grant,expiresAt:NOW.getTime()},{...grant,month:"2027-01"},{...grant,month:"2026-10"},{...grant,enabled:false}]){let calls=0;const fn=createClosedArchiveCapture({grant:bad,credential:tokens.source,currentCredential:tokens.currentSource,transport:()=>{calls++;throw Error();},clock});await assert.rejects(fn);assert.equal(calls,0);controls++;}
const denied=storeFixture(null,{writeEnabled:true,writeGrant:{month:MONTH,bytesSha256:hash(valid),issuedAt:grant.issuedAt,expiresAt:NOW.getTime()}});assert.equal((await denied.handle(request(url,"PUT","writer"))).status,503);assert.equal(denied.effects.length,0);controls++;
const ambiguous=storeFixture(null,{writeEnabled:true});ambiguous.kv.put=async(key,raw,opts)=>{ambiguous.effects.push(["write",key,opts]);ambiguous.values.set(key,new Uint8Array(raw));throw Error("inert lost acknowledgement");};assert.equal((await ambiguous.handle(request(url,"PUT","writer"))).status,503);assert.equal((await ambiguous.handle(request(url,"PUT","writer"))).status,503);assert.equal(ambiguous.effects.filter(x=>x[0]==="write").length,1);controls++;
const cross=storeFixture(null,{readDigest:hash(tokens.liveRead)});assert.equal((await cross.handle(request(url))).status,503);assert.equal(cross.effects.length,0);controls++;
// Exact actual-module omission mutants. The detector must show its intended
// erroneous status/effect, not a crash or an unrelated rejection.
async function mutate(file,from,to){const u=new URL("../../../services/dashboard/history/"+file,import.meta.url);let src=await readFile(u,"utf8");assert.equal(src.split(from).length,2);src=src.replace(from,to).replaceAll(/from "(\.[^"]+)";/g,(_,rel)=>'from "'+new URL(rel,u).href+'";');return import("data:text/javascript;base64,"+Buffer.from(src).toString("base64"));}
const pageDetector=async fn=>{const f=pageFixture({owner:false});return (await fn(new Request(ROOT+"/?month="+MONTH),{enabled:true,hostname:"dashboard.fixture.example",authorizeOwner:()=>false,loadArchive:()=>({status:200,bytes:valid})},()=>live,loader=>loader({signal:new AbortController().signal}),clock)).status===200;};
const queryDetector=async fn=>(await fn(new Request(ROOT+"/?month="+MONTH+"&group=project"),{enabled:true,hostname:"dashboard.fixture.example",authorizeOwner:()=>true,loadArchive:()=>({status:200,bytes:valid})},()=>live,loader=>loader({signal:new AbortController().signal}),clock)).status===200;
const writeDetector=async fn=>{const f=storeFixture();const r=await fn(f.config,clock)(request(url,"PUT","writer"));return r.status===204&&f.effects.some(x=>x[0]==="write");};
const absentDetector=async fn=>{const f=storeFixture();const r=await fn(f.config,sequence(NOW,new Date(NOW.getTime()-1)))(request(url));return r.status===404&&f.effects.length===1;};
const windowDetector=async fn=>{const f=storeFixture();const r=await fn(f.config,sequence(new Date("2027-02-28T16:59:59.999Z"),new Date("2027-02-28T17:00:00.000Z")))(request(url));return r.status===404&&f.effects.length===1;};
const deadlineDetector=async fn=>{const r=await hungHandler(fn);return !r.timely;};
const signalDetector=async fn=>{const r=await hungHandler(fn);return r.timely&&!r.aborted;};
const bodyDeadlineDetector=async fn=>{const r=await hungBody(fn);return r.timely&&r.aborted&&r.cancels!==1;};
const prebodyDetector=async fn=>{let reads=0;const handle=fn({grant,historyDigest:hash(tokens.source),currentDigest:hash(tokens.currentSource),clock:sequence(NOW,new Date(grant.expiresAt)),handler:()=>({status:200,headers:new Headers({"Content-Type":"application/json"}),body:{cancel:async()=>{},getReader(){reads++;return new Response(B(reports().usage)).body.getReader();}}})});const r=await handle(srcReq());return r.status===503&&reads===1;};
const sourceRoleDetector=async fn=>{const f=sourceFixture({make:fn});const r=await f.handle(srcReq(usageTarget,"currentSource"));return r.status===200&&f.calls.length===1;};
const sourceCoverageDetector=async fn=>{const f=sourceFixture({make:fn,responseKind:"partial"});const r=await f.handle(srcReq());return r.status===200&&f.calls.length===1;};
const sourceOrderDetector=async fn=>{const f=sourceFixture({make:fn});const r=await f.handle(srcReq(costTarget));return r.status===200&&f.calls.length===1;};
const readerDetector=async fn=>{let admitted=false;try{const r=await fn({hostname:"history.fixture.example",prefix:STORE+"/v1/history/",credential:tokens.reader,liveCredential:tokens.liveRead,transport:()=>response(valid,200,url,{},true)})({month:MONTH,now:NOW,signal:new AbortController().signal});admitted=r.status===200;}catch{}return admitted;};
const selectorDetector=async fn=>{const r=await fn(new Request(ROOT+"/?month="+MONTH),{enabled:true,hostname:"dashboard.fixture.example",authorizeOwner:()=>true,loadArchive:()=>({status:404})},()=>live,loader=>loader({signal:new AbortController().signal}),sequence(new Date("2027-01-31T16:59:59.999Z"),new Date("2027-01-31T17:00:00.000Z")));return r.status===200&&(await r.text()).includes("<option>2026-11</option>");};
const canonicalDetector=async fn=>{let calls=0;const g={grant,credential:tokens.source,currentCredential:tokens.currentSource,clock,transport:async url=>{calls++;const kind=url.includes("/usage?")?"usage":"costs";const row=reports()[kind];let text=new TextDecoder().decode(B(row));if(kind==="usage")text=text.replace('"page":1','"page":2,"page":1');return response(new TextEncoder().encode(text),200,url);}};try{const bytes=await fn(g)();return calls===2&&!!admitArchive(bytes,MONTH,NOW);}catch{return false;}};
const mappingDetector=async fn=>{const r=await fn(new Request(ROOT+"/?month="+MONTH),{enabled:true,hostname:"dashboard.fixture.example",authorizeOwner:()=>true,loadArchive:()=>({status:200,bytes:valid})},()=>live,loader=>loader({signal:new AbortController().signal}),clock);return r.status===200&&!(await r.text()).includes("<h3>gpt-6.2-astra</h3>");};
const mutations=[
 ["page.mjs","serveHistoryPage",serveHistoryPage,'if(await history.authorizeOwner(request)!==true)return fail(403);','',pageDetector],
 ["page.mjs","serveHistoryPage",serveHistoryPage,'||request.url!==(url.search?base+"?month="+month:base)','',queryDetector],
 ["store.mjs","createArchiveStore",createArchiveStore,'writeEnabled!==true||','',writeDetector],
 ["store.mjs","createArchiveStore",createArchiveStore,'const raw=await read(),after=tick();','const raw=await read(),after=now;',absentDetector],
 ["store.mjs","createArchiveStore",createArchiveStore,'if(!closedWindow(month,after))return hidden(503);','',windowDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'return await Promise.race([new Promise((_,reject)=>{abort=()=>reject(signal.reason);signal.addEventListener("abort",abort,{once:true});}),operation()]);','return await operation();',deadlineDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'headers:{authorization:auth},signal','headers:{authorization:auth}',signalDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'boundedBytes(result.body,result.headers.get("content-length"),signal)','boundedBytes(result.body,result.headers.get("content-length"),new AbortController().signal)',bodyDeadlineDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'if(!grantValid(g,tick()))throw Error("history_source_hold");','',prebodyDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'||!sameDigest(hash(token),historyDigest)','',sourceRoleDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'||!sourceReport(report,w,permission.kind==="usage"?"usage":"api_estimate")','',sourceCoverageDetector],
 ["source.mjs","createClosedSourceAdmission",createClosedSourceAdmission,'if(next>=paths.length||target!==paths[next])return hidden(400);','',sourceOrderDetector],
 ["boundary.mjs","exactJsonResponse",null,'response?.redirected!==false||','',null],
 ["page.mjs","serveHistoryPage",serveHistoryPage,'const unavailable=(at,state,http=503)=>html(render(viewFor(at),','const unavailable=(at,state,http=503)=>html(render(viewFor(now),',selectorDetector],
 ["source.mjs","createClosedArchiveCapture",createClosedArchiveCapture,'if(JSON.stringify(row)!==text)throw Error("history_source_canonical_hold");','',canonicalDetector],
 ["page.mjs","serveHistoryPage",serveHistoryPage,'({group_key:model,...rest})','({model,...rest})',mappingDetector],
];
// Actual reader has redundant redirect checks at two layers: use explicit
// compound mutation and import the altered boundary from the altered reader.
for(const [file,name,original,from,to,detect] of mutations){
 if(!detect)continue;assert.equal(await detect(original),false,name+" original");const m=await mutate(file,from,to);assert.equal(await detect(m[name]),true,name+" mutant");}
assert.equal(await readerDetector(createHistoryReader),false);
const boundaryUrl=new URL("../../../services/dashboard/history/boundary.mjs",import.meta.url),readerUrl=new URL("../../../services/dashboard/history/read.mjs",import.meta.url);
let boundary=await readFile(boundaryUrl,"utf8");assert.ok(boundary.includes('response?.redirected!==false||'));boundary=boundary.replace('response?.redirected!==false||','').replaceAll(/from "(\.[^"]+)";/g,(_,rel)=>'from "'+new URL(rel,boundaryUrl).href+'";');
const alteredBoundary="data:text/javascript;base64,"+Buffer.from(boundary).toString("base64");let reader=await readFile(readerUrl,"utf8");assert.ok(reader.includes('response?.redirected!==false||'));reader=reader.replace('response?.redirected!==false||','').replaceAll(/from "(\.[^"]+)";/g,(_,rel)=>'from "'+(rel==="./boundary.mjs"?alteredBoundary:new URL(rel,readerUrl).href)+'";');
assert.equal(await readerDetector((await import("data:text/javascript;base64,"+Buffer.from(reader).toString("base64"))).createHistoryReader),true);
globalThis.fetch=ambient;
console.log(JSON.stringify({pageWorlds,pageFP,pageFN,storeWorlds,storeFP,storeFN,sourceWorlds,sourceFP,sourceFN,controls,witnesses,mutantsRejected:mutations.length,compoundMutants:1,deadlineWitness:{handlerMs:hung.elapsed,bodyMs:bodyHung.elapsed,lateBodyReads:hung.reads,handlerAbort:hung.aborted,bodyCancelled:bodyHung.cancels,terminalNoRetry:hung.second===503&&bodyHung.second===503},syntheticOnly:true,liveAuthority:false,provider:false}));
