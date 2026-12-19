// Shared read-only report reader. Only the two documented dashboard routes are called.
import { DASHBOARD_ROUTES, DASHBOARD_TIMEZONE as TIMEZONE, DASHBOARD_PAGE_SIZE } from "./report-policy.mjs";

const MAX_BYTES = 1024 * 1024;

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

export async function reports({origin: originValue, token, view, transport, validateDashboard}) {
  const origin = reportOrigin(originValue);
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
