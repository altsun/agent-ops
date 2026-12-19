// No database binding or browser-side credentials: reuse the read-only report API.
import validateDashboard from "../api/src/validation/dashboard-response.cjs";
import { reports } from "./report-client.mjs";
import { fail, filter, html, render, synthetic } from "./site/view.mjs";
export { monthOptions } from "./report-policy.mjs";
const EMAIL = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+$/i;
export function accessAllowed(env, access, email) {
  const owner = env.DASHBOARD_OWNER_EMAIL;
  const audience = env.DASHBOARD_ACCESS_AUD;
  return typeof owner === "string" && EMAIL.test(owner) && typeof audience === "string" &&
    /^[a-f0-9]{64}$/.test(audience) && access?.aud === audience &&
    typeof email === "string" && email.toLowerCase() === owner.toLowerCase();
}

export function createHandler({ transport = fetch, clock = () => new Date() } = {}) {
  return async (request, env, ctx) => {
    // ctx.access is supplied by Cloudflare itself. Request headers/cookies alone
    // are not accepted as evidence that this invocation is authenticated.
    let allowed;
    try {
      const access = ctx?.access;
      if (!env.DASHBOARD_ACCESS_AUD || access?.aud !== env.DASHBOARD_ACCESS_AUD || typeof access?.getIdentity !== "function") return fail(403);
      const identity = await access.getIdentity();
      allowed = accessAllowed(env, access, identity?.email);
    } catch { return fail(403); }
    if (!allowed) return fail(403);
    if (request.method !== "GET") return fail(405);
    const url = new URL(request.url);
    if (url.pathname !== "/") return fail(404);
    const view = filter(url, clock());
    if (!view) return fail(400);
    const mode = env.DASHBOARD_MODE;
    try {
      if (mode !== "synthetic" && mode !== "live") return fail(503);
      const data = mode === "live" ? await reports({origin:env.DASHBOARD_REPORT_ORIGIN,token:env.DASHBOARD_REPORT_TOKEN,view,transport,validateDashboard}) : synthetic(view);
      return html(render(view,data,mode));
    } catch { return fail(503); }
  };
}

export default {fetch:createHandler()};
