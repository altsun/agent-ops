import validateDashboard from '../../api/src/validation/dashboard-response.cjs';
import {monthOptions,DASHBOARD_ROUTES,DASHBOARD_TIMEZONE} from '../report-policy.mjs';
import {projectSnapshot} from './project.mjs';
import {admitSnapshot,FRESHNESS_MS,MAX_SNAPSHOT_BYTES,SNAPSHOT_PATH} from '../snapshot-site/snapshot.mjs';

const EXISTING_SOURCE='http://127.0.0.1:8787', ISOLATED_SOURCE='http://127.0.0.1:8789';
const SOURCE_MAX=1024*1024;
const SOURCE_TIMEOUT=4500, WRITE_TIMEOUT=2500;
const SOURCE_KEY='dashboard:snapshot-publisher', WRITER_KEY='snapshot-store:writer';
const tokenSyntax=/^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048](?![\s\S])/;
const dns=/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?![\s\S])/;
const jsonType=/^application\/json(?:;\s*charset=utf-8)?(?![\s\S])/i;
const cacheTokens=headers=>(headers.get('cache-control')??'').split(',').map(token=>token.trim().toLowerCase());
const noStore=headers=>cacheTokens(headers).includes('no-store');
const contentLength=/^(?:0|[1-9][0-9]{0,8})(?![\s\S])/;
const state=status=>({status});
const missing=()=>{throw Error('publisher_unavailable');};
function validHost(host) {
  return typeof host==='string'&&host.length<=253&&dns.test(host)&&!/(?:^|\.)(?:local|localhost|internal|lan|test|invalid)$/.test(host)&&
    new URL(`https://${host}`).hostname===host;
}
function checkToken(token) {if(typeof token!=='string'||!tokenSyntax.test(token)) missing(); return token;}
async function withDeadline(ms, task) {
  const aborter=new AbortController();
  let timer;
  try {
    return await Promise.race([Promise.resolve().then(()=>task(aborter.signal)), new Promise((_,reject)=>{
      timer=setTimeout(()=>{aborter.abort();reject(Error('publisher_timeout'));},ms);
    })]);
  } finally {clearTimeout(timer);aborter.abort();}
}
async function boundedJson(response,url,signal) {
  const length=response.headers.get('content-length');
  const stream=response.body;
  let reader;
  try {
    if(response.status!==200||response.redirected||response.url!==url||
       !jsonType.test(response.headers.get('content-type')??'')||
       response.headers.has('content-encoding')||!noStore(response.headers)||!cacheTokens(response.headers).includes('private')||!stream||
       (length!==null&&(!contentLength.test(length)||Number(length)>SOURCE_MAX))) missing();
    reader=stream.getReader(); const out=new Uint8Array(SOURCE_MAX);
    let used=0, reads=0;
    for(;;) {
      const {done,value}=await reader.read();signal.throwIfAborted();if(done)break;
      if(!(value instanceof Uint8Array)||value.length>out.length-used||++reads>2048)missing();
      out.set(value,used);used+=value.length;
    }
    if(!used||length!==null&&used!==Number(length))missing();
    return JSON.parse(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(out.subarray(0,used)));
  } finally {
    if(reader){void reader.cancel().catch(()=>{});reader.releaseLock();}
    else if(stream){void stream.cancel().catch(()=>{});}
  }
}
export function publisherArgs(argv) {
  const isolatedSource=argv.includes('--isolated-source'), modelNames=argv.includes('--model-names');
  const args=argv.filter(arg=>arg!=='--isolated-source'&&arg!=='--model-names');
  if(argv.length-args.length!==Number(isolatedSource)+Number(modelNames))return null;
  const mode=modelNames?{modelNames:true}:{};
  if(args.length===1&&args[0]==='--dry-run-source')return {dryRun:true,hostname:null,isolatedSource,...mode};
  if(args.length===2&&args[0]==='--snapshot-host'&&validHost(args[1]))return {dryRun:false,hostname:args[1],isolatedSource,...mode};
  return null;
}

