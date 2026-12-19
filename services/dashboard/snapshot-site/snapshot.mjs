// Narrow, provider-neutral contract for the one current-month model summary.
import { monthOptions } from "../site/window.mjs";

export const SNAPSHOT_PATH = "/v1/snapshot";
export const MAX_SNAPSHOT_BYTES = 65_536;
export const FRESHNESS_MS = 60 * 60_000;
const MAX_PUBLICATION_MS = 10 * 60_000;
const families = new Set(["GPT","Claude","Gemini","DeepSeek","Khác"]);
const count = x => typeof x === "string" && /^(?:0|[1-9][0-9]{0,23})(?![\s\S])/.test(x);
const tokens = x => x === null || count(x);
const money = x => typeof x === "string" && /^(?:0|[1-9][0-9]{0,29})(?:\.[0-9]{1,24})?(?![\s\S])/.test(x);
const currency = x => typeof x === "string" && /^[A-Z]{3}(?![\s\S])/.test(x);
const epoch = x => {
  if (typeof x !== "string" || !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z(?![\s\S])/.test(x)) return NaN;
  const ms = Date.parse(x);
  return Number.isFinite(ms) && new Date(ms).toISOString() === x ? ms : NaN;
};
const keys = (x, expected) => !!x && typeof x === "object" && !Array.isArray(x) &&
  Object.keys(x).length === expected.length && expected.every(k => Object.hasOwn(x,k));
const unique = (rows,key) => new Set(rows.map(key)).size === rows.length;
const sum = (rows,key) => rows.reduce((n,row) => n + BigInt(row[key]),0n).toString();
const knownSum = (rows,key) => {
  const known = rows.filter(r=>r[key]!==null);
  return known.length ? sum(known,key) : null;
};

export function admitSnapshot(raw, now) {
  try {
    if (!(raw instanceof Uint8Array) || !raw.length || raw.length > MAX_SNAPSHOT_BYTES) return null;
    const serialized=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(raw);
    const x=JSON.parse(serialized);
    if (JSON.stringify(x)!==serialized) return null;
    if (!keys(x,["schema_version","month","captured_at","published_at","usage","costs"]) || x.schema_version!==1) return null;
    const start=epoch(x.captured_at), end=epoch(x.published_at), time=now.getTime();
    if (![start,end,time].every(Number.isFinite) || end<start || end>time ||
        end-start>MAX_PUBLICATION_MS || time-start>=FRESHNESS_MS ||
        ![start,end,time].every(t=>monthOptions(new Date(t))[0].key===x.month)) return null;
    const {usage,costs}=x;
    if (!keys(usage,["totals","rows"]) || !keys(costs,["totals","rows"]) ||
        !keys(usage.totals,["usage_events","input_tokens","output_tokens"]) ||
        !keys(costs.totals,["unpriced_events"]) ||
        !count(usage.totals.usage_events) || !tokens(usage.totals.input_tokens) ||
        !tokens(usage.totals.output_tokens) || !count(costs.totals.unpriced_events) ||
        !Array.isArray(usage.rows) || usage.rows.length>families.size ||
        !Array.isArray(costs.rows) || costs.rows.length>100) return null;
    if (!usage.rows.every(r=>keys(r,["model","usage_events","input_tokens","output_tokens"]) &&
          families.has(r.model) && count(r.usage_events) && tokens(r.input_tokens) && tokens(r.output_tokens)) ||
        !costs.rows.every(r=>keys(r,["model","known_amount","currency","priced_events","unpriced_events"]) &&
          families.has(r.model) && count(r.priced_events) && count(r.unpriced_events) &&
          (r.known_amount===null && r.currency===null && r.priced_events==="0" ||
           money(r.known_amount) && currency(r.currency) && r.priced_events!=="0")) ||
        !unique(usage.rows,r=>r.model) || !unique(costs.rows,r=>r.model+":"+r.currency) ||
        usage.totals.usage_events!==sum(usage.rows,"usage_events") ||
        usage.totals.input_tokens!==knownSum(usage.rows,"input_tokens") ||
        usage.totals.output_tokens!==knownSum(usage.rows,"output_tokens") ||
        costs.totals.unpriced_events!==sum(costs.rows,"unpriced_events")) return null;
    const toReport = ({totals,rows}) => ({totals,page:1,has_more:false,
      rows:rows.map(({model,...fields})=>({group_key:model,...fields}))});
    return {month:x.month,capturedAt:x.captured_at,data:{usage:toReport(usage),costs:toReport(costs)}};
  } catch { return null; }
}
