// Actual existing snapshot page integration, separately injected and default off.
import { admitArchive, closedWindow, historyMonths } from "./archive.mjs";
import { validHost, monotonic } from "./boundary.mjs";
import { admitSnapshot } from "../snapshot-site/snapshot.mjs";
import { fail,html,render } from "../site/view.mjs";
import { monthOptions } from "../site/window.mjs";
const toReport=({totals,rows})=>({totals,page:1,has_more:false,rows:rows.map(({model,...rest})=>({group_key:model,...rest}))});
// The actual platform owner decision must be verified before binding. Not an
// app-supplied header, query, cookie assertion or configuration boolean alone.
export async function serveHistoryPage(request,history,loadSnapshot,readFrom,clock){
  try{
    if(history?.enabled!==true||!validHost(history.hostname)||typeof history.authorizeOwner!=="function"||typeof history.loadArchive!=="function"||typeof loadSnapshot!=="function")return fail(503);
    if(await history.authorizeOwner(request)!==true)return fail(403);
    if(request.method!=="GET")return fail(405);
    const tick=monotonic(clock),now=tick(),url=new URL(request.url),months=historyMonths(now);
    if(!["/","/api/dashboard"].includes(url.pathname))return fail(404);
    const month=url.searchParams.get("month")??months[0],base=`https://${history.hostname}${url.pathname}`;
    if(!months.includes(month)||request.url!==(url.search?base+"?month="+month:base))return fail(400);
    const viewFor=at=>{const windows=monthOptions(at);return {group:"model",months:windows,...windows.find(m=>m.key===month),usagePage:1,costPage:1};};
    const unavailable=(at,state,http=503)=>html(render(viewFor(at),null,"snapshot-history",{historyState:state}),http);
    if(month===months[0]){
      let raw;try{raw=await readFrom(loadSnapshot);}catch{raw=null;}
      const after=tick();if(historyMonths(after)[0]!==month)return fail(503);
      const live=admitSnapshot(raw,after);if(live?.month!==month)return unavailable(after,"current_unavailable");
      return html(render(viewFor(after),live.data,"snapshot-history",{capturedAt:live.capturedAt,schemaVersion:live.schemaVersion,historyState:"current_fresh"}));
    }
    let result;try{result=await readFrom(({signal})=>history.loadArchive({month,now,signal}));}catch{result=null;}
    const after=tick();if(!closedWindow(month,after))return fail(503);
    if(result?.status===404&&result.bytes===undefined)return unavailable(after,"archive_missing",200);
    const archive=result?.status===200?admitArchive(result.bytes,month,after):null;
    if(!archive)return unavailable(after,"archive_unavailable");
    const row=archive.row;
    return html(render(viewFor(after),{usage:toReport(row.usage),costs:toReport(row.costs)},"snapshot-history",{capturedAt:row.captured_at,schemaVersion:row.projection_schema_version,historyState:"archived_as_of"}));
  }catch{return fail(503);}
}
