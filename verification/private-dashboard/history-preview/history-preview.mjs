// Disconnected offline proposal only. No provider or production entrypoint.
import { createHash, timingSafeEqual } from "node:crypto";
import validateDashboard from "../../../services/api/src/validation/dashboard-response.cjs";
import { projectSnapshot } from "../../../services/dashboard/local-snapshot/project.mjs";
import { monthOptions } from "../../../services/dashboard/site/window.mjs";
import { admitSnapshot, APPROVED_MODEL_IDS, FRESHNESS_MS, MAX_SNAPSHOT_BYTES } from "../../../services/dashboard/snapshot-site/snapshot.mjs";

const HOST = "history.fixture.example";
const PATH = "/v1/history/";
const KEY_PREFIX = "history-v1:";
const MAX_PUBLISH_MS = 10 * 60_000;
const ZONE_MS = 7 * 3600_000;
const ZONE = "Asia/Ho_Chi_Minh";
const LABELS = new Set([...APPROVED_MODEL_IDS, "GPT", "Claude", "Gemini", "DeepSeek", "Khác"]);
const H = {"Cache-Control":"private, no-store, max-age=0","CDN-Cache-Control":"no-store","X-Content-Type-Options":"nosniff","X-Robots-Tag":"noindex, noarchive"};
const response = (status,body=null) => new Response(body,{status,headers:body===null?H:{...H,"Content-Type":"application/json; charset=utf-8"}});
const encode = x => new TextEncoder().encode(JSON.stringify(x));
const hash = x => createHash("sha256").update(x).digest("hex");
const keys = (x, fields) => !!x && typeof x==="object" && !Array.isArray(x) &&
  Object.keys(x).length===fields.length && fields.every(k=>Object.hasOwn(x,k));