// One local pass. Unlock never retries an uncertain write. Production callers
// must supply a fixed operator-pinned hostname and the Windows Vault adapter.
export async function publishOnce({hostname,dryRun,isolatedSource=false,modelNames=false,acquire,vault,transport,now=()=>new Date()}) {
  if (typeof isolatedSource!=='boolean' || typeof modelNames!=='boolean' || dryRun!==true && dryRun!==false ||
      dryRun&&hostname!==null || !dryRun&&!validHost(hostname))return state('configuration_unavailable');
  let release, startedWrite=false;
  try {
    release=await acquire();if(!release)return state('busy');
    const sourceToken=checkToken(await vault(SOURCE_KEY));
    const start=new Date(now().getTime()); const capturedAt=start.toISOString(), window=monthOptions(start)[0];
    const baseHeaders={Accept:'application/json','Accept-Encoding':'identity','Cache-Control':'no-store'};
    const read=async(kind,metric,responseMetric)=>withDeadline(SOURCE_TIMEOUT,async signal=>{
      const params=new URLSearchParams({from:window.from,to:window.to,metric,
        group_by:'model',timezone:DASHBOARD_TIMEZONE,page:'1'});
      const expected=(isolatedSource?ISOLATED_SOURCE:EXISTING_SOURCE)+DASHBOARD_ROUTES[kind]+'?'+params;
      const headers={...baseHeaders,Authorization:`Bearer ${sourceToken}`};
      const result=await boundedJson(await transport(expected,{method:'GET',redirect:'error',
        cache:'no-store',credentials:'omit',signal,headers}),expected,signal);
      if(!validateDashboard(result)||result.from!==window.from||result.to!==window.to||
         result.timezone!==DASHBOARD_TIMEZONE||result.metric!==responseMetric||
         result.coverage!=='received_events_only'||result.page!==1||result.has_more!==false)missing();
      return result;
    });
    // The snapshot shows token-billed API estimates. Usage still requires the
    // dashboard's explicit api_equivalent selector; cost rows select the
    // separate api_estimate metric and never mix the two.
    const usage=await read('usage','api_equivalent','usage'), costs=await read('costs','api_estimate','api_estimate');
    const draft=projectSnapshot(window.key,capturedAt,usage,costs,modelNames);
    const prepare=()=>{
      const publish=new Date(now().getTime());
      const bytes=new TextEncoder().encode(JSON.stringify({...draft,published_at:publish.toISOString()}));
      const seconds=Math.floor((start.getTime()+FRESHNESS_MS)/1000)-publish.getTime()/1000;
      // Leave the Worker's 65 second margin plus the complete transport budget.
      if(seconds<65+WRITE_TIMEOUT/1000||!dryRun&&Date.parse(window.to)-publish.getTime()<=WRITE_TIMEOUT||bytes.length>MAX_SNAPSHOT_BYTES||!admitSnapshot(bytes,publish))missing();
      return bytes;
    };
    if(dryRun){prepare();return state('source_validated_no_write');}
    // Refuse stale/rollover input before loading the separate writer capability.
    prepare();
    const writerToken=checkToken(await vault(WRITER_KEY));
    if(writerToken===sourceToken)missing();
    const dest=`https://${hostname}${SNAPSHOT_PATH}`;
    const body=prepare(), headers={...baseHeaders,'Content-Type':'application/json',Authorization:`Bearer ${writerToken}`};
    return await withDeadline(WRITE_TIMEOUT,async signal=>{
      startedWrite=true;
      const r=await transport(dest,{method:'PUT',redirect:'error',cache:'no-store',
        credentials:'omit',signal,headers,body});
      if(r.body)void r.body.cancel().catch(()=>{});
      const len=r.headers.get('content-length');
      if(r.status!==204||r.redirected||r.url!==dest||!noStore(r.headers)||r.body||
         len!==null&&len!=='0'||r.headers.has('transfer-encoding'))missing();
      return state('published');
    });
  } catch {return state(startedWrite?'write_unconfirmed':'source_unavailable');}
  finally {try {await release?.();}catch{/* A retained lock safely prevents a second run. */}}
}
