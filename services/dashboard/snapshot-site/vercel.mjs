import { createHandler } from "./entry.mjs";
import { createStoreReader } from "./read.mjs";

export function createWebHandler({env={},transport=fetch,clock}={}) {
  const mode=env.AGENT_OPS_VERCEL_SNAPSHOT_MODE;
  if (mode===undefined || mode==="synthetic") return createHandler({clock});
  // Only this explicit mode opts into the fixed private storage GET. No legacy
  // mode/config fallback, no token in the browser, and no sample on live error.
  return createHandler({clock,loadSnapshot:context=>{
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
