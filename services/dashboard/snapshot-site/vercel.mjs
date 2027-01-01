import { createHandler } from "./entry.mjs";
import { createStoreReader } from "./read.mjs";
import { createHistoryReader } from "../history/read.mjs";

export function createWebHandler({env={},transport=fetch,clock,history}={}) {
  const mode=env.AGENT_OPS_VERCEL_SNAPSHOT_MODE;
  // History is never loaded from environment flags or browser input. A later
  // verified server owner-auth adapter and distinct reader config must be
  // explicitly injected at deployment wiring; the default export remains old.
  if(history!==undefined&&mode!=="snapshot")return createHandler({clock,history});
  if (mode===undefined || mode==="synthetic") return createHandler({clock});
  // Only this explicit mode opts into the fixed private storage GET. No legacy
  // mode/config fallback, no token in the browser, and no sample on live error.
  let historyBinding;
  if(history!==undefined){
    try{historyBinding={enabled:history.enabled,hostname:history.hostname,authorizeOwner:history.authorizeOwner,
      loadArchive:createHistoryReader({...history.reader,liveCredential:env.AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN,transport})};}
    catch{historyBinding={enabled:false};}
  }
  return createHandler({clock,history:historyBinding,loadSnapshot:context=>{
    if (mode!=="snapshot") throw Error("snapshot configuration");
    const read=createStoreReader({
      hostname:env.AGENT_OPS_VERCEL_SNAPSHOT_HOST,
      endpoint:env.AGENT_OPS_VERCEL_SNAPSHOT_URL,
      credential:env.AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN,
      transport,
    });
    return read(context);
  }});
}

export default {fetch:createWebHandler({env:process.env})};
