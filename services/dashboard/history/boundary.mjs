// Shared fixed-target history I/O rules; no ambient transport or credentials.
import { timingSafeEqual } from "node:crypto";
import { MAX_SNAPSHOT_BYTES } from "../snapshot-site/snapshot.mjs";
export const HISTORY_PATH="/v1/history/";
export const HISTORY_KEY="history-v1:";
export const validHost=x=>typeof x==="string"&&x.length<=253&&/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?![\s\S])/.test(x)&&!/(?:^|\.)(?:local|localhost|internal|lan|test)$/.test(x);
export const validToken=x=>typeof x==="string"&&/^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048](?![\s\S])/.test(x);
export const validDigest=x=>typeof x==="string"&&/^[a-f0-9]{64}(?![\s\S])/.test(x);
export const sameDigest=(a,b)=>validDigest(a)&&validDigest(b)&&timingSafeEqual(Buffer.from(a,"hex"),Buffer.from(b,"hex"));
export const jsonType=x=>typeof x==="string"&&/^application\/json(?:;\s*charset=utf-8)?(?![\s\S])/i.test(x);
export const hidden=status=>new Response(null,{status,headers:{"Cache-Control":"private, no-store, max-age=0","CDN-Cache-Control":"no-store","X-Content-Type-Options":"nosniff","X-Robots-Tag":"noindex, noarchive"}});
export function monotonic(clock){let last=-Infinity;return ()=>{const d=clock();if(!(d instanceof Date)||!Number.isFinite(d.getTime())||d.getTime()<last)throw Error("history_clock_hold");last=d.getTime();return new Date(last);};}
export async function boundedBytes(body,length=null,signal,allowEmpty=false){
  if(length!==null&&(!/^(?:0|[1-9][0-9]{0,8})(?![\s\S])/.test(length)||Number(length)>MAX_SNAPSHOT_BYTES))throw Error("history_length_hold");
  if(!body||typeof body.getReader!=="function")throw Error("history_body_hold");
  const reader=body.getReader(),out=new Uint8Array(MAX_SNAPSHOT_BYTES);let n=0,reads=0;
  const abort=()=>{void reader.cancel().catch(()=>{});};signal?.addEventListener("abort",abort,{once:true});
  try{signal?.throwIfAborted();for(;;){const {done,value}=await reader.read();signal?.throwIfAborted();if(done)break;
    if(!(value instanceof Uint8Array)||value.byteLength>out.length-n||++reads>1024)throw Error("history_bound_hold");out.set(value,n);n+=value.byteLength;}
    if(!allowEmpty&&!n||length!==null&&Number(length)!==n)throw Error("history_size_hold");return out.subarray(0,n);
  }finally{signal?.removeEventListener("abort",abort);void reader.cancel().catch(()=>{});reader.releaseLock();}
}
export function rejectBody(response){if(response?.body)void response.body.cancel().catch(()=>{});throw Error("history_response_hold");}
export async function exactJsonResponse(response,endpoint,signal){
  if(response?.redirected!==false||response.url!==endpoint||response.status!==200||!jsonType(response.headers.get("content-type"))||response.headers.has("content-encoding"))rejectBody(response);
  return boundedBytes(response.body,response.headers.get("content-length"),signal);
}
export function requestOptions(token,signal){return {method:"GET",redirect:"error",cache:"no-store",credentials:"omit",referrerPolicy:"no-referrer",signal,headers:{Authorization:`Bearer ${token}`,Accept:"application/json","Accept-Encoding":"identity","Cache-Control":"no-store"}};}