const count = x => typeof x==="string" && /^(?:0|[1-9][0-9]{0,23})(?![\s\S])/.test(x);
const tokens=x=>x===null||count(x);
const money=x=>typeof x==="string"&&/^(?:0|[1-9][0-9]{0,29})(?:\.[0-9]{1,24})?(?![\s\S])/.test(x);
const currency=x=>typeof x==="string"&&/^[A-Z]{3}(?![\s\S])/.test(x);
const unique=(rows,key)=>new Set(rows.map(key)).size===rows.length;
const sum=(rows,key)=>rows.reduce((n,r)=>n+BigInt(r[key]),0n).toString();
const knownSum=(rows,key)=>{const known=rows.filter(r=>r[key]!==null);return known.length?sum(known,key):null;};
const time=x=>{
  if(typeof x!=="string"||!/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z(?![\s\S])/.test(x))return NaN;
  const t=Date.parse(x);return Number.isFinite(t)&&new Date(t).toISOString()===x?t:NaN;
};
function windows(now){
  if(!(now instanceof Date)||!Number.isFinite(now.getTime())||now.getUTCFullYear()<2000||now.getUTCFullYear()>9997)return [];
  return monthOptions(now);
}
export function historyMonths(now){return windows(now).map(x=>x.key);}
function closedWindow(month,now){
  return windows(now).slice(1).find(w=>w.key===month)??null;
}
function expiry(window){
  // Window.to is next civil month start; two additional months end retention.
  const next=new Date(Date.parse(window.to)+ZONE_MS);
  return Date.UTC(next.getUTCFullYear(),next.getUTCMonth()+2,1)-ZONE_MS;
}
function fitsClosed(row,now,forWrite=false){
  const t=now.getTime(),w=closedWindow(row.month,now);
  if(!w||row.from!==w.from||row.to!==w.to)return false;
  const start=time(row.captured_at),end=time(row.published_at),until=expiry(w);
  return Number.isFinite(start)&&Number.isFinite(end)&&start>=Date.parse(w.to)&&end>=start&&
    end<=t&&end-start<=MAX_PUBLISH_MS&&end<until&&t<until&&
    !!closedWindow(row.month,new Date(start))&&!!closedWindow(row.month,new Date(end))&&
    (!forWrite||(t-start<FRESHNESS_MS&&Math.floor(until/1000)-t/1000>=65));
}
// Prospective extraction of v2 structural/count clauses, NOT historical
// timestamp bypass. Current live validator is unchanged and comparison tests
// exercise these clauses against its actual valid current-month interface.
function validAggregate(usage,costs){
  if(!keys(usage,["totals","rows"])||!keys(costs,["totals","rows"])||
    !keys(usage.totals,["usage_events","input_tokens","output_tokens"])||
    !keys(costs.totals,["unpriced_events"])||!count(usage.totals.usage_events)||
    !tokens(usage.totals.input_tokens)||!tokens(usage.totals.output_tokens)||!count(costs.totals.unpriced_events)||
    !Array.isArray(usage.rows)||usage.rows.length>LABELS.size||!Array.isArray(costs.rows)||costs.rows.length>100)return false;
  if(!usage.rows.every(r=>keys(r,["model","usage_events","input_tokens","output_tokens"])&&LABELS.has(r.model)&&count(r.usage_events)&&tokens(r.input_tokens)&&tokens(r.output_tokens))||
    !costs.rows.every(r=>keys(r,["model","known_amount","currency","priced_events","unpriced_events"])&&LABELS.has(r.model)&&count(r.priced_events)&&count(r.unpriced_events)&&
      (r.known_amount===null&&r.currency===null&&r.priced_events==="0"||money(r.known_amount)&&currency(r.currency)&&r.priced_events!=="0"))||
    !unique(usage.rows,r=>r.model)||!unique(costs.rows,r=>r.model+":"+r.currency)||
    usage.totals.usage_events!==sum(usage.rows,"usage_events")||usage.totals.input_tokens!==knownSum(usage.rows,"input_tokens")||
    usage.totals.output_tokens!==knownSum(usage.rows,"output_tokens")||costs.totals.unpriced_events!==sum(costs.rows,"unpriced_events"))return false;
  const byModel=new Map();
  for(const r of costs.rows)byModel.set(r.model,(byModel.get(r.model)??0n)+BigInt(r.priced_events)+BigInt(r.unpriced_events));
  return byModel.size===usage.rows.length&&usage.rows.every(r=>byModel.get(r.model)===BigInt(r.usage_events));
}
const FIELDS=["history_version","projection_schema_version","month","from","to","timezone","coverage","scope","captured_at","published_at","usage","costs","receipt_sha256"];
export function admitArchive(raw,month,now,forWrite=false){
  try{
    if(!(raw instanceof Uint8Array)||raw.length===0||raw.length>MAX_SNAPSHOT_BYTES||typeof forWrite!=="boolean")return null;
    const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(raw);
    const row=JSON.parse(text);
    if(JSON.stringify(row)!==text||!keys(row,FIELDS)||row.history_version!==1||row.projection_schema_version!==2||row.month!==month||
      row.timezone!==ZONE||row.coverage!=="received_events_only"||row.scope!=="model"||!fitsClosed(row,now,forWrite)||
      !validAggregate(row.usage,row.costs))return null;
    // Unkeyed integrity receipt binds sanitized bytes and exact query/window
    // metadata, not source authenticity, finality, or provider authority.
    const {receipt_sha256,...unsigned}=row;
    if(typeof receipt_sha256!=="string"||receipt_sha256!==hash(encode(unsigned)))return null;
    return {row,expiresAt:expiry(closedWindow(month,now))};
  }catch{return null;}
}
function sourceReport(r,w,metric){
  return validateDashboard(r)&&r.from===w.from&&r.to===w.to&&r.timezone===ZONE&&r.coverage==="received_events_only"&&
    r.metric===metric&&r.page===1&&r.has_more===false;
}
export function buildArchive({month,capturedAt,publishedAt,usage,costs},now){
  const w=closedWindow(month,now);
  if(!w||!sourceReport(usage,w,"usage")||!sourceReport(costs,w,"api_estimate"))throw Error("archive_source_hold");
  const aggregate=projectSnapshot(month,capturedAt,usage,costs,true);
  const unsigned={history_version:1,projection_schema_version:aggregate.schema_version,month,from:w.from,to:w.to,
    timezone:ZONE,coverage:"received_events_only",scope:"model",captured_at:capturedAt,published_at:publishedAt,usage:aggregate.usage,costs:aggregate.costs};
  const raw=encode({...unsigned,receipt_sha256:hash(encode(unsigned))});
  if(!admitArchive(raw,month,now,true))throw Error("archive_admission_hold");
  return raw;
}
async function boundedBody(request){
  const c=request.headers.get("content-length");
  if(request.headers.has("content-encoding")||!/^(?:application\/json)(?:;\s*charset=utf-8)?$/i.test(request.headers.get("content-type")??""))return {status:415};
  if(c!==null&&!/^(?:0|[1-9][0-9]{0,8})(?![\s\S])/.test(c))return {status:400};
  if(c!==null&&Number(c)>MAX_SNAPSHOT_BYTES)return {status:413};
  if(!request.body)return {status:400};
  const reader=request.body.getReader(),out=new Uint8Array(MAX_SNAPSHOT_BYTES);
  let used=0,reads=0;
  try{
    for(;;){
      const {done,value}=await reader.read();if(done)break;
      if(!(value instanceof Uint8Array)||value.length>MAX_SNAPSHOT_BYTES-used||++reads>1024){void reader.cancel().catch(()=>{});return {status:413};}
      out.set(value,used);used+=value.length;
    }
  }finally{reader.releaseLock();}
  return c!==null&&Number(c)!==used?{status:400}:{raw:out.subarray(0,used)};
}
const bearer=/^Bearer ([A-Za-z0-9_-]{42}[AEIMQUYcgkosw048])(?![\s\S])/;
const fingerprint=/^[a-f0-9]{64}(?![\s\S])/;
function equalDigest(a,b){return timingSafeEqual(Buffer.from(a,"hex"),Buffer.from(b,"hex"));}
export async function serveHistoryPreview(request,fixture,clock){
  // Inert test shape only. No provider/env/global authority or alternate host.
  if(fixture?.kind!=="inert-history-fixture"||typeof clock!=="function")return response(503);
  try{
    let last=-Infinity;
    const observeNow=()=>{
      const current=clock();
      if(!(current instanceof Date)||!Number.isFinite(current.getTime())||current.getTime()<last)throw Error("history_clock_hold");
      last=current.getTime();return current;
    };
    const now=observeNow(),url=new URL(request.url);
    const month=url.pathname.startsWith(PATH)?url.pathname.slice(PATH.length):"";
    const w=closedWindow(month,now);
    if(!w||request.url!==`https://${HOST}${PATH}${month}`||request.headers.has("origin"))return response(404);
    if(request.method!=="GET"&&request.method!=="PUT")return response(405);
    const {readDigest,writeDigest,kv}=fixture;
    if(typeof readDigest!=="string"||typeof writeDigest!=="string"||!fingerprint.test(readDigest)||!fingerprint.test(writeDigest)||
      equalDigest(readDigest,writeDigest)||typeof kv?.get!=="function"||typeof kv?.put!=="function")return response(503);
    const token=bearer.exec(request.headers.get("authorization")??"")?.[1];
    if(!token||!equalDigest(hash(token),request.method==="GET"?readDigest:writeDigest))return response(401);
    const key=KEY_PREFIX+month;
    if(request.method==="GET"){
      const raw=await kv.get(key);
      // Absence is meaningful only inside a still-admissible closed window.
      const afterRead=observeNow();
      if(!closedWindow(month,afterRead))return response(503);
      if(raw===null)return response(404);
      return admitArchive(raw,month,afterRead)?response(200,raw):response(503);
    }
    const b=await boundedBody(request);if(!b.raw)return response(b.status);
    const admitted=admitArchive(b.raw,month,observeNow(),true);if(!admitted)return response(422);
    const prior=await kv.get(key);
    // This read/check/write is NOT a CAS. Only an inert single-writer witness.
    if(prior!==null){
      if(!admitArchive(prior,month,observeNow())||!Buffer.from(prior).equals(Buffer.from(b.raw)))return response(409);
      return response(204);
    }
    // Revalidate after observation: no expiry or month rollover across write.
    if(!admitArchive(b.raw,month,observeNow(),true))return response(422);
    await kv.put(key,b.raw,{expiration:Math.floor(admitted.expiresAt/1000)});
    return response(204);
  }catch{return response(503);}
}
// Browser-facing state model (not registered). Caller still needs existing
// owner-only Vercel boundary; no raw source or history fallback.
export function historyView({month,currentBytes,archiveStatus,archiveBytes},now){
  const months=historyMonths(now);
  if(!months.includes(month))return {status:"invalid_month",months,report:null};
  if(month===months[0]){
    const live=admitSnapshot(currentBytes,now);
    return live?.month===month?{status:"current_fresh",months,report:live.data,asOf:live.capturedAt}:
      {status:"current_unavailable",months,report:null};
  }
  if(archiveStatus===404)return {status:"archive_missing",months,report:null};
  if(archiveStatus!==200)return {status:"archive_unavailable",months,report:null};
  const r=admitArchive(archiveBytes,month,now);
  return r?{status:"archived_as_of",months,report:{usage:r.row.usage,costs:r.row.costs},asOf:r.row.captured_at,coverage:r.row.coverage}:
    {status:"archive_unavailable",months,report:null};
}

// Inert page-selection seam only: authorization is an independently injected
// server-side fact, NOT a query/header/browser supplied identity or real Vercel
// proof. No read of any store until the eventual real authenticated adapter.
export function previewPageState(request,fixture,now){
  if(fixture?.kind!=="inert-history-view-fixture"||fixture.ownerAuthorized!==true)return {httpStatus:401,view:null};
  try{
    if(request.method!=="GET")return {httpStatus:405,view:null};
    const url=new URL(request.url),months=historyMonths(now);
    const base=`https://dashboard.fixture.example${url.pathname}`;
    if(!["/","/api/dashboard"].includes(url.pathname))return {httpStatus:404,view:null};
    const month=url.searchParams.get("month")??months[0];
    // Exact canonical single selector or no selector, no project/day/page,
    // no encoded aliases, trailing query, duplicate, arbitrary upstream.
    if(!months.includes(month)||request.url!==(url.search?base+"?month="+month:base))return {httpStatus:400,view:null};
    const view=historyView({month,currentBytes:fixture.currentBytes,archiveStatus:fixture.archiveStatus,archiveBytes:fixture.archiveBytes},now);
    return {httpStatus:200,view};
  }catch{return {httpStatus:400,view:null};}
}
