// No database binding or browser-side credentials: reuse the read-only report API.
import validateDashboard from "../api/src/validation/dashboard-response.cjs";
import { DASHBOARD_ROUTES, DASHBOARD_TIMEZONE as TIMEZONE, DASHBOARD_PAGE_SIZE } from "./report-policy.mjs";
import { fail, filter, html, render, synthetic } from "./site/view.mjs";
export { monthOptions } from "./report-policy.mjs";
const MAX_BYTES = 1024 * 1024;
const EMAIL = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+$/i;
export function accessAllowed(env, access, email) {
  const owner = env.DASHBOARD_OWNER_EMAIL;
  const audience = env.DASHBOARD_ACCESS_AUD;
  return typeof owner === "string" && EMAIL.test(owner) && typeof audience === "string" &&
    /^[a-f0-9]{64}$/.test(audience) && access?.aud === audience &&
    typeof email === "string" && email.toLowerCase() === owner.toLowerCase();
}

function reportOrigin(value) {
  if (typeof value !== "string") throw Error("report config");
  const url = new URL(value);
  if (url.protocol !== "https:" || url.origin !== value || url.username || url.password) throw Error("report config");
  return url.origin;
}

async function readBoundedJson(response) {
  if (!response.ok || response.redirected || !response.body ||
      response.headers.get("content-type")?.split(";")[0].trim() !== "application/json") throw Error("report status");
  if (Number(response.headers.get("content-length")) > MAX_BYTES) {
    await response.body.cancel();
    throw Error("report size");
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8", {fatal:true});
  let total = 0, body = "";
  try {
    for (;;) {
      const part = await reader.read();
      if (part.done) return JSON.parse(body + decoder.decode());
      total += part.value.byteLength;
      if (total > MAX_BYTES) throw Error("report size");
      body += decoder.decode(part.value,{stream:true});
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
}

async function reports(env, view, transport) {
  const origin = reportOrigin(env.DASHBOARD_REPORT_ORIGIN);
  const token = env.DASHBOARD_REPORT_TOKEN;
  if (typeof token !== "string" || !/^[A-Za-z0-9._~+/=-]{20,256}$/.test(token)) throw Error("report config");
  const signal = AbortSignal.timeout(7000);
  const query = new URLSearchParams({from:view.from,to:view.to,metric:"api_equivalent",group_by:view.group,timezone:TIMEZONE});
  const get = async (path, params = "") => readBoundedJson(await transport(`${origin}${path}${params}`, {
    method:"GET", redirect:"error", headers:{Authorization:`Bearer ${token}`,Accept:"application/json","Cache-Control":"no-store"}, signal,
  }));
  const [usage, costs] = await Promise.all([
    get(DASHBOARD_ROUTES.usage, `?${query}&page=${view.usagePage}`),
    get(DASHBOARD_ROUTES.costs, `?${query}&page=${view.costPage}`),
  ]);
  for (const [result, metric, page] of [[usage,"usage",view.usagePage], [costs,"api_equivalent",view.costPage]]) {
    if (!validateDashboard(result) || result.metric !== metric || result.from !== view.from || result.to !== view.to ||
        result.timezone !== TIMEZONE || result.coverage !== "received_events_only" || result.page !== page ||
        (result.has_more && result.rows.length !== DASHBOARD_PAGE_SIZE)) throw Error("report window");
  }
  return {usage,costs};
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
      const data = mode === "live" ? await reports(env, view, transport) : synthetic(view);
      return html(render(view,data,mode));
    } catch { return fail(503); }
  };
}

export default {fetch:createHandler()};
