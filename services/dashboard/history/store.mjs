// Unregistered archive store adapter. No default binding or live environment.
import { admitArchive, closedWindow, hash } from "./archive.mjs";
import { HISTORY_PATH,HISTORY_KEY,validHost,validToken,validDigest,sameDigest,jsonType,hidden,monotonic,boundedBytes } from "./boundary.mjs";
// Binding identity and exclusive writer must be separately checked by operator.
// A JS object identity check alone is NOT proof of distinct provider KV.
export function createArchiveStore(config={},clock=()=>new Date()){
  const frozen=Object.freeze({...config,writeGrant:config.writeGrant&&Object.freeze({...config.writeGrant})});let spent=false;
  return async request=>{
    try{
      const {hostname,kv,liveKV,namespace,readDigest,writeDigest,liveReadDigest,liveWriteDigest,writeEnabled,writeGrant}=frozen;
      const ds=[readDigest,writeDigest,liveReadDigest,liveWriteDigest];
      if(!validHost(hostname)||namespace!=="dashboard-history-v1"||!kv||!liveKV||kv===liveKV||typeof kv.get!=="function"||typeof kv.put!=="function"||!ds.every(validDigest)||new Set(ds).size!==4)return hidden(503);
      const tick=monotonic(clock),now=tick(),url=new URL(request.url),month=url.pathname.slice(HISTORY_PATH.length);
      if(!closedWindow(month,now)||request.url!==`https://${hostname}${HISTORY_PATH}${month}`||request.headers.has("origin"))return hidden(404);
      if(request.method!=="GET"&&request.method!=="PUT")return hidden(405);
      const a=request.headers.get("authorization")??"",token=a.startsWith("Bearer ")?a.slice(7):null;
      if(!validToken(token)||!sameDigest(hash(token),request.method==="GET"?readDigest:writeDigest))return hidden(401);
      const key=HISTORY_KEY+month;
      const read=async()=>{const stream=await kv.get(key,{type:"stream",cacheTtl:30});return stream===null?null:await boundedBytes(stream);};
      if(request.method==="GET"){
        const raw=await read(),after=tick();if(!closedWindow(month,after))return hidden(503);
        if(raw===null)return hidden(404);
        if(!admitArchive(raw,month,after))return hidden(503);
        const headers=new Headers(hidden(200).headers);headers.set("Content-Type","application/json; charset=utf-8");return new Response(raw,{status:200,headers});
      }
      // One explicit bounded grant in this instance. No automatic backfill,
      // ambient enable flag, cross-request CAS or retry after ambiguous ACK.
      const g=writeGrant;
      if(writeEnabled!==true||spent||g?.month!==month||!validDigest(g.bytesSha256)||!Number.isSafeInteger(g.issuedAt)||!Number.isSafeInteger(g.expiresAt)||g.expiresAt<=g.issuedAt||g.expiresAt-g.issuedAt>600_000||now.getTime()<g.issuedAt||now.getTime()>=g.expiresAt)return hidden(503);
      if(!jsonType(request.headers.get("content-type"))||request.headers.has("content-encoding"))return hidden(415);
      // Reserve this process-local grant before any awaited body/storage I/O.
      spent=true;
      const raw=await boundedBytes(request.body,request.headers.get("content-length")),at=tick();
      if(hash(raw)!==g.bytesSha256||at.getTime()>=g.expiresAt||!admitArchive(raw,month,at,true))return hidden(422);
      const prior=await read(),after=tick(),admitted=admitArchive(raw,month,after,true);
      if(!admitted||after.getTime()>=g.expiresAt)return hidden(422);
      if(prior!==null){if(!admitArchive(prior,month,after)||!Buffer.from(prior).equals(Buffer.from(raw)))return hidden(409);return hidden(204);}
      await kv.put(key,raw.buffer.slice(raw.byteOffset,raw.byteOffset+raw.byteLength),{expiration:Math.floor(admitted.expiresAt/1000)});
      const completed=tick();if(!closedWindow(month,completed)||completed.getTime()>=g.expiresAt)return hidden(503);
      return hidden(204);
    }catch{return hidden(503);}
  };
}
