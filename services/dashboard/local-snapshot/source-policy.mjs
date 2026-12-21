import { DASHBOARD_ROUTES, DASHBOARD_SCOPE, dashboardReadPolicy, monthOptions } from "../report-policy.mjs";

export const SOURCE_HOST = "127.0.0.1";
export const SOURCE_PORT = 8789;
export const SOURCE_AUTHORITY = "127.0.0.1:8789";

export function snapshotSourceRequest(method, target, headers, address, now) {
  if (address!==SOURCE_HOST || headers.host!==SOURCE_AUTHORITY || headers.origin!==undefined) return 404;
  if (method!=="GET") return 405;
  if (typeof target!=="string" || target.length>2048 || target.includes("#") ||
      headers["transfer-encoding"]!==undefined ||
      headers["content-length"]!==undefined && headers["content-length"]!=="0") return 400;
  const rawPath=target.split("?",1)[0];
  if (rawPath!==DASHBOARD_ROUTES.usage && rawPath!==DASHBOARD_ROUTES.costs) return 404;
  const url=new URL("http://"+SOURCE_AUTHORITY+target);
  const permission=dashboardReadPolicy(method,url,{scopes:[DASHBOARD_SCOPE],device_id:null},now);
  const current=monthOptions(now)[0];
  const expectedMetric=rawPath===DASHBOARD_ROUTES.usage?"api_equivalent":"api_estimate";
  if (!permission || permission.group!=="model" || permission.from!==current.from ||
      permission.to!==current.to || permission.page!==1 || permission.metric!==expectedMetric ||
      url.searchParams.get("page")!=="1") return 400;
  return url;
}

// Hold the only slot until actual handler settlement, not browser/socket close.
export function createSnapshotSourceAdmission(handler, clock = () => new Date()) {
  let busy=false;
  const refuse=status=>new Response(null,{status,headers:{"Cache-Control":"private, no-store"}});
  return async ({method,target,headers,address}) => {
    try {
      const now=clock();
      const allowed=snapshotSourceRequest(method,target,headers,address,now);
      if (typeof allowed==="number") return refuse(allowed);
      if (busy) return refuse(503);
      busy=true;
      try {
        const authorization=headers.authorization;
        const request=new Request(allowed,{method:"GET",headers:
          typeof authorization==="string"?{authorization}:{}});
        const response=await handler(request,now);
        const headersOut=new Headers(response.headers);
        headersOut.set("Cache-Control","private, no-store");
        return new Response(response.body,{status:response.status,headers:headersOut});
      } finally {
        busy=false;
      }
    } catch {
      return refuse(503);
    }
  };
}
