// Shared bounded history wire validator. No network or provider entrypoint.
import { createHash } from "node:crypto";
import { monthOptions } from "../site/window.mjs";
import { APPROVED_MODEL_IDS, FRESHNESS_MS, MAX_SNAPSHOT_BYTES } from "../snapshot-site/snapshot.mjs";

const MAX_PUBLISH_MS = 10 * 60_000;
const ZONE_MS = 7 * 3600_000;
export const ZONE = "Asia/Ho_Chi_Minh";
const LABELS = new Set([...APPROVED_MODEL_IDS, "GPT", "Claude", "Gemini", "DeepSeek", "Khác"]);
export const encode = x => new TextEncoder().encode(JSON.stringify(x));
export const hash = x => createHash("sha256").update(x).digest("hex");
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
export function closedWindow(month,now){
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
