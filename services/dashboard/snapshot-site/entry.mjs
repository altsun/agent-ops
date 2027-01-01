// Vercel Authentication / All Deployments is required for both request paths.
// No app/browser-supplied credential, provider, network or storage is wired here.
import { admitSnapshot } from "./snapshot.mjs";
import { serveHistoryPage } from "../history/page.mjs";
import { fail, filter, html, render } from "../site/view.mjs";

function fixture(now, month) {
  const ts=now.toISOString();
  return new TextEncoder().encode(JSON.stringify({
    schema_version:2,month,captured_at:ts,published_at:ts,
    usage:{totals:{usage_events:"5",input_tokens:"1200",output_tokens:null},
      rows:[{model:"gpt-6.2-astra",usage_events:"5",input_tokens:"1200",output_tokens:null}]},
    costs:{totals:{unpriced_events:"2"},rows:[{model:"gpt-6.2-astra",known_amount:"0.005",currency:"USD",
      priced_events:"3",unpriced_events:"2"}]},
  }));
}

async function readFrom(loader) {
  const signal=AbortSignal.timeout(2500);
  let abort;
  try {
    return await Promise.race([
      new Promise((_,reject)=>{ abort=()=>reject(signal.reason); signal.addEventListener("abort",abort,{once:true}); }),
      loader({signal}),
    ]);
  } finally {
    signal.removeEventListener("abort",abort);
  }
}

// A future server-only, IAM-bound adapter can provide this zero-input loader.
// It must enforce the 64 KiB bound while receiving, never follow redirects, and
// observe the supplied signal. Request metadata is never passed to the loader.
export function createHandler({loadSnapshot,clock=()=>new Date(),history} = {}) {
  return async request => {
    if(history!==undefined)return serveHistoryPage(request,history,loadSnapshot,readFrom,clock);
    if (request.method !== "GET") return fail(405);
    try {
      const url=new URL(request.url);
      if (url.pathname!=="/" && url.pathname!=="/api/dashboard") return fail(404);
      const now=clock();
      const view=filter(url,now);
      if (!view || view.group!=="model" || view.key!==view.months[0].key ||
          view.usagePage!==1 || view.costPage!==1) return fail(400);
      const isFixture=loadSnapshot===undefined;
      const raw=isFixture?fixture(now,view.key):await readFrom(loadSnapshot);
      const snapshot=admitSnapshot(raw,isFixture?now:clock());
      if (!snapshot || snapshot.month!==view.key) return fail(503);
      return html(render(view,snapshot.data,isFixture?"snapshot-fixture":"snapshot",
        {capturedAt:snapshot.capturedAt,schemaVersion:snapshot.schemaVersion}));
    } catch { return fail(503); }
  };
}

export default {fetch:createHandler()};
