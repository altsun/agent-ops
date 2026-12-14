// Shared by the read-only Worker and the reporting API. The API checks this
// policy itself because a bearer may arrive without going through the Worker.
export const DASHBOARD_PAGE_SIZE = 100;
// A canonical positive decimal keeps the largest PostgreSQL offset within JS's
// exact integer range. It is a ceiling on syntax, not a maximum group count.
export const DASHBOARD_MAX_PAGE = 9_999_999_999;
export function dashboardPage(value) {
  if (value === null) return 1;
  return /^[1-9][0-9]{0,9}(?![\s\S])/.test(value) ? Number(value) : null;
}

export const DASHBOARD_SCOPE = "dashboard:read";
export const DASHBOARD_TIMEZONE = "Asia/Ho_Chi_Minh";
export const DASHBOARD_PREFIX = "/v1/dashboard/";
export const DASHBOARD_ROUTES = Object.freeze({
  usage: `${DASHBOARD_PREFIX}usage`, costs: `${DASHBOARD_PREFIX}costs`, projects: `${DASHBOARD_PREFIX}projects`,
});

export function monthOptions(now) {
  // Vietnam's civil month starts at 00:00 UTC+07:00, not at 00:00 UTC.
  const local = new Date(now.getTime() + 7 * 3600_000);
  const month = (delta) => new Date(Date.UTC(local.getUTCFullYear(), local.getUTCMonth() + delta, 1)).toISOString().slice(0,7);
  const edge = key => new Date(`${key}-01T00:00:00+07:00`).toISOString();
  return [0,-1,-2].map(delta => ({key:month(delta),from:edge(month(delta)),to:edge(month(delta+1))}));
}

/**
 * @param {string} method
 * @param {URL} url
 * @param {{scopes: string[], device_id: string|null}} key
 * @param {Date} now
 * @returns {{kind:"projects"} | {kind:"usage"|"costs", group:"model"|"project"|"day", from:string, to:string, page:number} | null}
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
      params.get("metric") !== "api_equivalent" || params.get("timezone") !== DASHBOARD_TIMEZONE) return null;
  const group = params.get("group_by");
  if (group !== "model" && group !== "project" && group !== "day") return null;
  const window = monthOptions(now).find(w => params.get("from") === w.from && params.get("to") === w.to);
  const page = dashboardPage(params.get("page"));
  return window && page !== null ? {kind,group,from:window.from,to:window.to,page} : null;
}
