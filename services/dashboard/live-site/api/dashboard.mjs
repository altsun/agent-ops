// Separate deployment package. Vercel Authentication / All Deployments is a
// required environmental precondition for both routes. This handler does not
// implement authentication or accept identity from any caller-controlled header.
import validateDashboard from "../runtime/api/src/validation/dashboard-response.cjs";
import { reports } from "../runtime/dashboard/report-client.mjs";
import { fail, filter, html, render, synthetic } from "../runtime/dashboard/site/view.mjs";

function configuredOrigin(env) {
  const host = env.AGENT_OPS_VERCEL_REPORT_HOST;
  const origin = env.AGENT_OPS_VERCEL_REPORT_ORIGIN;
  // Set the expected DNS hostname independently of the URL in project settings.
  // The configured origin must be exactly the one approved HTTPS service, with
  // no alternate port, credentials, path, query string, fragment or IP literal.
  if (typeof host !== "string" || host.length > 253 ||
      !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(host) ||
      /(?:^|\.)(?:local|localhost|internal|lan|test)$/.test(host) ||
      origin !== `https://${host}`) throw Error("report config");
  return origin;
}

export function createHandler({env=process.env,transport=fetch,clock=()=>new Date()} = {}) {
  return async request => {
    if (request.method !== "GET") return fail(405);
    try {
      const url = new URL(request.url);
      if (url.pathname !== "/" && url.pathname !== "/api/dashboard") return fail(404);
      const view = filter(url, clock());
      if (!view) return fail(400);
      const mode = env.AGENT_OPS_VERCEL_REPORT_MODE;
      if (mode === undefined || mode === "synthetic") return html(render(view, synthetic(view), "synthetic"));
      if (mode !== "live") return fail(503);
      const data = await reports({
        origin:configuredOrigin(env),
        token:env.AGENT_OPS_VERCEL_REPORT_TOKEN,
        view,transport,validateDashboard,
      });
      return html(render(view,data,"live"));
    } catch {
      return fail(503);
    }
  };
}

export default { fetch: createHandler() };
