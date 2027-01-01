// Unregistered, exact closed-month source collection. No production listener
// or publisher integration, no ambient transport and no automatic backfill.
import { performance } from "node:perf_hooks";
import validateDashboard from "../../api/src/validation/dashboard-response.cjs";
import { projectSnapshot } from "../local-snapshot/project.mjs";
import { DASHBOARD_ROUTES, DASHBOARD_SCOPE, dashboardReadPolicy } from "../report-policy.mjs";
import { SOURCE_AUTHORITY, SOURCE_HOST } from "../local-snapshot/source-policy.mjs";
import { admitArchive, closedWindow, encode, hash, ZONE } from "./archive.mjs";
import { validToken, validDigest, sameDigest, monotonic, hidden, exactJsonResponse, requestOptions, boundedBytes, jsonType } from "./boundary.mjs";
function sourceJson(raw){const text=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(raw),row=JSON.parse(text);if(JSON.stringify(row)!==text)throw Error("history_source_canonical_hold");return row;}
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

const origin=`http://${SOURCE_AUTHORITY}`;
function targets(w){return [DASHBOARD_ROUTES.usage+"?"+new URLSearchParams({from:w.from,to:w.to,metric:"api_equivalent",group_by:"model",timezone:ZONE,page:"1"}),DASHBOARD_ROUTES.costs+"?"+new URLSearchParams({from:w.from,to:w.to,metric:"api_estimate",group_by:"model",timezone:ZONE,page:"1"})];}
function grantValid(grant,now){return grant?.enabled===true&&!!closedWindow(grant.month,now)&&Number.isSafeInteger(grant.issuedAt)&&Number.isSafeInteger(grant.expiresAt)&&grant.expiresAt>grant.issuedAt&&grant.expiresAt-grant.issuedAt<=600_000&&now.getTime()>=grant.issuedAt&&now.getTime()<grant.expiresAt;}
// A future separately reviewed listener may bind this to the same loopback
// boundary with a distinct token registry and read-only query adapter. This
// function is NOT registered by existing listen.ts. Exactly one ordered pair,
// no retries and no new production authorization inferred from the grant.
export function createClosedSourceAdmission({grant,historyDigest,currentDigest,handler,clock=()=>new Date()}={}){
  const g=grant&&Object.freeze({...grant});let next=0,busy=false,failed=false;const tick=monotonic(clock);
  return async ({method,target,headers,address})=>{
    try{
      const now=tick();if(failed||busy||!grantValid(g,now)||!validDigest(historyDigest)||!validDigest(currentDigest)||sameDigest(historyDigest,currentDigest)||typeof handler!=="function")return hidden(503);
      if(address!==SOURCE_HOST||headers.host!==SOURCE_AUTHORITY||headers.origin!==undefined)return hidden(404);
      if(method!=="GET")return hidden(405);
      if(typeof target!=="string"||target.length>2048||headers["transfer-encoding"]!==undefined||headers["content-length"]!==undefined&&headers["content-length"]!=="0")return hidden(400);
      const w=closedWindow(g.month,now),paths=targets(w);
      if(next>=paths.length||target!==paths[next])return hidden(400);
      const auth=headers.authorization??"",token=typeof auth==="string"&&auth.startsWith("Bearer ")?auth.slice(7):null;
      if(!validToken(token)||!sameDigest(hash(token),historyDigest))return hidden(401);
      const url=new URL(origin+target),permission=dashboardReadPolicy(method,url,{scopes:[DASHBOARD_SCOPE],device_id:null},now);
      if(!permission||permission.group!=="model"||permission.page!==1||permission.from!==w.from||permission.to!==w.to)return hidden(400);
      busy=true;next++;
      // A single referenced deadline spans the delegated handler and body,
      // not a fresh body budget after the handler returns. Reserve before I/O.
      const controller=new AbortController(),signal=controller.signal,started=performance.now();
      const sourceRequest=new Request(url,{method:"GET",headers:{authorization:auth},signal});
      const timer=setTimeout(()=>controller.abort(Error("history_source_deadline")),2500);
      const withinDeadline=()=>{if(performance.now()-started>=2500&&!signal.aborted)controller.abort(Error("history_source_deadline"));signal.throwIfAborted();};
      let abort;
      const operation=async()=>{
        const result=await handler(sourceRequest,now);
        // Even a late handler that ignores abort must not begin body reading.
        try{withinDeadline();if(!grantValid(g,tick()))throw Error("history_source_hold");}
        catch(error){if(result?.body)void result.body.cancel().catch(()=>{});throw error;}
        if(result.status!==200||!jsonType(result.headers.get("content-type"))||result.headers.has("content-encoding")){
          if(result.body)void result.body.cancel().catch(()=>{});throw Error("history_source_hold");
        }
        const raw=await boundedBytes(result.body,result.headers.get("content-length"),signal);
        withinDeadline();const report=sourceJson(raw),after=tick();
        if(!grantValid(g,after)||!sourceReport(report,w,permission.kind==="usage"?"usage":"api_estimate"))throw Error("history_source_hold");
        withinDeadline();return new Response(raw,{status:200,headers:{"Content-Type":"application/json; charset=utf-8","Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"}});
      };
      try{return await Promise.race([new Promise((_,reject)=>{abort=()=>reject(signal.reason);signal.addEventListener("abort",abort,{once:true});}),operation()]);}
      catch{failed=true;return hidden(503);}
      finally{
        clearTimeout(timer);signal.removeEventListener("abort",abort);
        // Retain the platform Request through deadline settlement. Some
        // runtimes link Request.signal through a weak follower.
        if(signal.aborted&&!sourceRequest.signal.aborted)failed=true;
        busy=false;
      }
    }catch{failed=true;return hidden(503);}
  };
}
// Separate explicit one-shot read-only archive capture. Never performs a store
// write or automatically iterates months. The collector holds unredacted rows
// only in memory until projection, never logs/caches/returns them.
export function createClosedArchiveCapture({grant,credential,currentCredential,transport,clock=()=>new Date()}={}){
  const g=grant&&Object.freeze({...grant});let spent=false;
  return async ()=>{
    const tick=monotonic(clock),start=tick();
    if(spent||!grantValid(g,start)||!validToken(credential)||!validToken(currentCredential)||credential===currentCredential||typeof transport!=="function")throw Error("history_capture_hold");spent=true;
    const w=closedWindow(g.month,start),paths=targets(w),rows=[];
    for(const [i,path] of paths.entries()){
      const before=tick();if(!grantValid(g,before))throw Error("history_capture_hold");
      const signal=AbortSignal.timeout(2500),endpoint=origin+path;let abort;
      try{const result=await Promise.race([new Promise((_,reject)=>{abort=()=>reject(Error("history_capture_hold"));signal.addEventListener("abort",abort,{once:true});}),async function(){const response=await transport(endpoint,requestOptions(credential,signal));const raw=await exactJsonResponse(response,endpoint,signal);return sourceJson(raw);}()]);
        if(!sourceReport(result,w,i===0?"usage":"api_estimate"))throw Error("history_capture_hold");rows.push(result);
      }finally{signal.removeEventListener("abort",abort);}
      if(!grantValid(g,tick()))throw Error("history_capture_hold");
    }
    const end=tick();if(!grantValid(g,end))throw Error("history_capture_hold");return buildArchive({month:g.month,capturedAt:start.toISOString(),publishedAt:end.toISOString(),usage:rows[0],costs:rows[1]},end);
  };
}
