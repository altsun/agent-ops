import { closedWindow } from "./archive.mjs";
import { HISTORY_PATH, validHost, validToken, requestOptions, exactJsonResponse, rejectBody, boundedBytes } from "./boundary.mjs";
// Explicit separate read capability. No URL or credential selected by browser.
export function createHistoryReader({hostname,prefix,credential,liveCredential,transport}){
  if(!validHost(hostname)||prefix!==`https://${hostname}${HISTORY_PATH}`||!validToken(credential)||!validToken(liveCredential)||credential===liveCredential||typeof transport!=="function")throw Error("history_reader_configuration");
  return async ({month,now,signal})=>{
    if(!closedWindow(month,now))throw Error("history_month_hold");signal.throwIfAborted();
    const endpoint=prefix+month,response=await transport(endpoint,requestOptions(credential,signal));signal.throwIfAborted();
    if(response?.redirected!==false||response.url!==endpoint)rejectBody(response);
    if(response.status===404){
      // HTTP fetch may expose an empty stream even for an empty response.
      const length=response.headers.get("content-length");
      if(response.headers.has("content-encoding")||length!==null&&length!=="0")rejectBody(response);
      if(response.body!==null&&(await boundedBytes(response.body,length,signal,true)).byteLength!==0)rejectBody(response);
      return {status:404};
    }
    return {status:200,bytes:await exactJsonResponse(response,endpoint,signal)};
  };
}
