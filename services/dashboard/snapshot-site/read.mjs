import { MAX_SNAPSHOT_BYTES, SNAPSHOT_PATH } from "./snapshot.mjs";

const dns=/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?![\s\S])/;
const bearer=/^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048](?![\s\S])/;
const contentType=/^application\/json(?:;\s*charset=utf-8)?(?![\s\S])/i;

export function createStoreReader({hostname,endpoint,credential,transport}) {
  // Check two separate pieces of private operator config. Request or response
  // metadata must never select the upstream or turn this into a proxy.
  if (typeof hostname!=="string" || hostname.length>253 || !dns.test(hostname) ||
      /(?:^|\.)(?:local|localhost|internal|lan|test)$/.test(hostname) ||
      endpoint!==`https://${hostname}${SNAPSHOT_PATH}` ||
      typeof credential!=="string" || !bearer.test(credential)) throw Error("snapshot configuration");

  return async ({signal}) => {
    signal.throwIfAborted();
    const response=await transport(endpoint,{
      method:"GET",redirect:"error",cache:"no-store",credentials:"omit",
      referrerPolicy:"no-referrer",signal,headers:{
        "Authorization":`Bearer ${credential}`,"Accept":"application/json",
        "Accept-Encoding":"identity","Cache-Control":"no-store",
      },
    });
    const reject=reason=>{
      if (response.body) void response.body.cancel().catch(()=>{});
      throw Error(reason);
    };
    if (response.redirected || response.url!==endpoint || response.status!==200 ||
        !contentType.test(response.headers.get("content-type")??"") ||
        response.headers.has("content-encoding") || !response.body) reject("snapshot response");
    const length=response.headers.get("content-length");
    if (length!==null && (!/^[1-9][0-9]{0,4}(?![\s\S])/.test(length) || Number(length)>MAX_SNAPSHOT_BYTES))
      reject("snapshot size");

    const reader=response.body.getReader();
    const abort=()=>{void reader.cancel().catch(()=>{});};
    signal.addEventListener("abort",abort,{once:true});
    try {
      signal.throwIfAborted();
      const bounded=new Uint8Array(MAX_SNAPSHOT_BYTES);
      let used=0, reads=0;
      for (;;) {
        const {done,value}=await reader.read();
        signal.throwIfAborted();
        if(done) break;
        if(!(value instanceof Uint8Array) || value.byteLength>bounded.byteLength-used || ++reads>1024)
          throw Error("snapshot size");
        bounded.set(value,used);
        used+=value.byteLength;
      }
      if (!used || length!==null && Number(length)!==used) throw Error("snapshot size");
      return bounded.subarray(0,used);
    } finally {
      signal.removeEventListener("abort",abort);
      // No await: a delegated stream can fail to settle its cancellation.
      void reader.cancel().catch(()=>{});
      reader.releaseLock();
    }
  };
}
