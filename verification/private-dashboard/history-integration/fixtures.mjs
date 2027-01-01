import { buildArchive } from "../../../services/dashboard/history/source.mjs";
import { createArchiveStore } from "../../../services/dashboard/history/store.mjs";
import { createWebHandler } from "../../../services/dashboard/snapshot-site/vercel.mjs";
import { hash } from "../../../services/dashboard/history/archive.mjs";
export const NOW=new Date("2027-01-01T00:32:00.000Z"),MONTH="2026-12",ROOT="https://dashboard.fixture.example",STORE="https://history.fixture.example",LIVE="https://live.fixture.example/v1/snapshot";
export const B=x=>new TextEncoder().encode(JSON.stringify(x)),decode=x=>JSON.parse(new TextDecoder().decode(x));
export const tokens=Object.fromEntries(["reader","writer","liveRead","liveWrite","source","currentSource","other"].map((k,i)=>[k,Buffer.alloc(32,i+1).toString("base64url")]));
export const dec=["2026-11-30T17:00:00.000Z","2026-12-31T17:00:00.000Z"],nov=["2026-10-31T17:00:00.000Z","2026-11-30T17:00:00.000Z"];
export const clock=()=>NOW,sequence=(...times)=>{let i=0;return ()=>times[Math.min(i++,times.length-1)];};
export const grant={enabled:true,month:MONTH,issuedAt:NOW.getTime()-1_000,expiresAt:NOW.getTime()+120_000};
export function reports(edges=dec,empty=false){
 const common={schema_version:1,from:edges[0],to:edges[1],timezone:"Asia/Ho_Chi_Minh",coverage:"received_events_only",page:1,has_more:false};
 return {usage:{...common,metric:"usage",totals:{usage_events:empty?"0":"5",input_tokens:empty?null:"1200",output_tokens:null},rows:empty?[]:[{group_key:"gpt-6.2-astra",project_label:null,usage_events:"3",input_tokens:"1200",output_tokens:null},{group_key:"gpt-private-fixture-secret-label",project_label:null,usage_events:"2",input_tokens:null,output_tokens:null}]},costs:{...common,metric:"api_estimate",totals:{unpriced_events:empty?"0":"2"},rows:empty?[]:[{group_key:"gpt-6.2-astra",project_label:null,known_amount:"0.005",currency:"USD",priced_events:"3",unpriced_events:"0"},{group_key:"gpt-private-fixture-secret-label",project_label:null,known_amount:null,currency:null,priced_events:"0",unpriced_events:"2"}]}};
}
export const archive=(month=MONTH,empty=false)=>buildArchive({month,capturedAt:"2027-01-01T00:30:00.000Z",publishedAt:"2027-01-01T00:31:00.000Z",...reports(month===MONTH?dec:nov,empty)},NOW);
export const valid=archive(),empty=archive(MONTH,true),invalid=B({...decode(valid),receipt_sha256:"0".repeat(64)});
export const live=B({schema_version:2,month:"2027-01",captured_at:"2027-01-01T00:30:00.000Z",published_at:"2027-01-01T00:31:00.000Z",usage:{totals:{usage_events:"7",input_tokens:"1400",output_tokens:null},rows:[{model:"gpt-6.2-astra",usage_events:"7",input_tokens:"1400",output_tokens:null}]},costs:{totals:{unpriced_events:"7"},rows:[{model:"gpt-6.2-astra",known_amount:null,currency:null,priced_events:"0",unpriced_events:"7"}]}});
export const stale=B({...decode(live),captured_at:"2026-12-31T23:00:00.000Z",published_at:"2026-12-31T23:01:00.000Z"});
export function response(raw,status=200,url=STORE+"/v1/history/"+MONTH,headers={},redirected=false){const r=new Response(raw,{status,headers:{...(raw!==null?{"Content-Type":"application/json"}:{}),...headers}});Object.defineProperties(r,{url:{value:url},redirected:{value:redirected}});return r;}
export function request(url,method="GET",role="reader",body=valid){return new Request(url,{method,headers:{...(role?{Authorization:`Bearer ${tokens[role]}`} :{}),...(method==="PUT"?{"Content-Type":"application/json"}:{})},...(method==="PUT"?{body,duplex:"half"}:{})});}
export function storeFixture(prior=null,opts={}){
 const effects=[],values=new Map(prior===null?[]:[["history-v1:"+MONTH,prior]]),kv={async get(key,options){effects.push(["read",key,options]);const raw=values.get(key);return raw===undefined?null:new Response(raw).body;},async put(key,data,options){effects.push(["write",key,options]);values.set(key,new Uint8Array(data));}};
 const config={hostname:"history.fixture.example",namespace:"dashboard-history-v1",kv,liveKV:{},readDigest:hash(tokens.reader),writeDigest:hash(tokens.writer),liveReadDigest:hash(tokens.liveRead),liveWriteDigest:hash(tokens.liveWrite),writeEnabled:false,writeGrant:{month:MONTH,bytesSha256:hash(valid),issuedAt:grant.issuedAt,expiresAt:grant.expiresAt},...opts};
 return {effects,values,config,kv,handle:createArchiveStore(config,clock)};
}
export const env={AGENT_OPS_VERCEL_SNAPSHOT_MODE:"snapshot",AGENT_OPS_VERCEL_SNAPSHOT_HOST:"live.fixture.example",AGENT_OPS_VERCEL_SNAPSHOT_URL:LIVE,AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN:tokens.liveRead};
export function pageFixture({owner=true,history=true,prior=valid,current=live,kind="normal",when=clock,archiveReader}={}){
 const calls=[],store=storeFixture(prior),transport=async(url,options)=>{
  calls.push([url,options.method,options.headers.Authorization]);
  if(url===LIVE)return response(current,200,LIVE);
  if(kind==="redirect")return response(valid,200,url,{},true);
  if(kind==="oversize")return response(new Uint8Array(65537),200,url);
  if(kind==="false-missing")return response("private response body",404,url);
  if(kind==="empty-stream")return response(new Uint8Array(),404,url,{"Content-Length":"0"});
  const r=await store.handle(new Request(url,options));Object.defineProperties(r,{url:{value:url},redirected:{value:false}});return r;
 };
 const binding=history?{enabled:true,hostname:"dashboard.fixture.example",authorizeOwner:async()=>owner,reader:{hostname:"history.fixture.example",prefix:STORE+"/v1/history/",credential:tokens.reader,...archiveReader}}:undefined;
 return {calls,store,transport,binding,handle:createWebHandler({env,transport,clock:when,history:binding})};
}
