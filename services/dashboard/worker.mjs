// No database binding or browser-side credentials: reuse the read-only report API.
import validateDashboard from "../api/src/validation/dashboard-response.cjs";
import { DASHBOARD_ROUTES, DASHBOARD_TIMEZONE as TIMEZONE, DASHBOARD_MAX_PAGE, DASHBOARD_PAGE_SIZE, dashboardPage, monthOptions } from "./report-policy.mjs";
export { monthOptions } from "./report-policy.mjs";
const GROUPS = { model: "Model", project: "Dự án", day: "Ngày" };
const UNKNOWN = "Chưa biết";
const MAX_BYTES = 1024 * 1024;
const EMAIL = /^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9.-]+$/i;
const COUNT = /^\d{1,24}$/;
const AMOUNT = /^\d{1,30}(?:\.\d{1,24})?$/;
const CURRENCY = /^[A-Z]{3}$/;

const CSS = `
:root{color-scheme:dark;--bg:#0d151b;--panel:#152229;--border:#2c424b;--text:#eff6f5;--muted:#a9c1c3;--mint:#a3efcf}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:16px/1.55 system-ui,sans-serif}
main{max-width:72rem;margin:auto;padding:clamp(1rem,4vw,2.5rem)}header{position:relative;padding:clamp(1.25rem,4vw,2.6rem);border:1px solid var(--border);border-radius:1.35rem;background:linear-gradient(125deg,#1b343b,#14252e)}
.kicker{color:var(--mint);letter-spacing:.13em;font:700 .76rem/1.5 system-ui}.badge{display:inline-block;color:var(--mint);padding:.2rem .65rem;border-radius:1rem;border:1px solid #51776b;font-size:.78rem}
h1{font-size:clamp(1.75rem,5vw,3.2rem);line-height:1.12;margin:.4rem 0 .7rem;letter-spacing:-.035em}h2{font-size:1.2rem;margin:0 0 .35rem}
p{margin:.3rem 0 .7rem}.muted,dt,footer{color:var(--muted)}.controls{display:flex;align-items:end;flex-wrap:wrap;gap:.7rem 1.25rem;margin:1.1rem 0}
nav{display:flex;flex-wrap:wrap;gap:.4rem}nav a,button,select{font:inherit;min-height:2.75rem;padding:.45rem .78rem;border:1px solid var(--border);border-radius:.65rem;background:var(--panel);color:var(--text)}
nav a{text-decoration:none;display:inline-flex;align-items:center}nav a[aria-current]{background:var(--mint);color:#102723;font-weight:700}
form{display:flex;flex-wrap:wrap;align-items:end;gap:.4rem}label{display:grid;gap:.2rem;color:var(--muted);font-size:.82rem}button{cursor:pointer;color:var(--mint)}
:focus-visible{outline:3px solid var(--mint);outline-offset:3px}.cards{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem;margin:.75rem 0 1rem}
.card,section{border:1px solid var(--border);border-radius:1rem;background:var(--panel);padding:1rem}.card small{display:block;color:var(--muted)}
.card strong{display:block;font-size:clamp(1rem,3.6vw,1.6rem);overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
section{margin:0 0 1rem}dl{margin:0}.row{display:grid;grid-template-columns:minmax(7rem,1.2fr) minmax(0,3fr);gap:.7rem;padding:.65rem 0;border-top:1px solid var(--border)}
.row dl{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.5rem}.row dt{font-size:.78rem}.row dd{margin:0;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}.row h3{font-size:.95rem;margin:0;overflow-wrap:anywhere}
@media(max-width:40rem){.row{grid-template-columns:1fr}.controls{align-items:start;flex-direction:column}.card,section{padding:.78rem}}
`;
const HEADERS = {
  "content-type": "text/html; charset=utf-8",
  "cache-control": "private, no-store",
  "referrer-policy": "no-referrer",
  "x-content-type-options": "nosniff",
  "x-frame-options": "DENY",
  "x-robots-tag": "noindex, nofollow",
  "content-security-policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
};
const html = (body, status = 200) => new Response(body, {status, headers: HEADERS});
const fail = status => html({
  400: "Bộ lọc không hợp lệ.", 403: "Bản web riêng tư. Vui lòng đăng nhập bằng tài khoản được phép.",
  404: "Không tìm thấy trang.", 405: "Phương thức không được hỗ trợ.", 503: "Chưa đọc được báo cáo. Thử lại sau.",
}[status], status);
const esc = x => String(x).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const label = x => typeof x === "string" && x ? esc(x.slice(0, 160)) : UNKNOWN;
const number = x => typeof x === "string" && COUNT.test(x) ? x.replace(/\B(?=(\d{3})+(?!\d))/g, ",") : UNKNOWN;
const money = (x, c) => typeof x === "string" && AMOUNT.test(x) && typeof c === "string" && CURRENCY.test(c) ? `${x} ${c}` : UNKNOWN;

export function accessAllowed(env, access, email) {
  const owner = env.DASHBOARD_OWNER_EMAIL;
  const audience = env.DASHBOARD_ACCESS_AUD;
  return typeof owner === "string" && EMAIL.test(owner) && typeof audience === "string" &&
    /^[a-f0-9]{64}$/.test(audience) && access?.aud === audience &&
    typeof email === "string" && email.toLowerCase() === owner.toLowerCase();
}

