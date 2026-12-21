// Shared by the read-only Worker and the reporting API. The API checks this
// policy itself because a bearer may arrive without going through the Worker.
import { dashboardPage, monthOptions } from "./site/window.mjs";
export { DASHBOARD_MAX_PAGE, DASHBOARD_PAGE_SIZE, dashboardPage, monthOptions } from "./site/window.mjs";

export const DASHBOARD_SCOPE = "dashboard:read";
export const DASHBOARD_TIMEZONE = "Asia/Ho_Chi_Minh";
export const DASHBOARD_PREFIX = "/v1/dashboard/";
export const DASHBOARD_ROUTES = Object.freeze({
  usage: `${DASHBOARD_PREFIX}usage`, costs: `${DASHBOARD_PREFIX}costs`, projects: `${DASHBOARD_PREFIX}projects`,
});

/**
 * @param {string} method
 * @param {URL} url
 * @param {{scopes: string[], device_id: string|null}} key
 * @param {Date} now
 * @returns {{kind:"projects"} | {kind:"usage"|"costs", group:"model"|"project"|"day", from:string, to:string, page:number, metric:"api_equivalent"|"api_estimate"} | null}
 */
export function dashboardReadPolicy(method, url, key, now) {
  // Mixed scopes are a configuration error, not a privilege union.
  if (method !== "GET" || key.device_id !== null ||
      key.scopes.length !== 1 || key.scopes[0] !== DASHBOARD_SCOPE) return null;
  if (url.pathname === DASHBOARD_ROUTES.projects) return url.search ? null : {kind:"projects"};
  const kind = url.pathname === DASHBOARD_ROUTES.usage ? "usage" :
    url.pathname === DASHBOARD_ROUTES.costs ? "costs" : null;
  if (!kind) return null;
  const params = url.searchParams;
  const allowed = ["from", "to", "metric", "group_by", "timezone"];
  if ([...params.keys()].some(k => k !== "page" && !allowed.includes(k)) || params.getAll("page").length > 1 ||
      allowed.some(k => params.getAll(k).length !== 1) ||
      params.get("timezone") !== DASHBOARD_TIMEZONE) return null;
  // Usage has no cost metric. Cost summaries may select the API-equivalent
  // reference or the token-billed API estimate; the two are never combined.
  const metric = params.get("metric");
  const allowedMetric = kind === "costs" ? metric === "api_equivalent" || metric === "api_estimate" :
    metric === "api_equivalent";
  if (!allowedMetric) return null;
  const group = params.get("group_by");
  if (group !== "model" && group !== "project" && group !== "day") return null;
  const window = monthOptions(now).find(w => params.get("from") === w.from && params.get("to") === w.to);
  const page = dashboardPage(params.get("page"));
  return window && page !== null ? {kind,group,from:window.from,to:window.to,page,metric} : null;
}