function filter(url, now) {
  const q = url.searchParams;
  if ([...q.keys()].some(k => !["group","month","usage_page","cost_page"].includes(k) || q.getAll(k).length !== 1)) return null;
  const group = q.get("group") ?? "model";
  const months = monthOptions(now);
  const month = q.get("month") ?? months[0].key;
  const window = months.find(m => m.key === month);
  const usagePage = dashboardPage(q.get("usage_page"));
  const costPage = dashboardPage(q.get("cost_page"));
  return Object.hasOwn(GROUPS, group) && window && usagePage !== null && costPage !== null ?
    {group, months, ...window, usagePage, costPage} : null;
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

function synthetic(view) {
  const names = {model:["Model A","Model B"],project:["demo-ui","demo-api"],day:[`${view.key}-03`,`${view.key}-04`]}[view.group];
  const extra = view.group === "day" ? 0 : DASHBOARD_PAGE_SIZE-1;
  const titles = [...names,...Array.from({length:extra},(_,i)=>`Fixture ${i+1}`)];
  const page = (rows,n,totals) => ({
    page:n, totals, has_more:rows.length>n*DASHBOARD_PAGE_SIZE,
    rows:rows.slice((n-1)*DASHBOARD_PAGE_SIZE,n*DASHBOARD_PAGE_SIZE),
  });
  return {
    usage:page(titles.map((name,i)=>({
      group_key:name, project_label:name,
      usage_events:i===0?"124":i===1?"46":"1",
      input_tokens:i===0?"326500":i===1?"96480":null,output_tokens:i===0?"43870":null,
    })),view.usagePage,{usage_events:String(170+extra),input_tokens:"422980",output_tokens:"43870"}),
    costs:page(titles.map((name,i)=>({
      group_key:name,project_label:name,known_amount:i===0?"3.4605":null,currency:i===0?"USD":null,
      priced_events:i===0?"120":"0",unpriced_events:i===0?"4":i===1?"46":"1",
    })),view.costPage,{unpriced_events:String(50+extra)}),
  };
}

const cell = (name, value) => `<div><dt>${name}</dt><dd>${value}</dd></div>`;
function render(view,data,mode) {
  const links = Object.entries(GROUPS).map(([k,name]) => `<a href="?group=${k}&amp;month=${view.key}"${k===view.group?' aria-current="page"':""}>${name}</a>`).join("");
  const options = view.months.map(m=>`<option${m.key===view.key?" selected":""}>${m.key}</option>`).join("");
  const name = r => label(view.group==="project"?r.project_label:r.group_key);
  const item = (r, cells) => `<article class="row"><h3>${name(r)}</h3><dl>${cells.join("")}</dl></article>`;
  const content = (records, dataPage, section) => {
    const href = n => {
      const qs = new URLSearchParams({group:view.group,month:view.key});
      const usage = section === "usage" ? n : view.usagePage;
      const cost = section === "cost" ? n : view.costPage;
      if (usage !== 1) qs.set("usage_page",String(usage));
      if (cost !== 1) qs.set("cost_page",String(cost));
      return "?" + esc(qs.toString()) + "#" + section;
    };
    const {page,has_more} = dataPage;
    const rows = records.length ? records.join("") : page === 1 ?
      '<p class="muted">Không có dữ liệu trong khoảng này.</p>' : '<p class="muted">Trang này không còn dữ liệu.</p>';
    return rows + (page===1 && !has_more ? "" :
      `<nav aria-label="${section==="usage"?"Trang sử dụng":"Trang chi phí"}"><span>Trang ${page}</span>${
        page>2?`<a href="${href(1)}">Trang đầu</a>`:""}${
        page>1?`<a rel="prev" href="${href(page-1)}">Trang trước</a>`:""}${
        has_more && page<DASHBOARD_MAX_PAGE?`<a rel="next" href="${href(page+1)}">Trang sau</a>`:""}</nav>`);
  };
  const card = (title,value) => `<div class="card"><small>${title}</small><strong>${value}</strong></div>`;
  return `<!doctype html><html lang="vi"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Agent Ops | Báo cáo riêng tư</title><style>${CSS}</style></head><body><main>
<header><div class="kicker">AGENT OPS / BÁO CÁO RIÊNG TƯ</div><h1>Agent của cậu dùng bao nhiêu?</h1><span class="badge">${mode==="synthetic"?"Dữ liệu giả lập":"Báo cáo đã nhận"}</span><p class="muted">Tháng ${view.key} · Giờ Việt Nam · Chỉ đọc</p></header>
<div class="controls"><nav aria-label="Phân nhóm">${links}</nav><form method="get" action="/"><input type="hidden" name="group" value="${view.group}"><label>Tháng<select name="month">${options}</select></label><button type="submit">Xem báo cáo</button></form></div>
<div class="cards">${card("Lượt đã nhận",number(data.usage.totals.usage_events))}${card("Token vào đã biết",number(data.usage.totals.input_tokens))}${card("Token ra đã biết",number(data.usage.totals.output_tokens))}${card("Lượt chưa có giá",number(data.costs.totals.unpriced_events))}</div>
<section aria-labelledby="usage"><h2 id="usage">Lượt dùng và token</h2><p class="muted">Tổng phía trên tính cả tháng. Chi tiết hiển thị theo từng trang.</p>${content(data.usage.rows.map(r=>item(r,[cell("Lượt dùng",number(r.usage_events)),cell("Token vào",number(r.input_tokens)),cell("Token ra",number(r.output_tokens)) ])),data.usage,"usage")}</section>
<section aria-labelledby="cost"><h2 id="cost">Chi phí API quy đổi</h2><p class="muted">Ước tính tham chiếu, không phải số tiền subscription thực trả.</p>${content(data.costs.rows.map(r=>item(r,[cell("Phần đã có giá",money(r.known_amount,r.currency)),cell("Lượt có giá",number(r.priced_events)),cell("Lượt chưa có giá",number(r.unpriced_events)) ])),data.costs,"cost")}</section>
<footer>Tải lại trang để đọc báo cáo mới. Không tự tải lại.</footer></main></body></html>`;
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
