// Agreement between the canonical structural schema and runtime snapshot admission.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import Ajv from "ajv";
import compiled from "../../services/api/src/validation/dashboard-snapshot.cjs";
import {admitSnapshot} from "../../services/dashboard/snapshot-site/snapshot.mjs";

const NOW = new Date("2026-12-15T08:00:00.000Z");
const schema = JSON.parse(readFileSync(new URL("../../schemas/dashboard-snapshot.v1.schema.json", import.meta.url), "utf8"));
const canonical = new Ajv({strict: true}).compile(schema);
const encode = value => new TextEncoder().encode(JSON.stringify(value));
const baseline = {
  schema_version: 1,
  month: "2026-12",
  captured_at: "2026-12-15T07:45:00.000Z",
  published_at: "2026-12-15T07:49:00.000Z",
  usage: {
    totals: {usage_events: "5", input_tokens: "1200", output_tokens: null},
    rows: [{model: "GPT", usage_events: "5", input_tokens: "1200", output_tokens: null}],
  },
  costs: {
    totals: {unpriced_events: "2"},
    rows: [{model: "GPT", known_amount: "0.005", currency: "USD", priced_events: "3", unpriced_events: "2"}],
  },
};
const change = (modify) => {
  const value = structuredClone(baseline);
  modify(value);
  return value;
};
const cases = [
  ["complete", structuredClone(baseline), true],
  ["entirely empty", change(x => {
    x.usage = {totals: {usage_events: "0", input_tokens: null, output_tokens: null}, rows: []};
    x.costs = {totals: {unpriced_events: "0"}, rows: []};
  }), true],
  ["all five model families", change(x => {
    const models = ["GPT", "Claude", "Gemini", "DeepSeek", "Khác"];
    x.usage = {totals: {usage_events: "5", input_tokens: null, output_tokens: null},
      rows: models.map(model => ({model, usage_events: "1", input_tokens: null, output_tokens: null}))};
    x.costs = {totals: {unpriced_events: "0"},
      rows: models.map(model => ({model, known_amount: "0", currency: "USD", priced_events: "1", unpriced_events: "0"}))};
  }), true],
  ["two currencies for one model", change(x => {
    x.costs.rows.push({model: "GPT", known_amount: "0.5", currency: "EUR", priced_events: "1", unpriced_events: "0"});
  }), true],
  ["unknown cost row", change(x => {
    x.costs = {totals: {unpriced_events: "5"},
      rows: [{model: "GPT", known_amount: null, currency: null, priced_events: "0", unpriced_events: "5"}]};
  }), true],
  ["foreign schema version", change(x => { x.schema_version = 3; }), false],
  ["string schema version", change(x => { x.schema_version = "1"; }), false],
  ["missing schema version", change(x => { delete x.schema_version; }), false],
  ["missing costs", change(x => { delete x.costs; }), false],
  ["missing usage totals", change(x => { delete x.usage.totals; }), false],
  ["missing costs totals", change(x => { delete x.costs.totals; }), false],
  ["missing usage rows", change(x => { delete x.usage.rows; }), false],
  ["extra top-level field", change(x => { x.private = "fixture"; }), false],
  ["extra usage totals field", change(x => { x.usage.totals.private = "fixture"; }), false],
  ["extra usage row field", change(x => { x.usage.rows[0].device_id = "fixture"; }), false],
  ["extra costs totals field", change(x => { x.costs.totals.private = "fixture"; }), false],
  ["extra costs row field", change(x => { x.costs.rows[0].private = "fixture"; }), false],
  ["invalid month 13", change(x => { x.month = "2026-13"; }), false],
  ["non-two-digit month", change(x => { x.month = "2026-1"; }), false],
  ["numeric month", change(x => { x.month = 202612; }), false],
  ["timestamp without milliseconds", change(x => { x.captured_at = "2026-12-15T07:45:00Z"; }), false],
  ["timestamp with trailing newline", change(x => { x.captured_at += "\n"; }), false],
  ["usage rows six", change(x => {
    x.usage.rows = Array.from({length: 6}, () => ({model: "GPT", usage_events: "1", input_tokens: null, output_tokens: null}));
    x.usage.totals = {usage_events: "6", input_tokens: null, output_tokens: null};
  }), false],
  ["costs rows 101", change(x => {
    x.costs.rows = Array.from({length: 101}, (_, i) => ({
      model: "GPT", known_amount: "0.1",
      currency: "A" + String.fromCharCode(65 + Math.floor(i / 26), 65 + (i % 26)),
      priced_events: "1", unpriced_events: "0",
    }));
    x.costs.totals = {unpriced_events: "0"};
  }), false],
  ["raw model identifier", change(x => { x.usage.rows[0].model = "unreviewed-model-id"; }), false],
  ["numeric model", change(x => { x.costs.rows[0].model = 7; }), false],
  ["numeric usage count", change(x => { x.usage.rows[0].usage_events = 5; }), false],
  ["negative usage count", change(x => { x.usage.rows[0].usage_events = "-1"; }), false],
  ["leading-zero usage count", change(x => { x.usage.rows[0].usage_events = "05"; }), false],
  ["25-digit usage count", change(x => { x.usage.rows[0].usage_events = "1".padEnd(25, "0"); }), false],
  ["usage rows not array", change(x => { x.usage.rows = {}; }), false],
  ["usage row not object", change(x => { x.usage.rows = [null]; }), false],
  ["cost amount null with currency", change(x => { x.costs.rows[0].known_amount = null; }), false],
  ["cost currency null with amount", change(x => { x.costs.rows[0].currency = null; }), false],
  ["priced zero with amount", change(x => { x.costs.rows[0].priced_events = "0"; x.costs.rows[0].unpriced_events = "5"; x.costs.totals.unpriced_events = "5"; }), false],
  ["nonzero priced without amount", change(x => {
    x.costs.rows[0].known_amount = null; x.costs.rows[0].currency = null;
  }), false],
  ["lowercase currency", change(x => { x.costs.rows[0].currency = "usd"; }), false],
  ["currency with trailing newline", change(x => { x.costs.rows[0].currency = "USD\n"; }), false],
  ["leading-zero amount", change(x => { x.costs.rows[0].known_amount = "01.25"; }), false],
  ["25-decimal amount", change(x => { x.costs.rows[0].known_amount = "1." + "1".repeat(25); }), false],
  ["numeric amount", change(x => { x.costs.rows[0].known_amount = 0.5; }), false],
  ["top-level null", null, false],
  ["top-level array", [], false],
  ["top-level string", "fixture", false],
];
let count = 0;
for (const [name, payload, expected] of cases) {
  const before = JSON.stringify(payload);
  assert.equal(canonical(payload), expected, `schema: ${name}`);
  assert.equal(compiled(payload), expected, `standalone: ${name}`);
  assert.equal(admitSnapshot(encode(payload), NOW) !== null, expected, `admission: ${name}`);
  assert.equal(JSON.stringify(payload), before, `mutation: ${name}`);
  count++;
}
// Runtime admission remains responsible for non-structural constraints. These
// are accepted by the structural schema but denied by the actual byte/contract
// admission, demonstrating that the schema does not replace those checks.
const semantic = [
  ["non-canonical whitespace", JSON.stringify(baseline, null, 2)],
  ["mismatched usage total", JSON.stringify(change(x => { x.usage.totals.usage_events = "6"; }))],
  ["duplicate model row", JSON.stringify(change(x => {
    x.usage.rows.push(structuredClone(x.usage.rows[0]));
    x.usage.totals.usage_events = "10";
    x.usage.totals.input_tokens = "2400";
  }))],
  ["duplicate model-currency row", JSON.stringify(change(x => {
    x.costs.rows.push(structuredClone(x.costs.rows[0]));
    x.costs.totals.unpriced_events = "4";
  }))],
  ["stale capture", JSON.stringify(change(x => {
    x.captured_at = "2026-12-15T07:00:00.000Z"; x.published_at = "2026-12-15T07:01:00.000Z";
  }))],
  ["wrong month for timestamps", JSON.stringify(change(x => { x.month = "2026-11"; }))],
  ["capture after publication", JSON.stringify(change(x => { x.captured_at = "2026-12-15T07:50:00.000Z"; }))],
  ["publication too slow", JSON.stringify(change(x => { x.published_at = "2026-12-15T07:55:00.001Z"; x.usage.totals.input_tokens = "1200"; }))],
  ["invalid calendar timestamp", JSON.stringify(change(x => { x.captured_at = "2026-02-30T07:45:00.000Z"; }))],
];
let semanticCount = 0;
for (const [name, raw] of semantic) {
  const payload = JSON.parse(raw);
  assert.equal(canonical(payload), true, `semantic schema witness: ${name}`);
  assert.equal(compiled(payload), true, `semantic standalone witness: ${name}`);
  assert.equal(admitSnapshot(new TextEncoder().encode(raw), NOW), null, `semantic admission denial: ${name}`);
  semanticCount++;
}
const extra = change(x => { x.usage.rows[0].device_id = "fixture"; });
const widened = structuredClone(schema);
widened.definitions.usageRow.additionalProperties = true;
assert.equal(new Ajv({strict: true}).compile(widened)(extra), true);
assert.equal(canonical(extra), false);
console.log(`Dashboard snapshot schema: ${count} structural agreement cases; ${semanticCount} runtime-only denials; widened-projection negative control rejected.`);

// v2 retains all structural constraints, but accepts only enumerated names as
// well as legacy families. It has its own schema; v1 standalone stays frozen.
const v2Schema=JSON.parse(readFileSync(new URL('../../schemas/dashboard-snapshot.v2.schema.json',import.meta.url),'utf8'));
const v2Canonical=new Ajv({strict:true}).compile(v2Schema);
const named=change(x=>{x.schema_version=2;x.usage.rows[0].model='gpt-6.2-astra';x.costs.rows[0].model='gpt-6.2-astra';});
const modify2=fn=>{const x=structuredClone(named);fn(x);return x;};
const v2Cases=[
  ['named',named,true,true],
  ['all approved model labels',modify2(x=>{
    const models=v2Schema.definitions.model.enum;
    x.usage={totals:{usage_events:String(models.length),input_tokens:null,output_tokens:null},rows:models.map(model=>({model,usage_events:'1',input_tokens:null,output_tokens:null}))};
    x.costs={totals:{unpriced_events:'0'},rows:models.map(model=>({model,known_amount:'0',currency:'USD',priced_events:'1',unpriced_events:'0'}))};
  }),true,true],
  ['zero rows',modify2(x=>{x.usage={totals:{usage_events:'0',input_tokens:null,output_tokens:null},rows:[]};x.costs={totals:{unpriced_events:'0'},rows:[]};}),true,true],
  ['raw label',modify2(x=>{x.usage.rows[0].model='gpt-6.2-astra-private-fixture';}),false,false],
  ['raw cost label',modify2(x=>{x.costs.rows[0].model='fixture-private';}),false,false],
  ['too many rows',modify2(x=>{x.usage.rows=Array.from({length:18},()=>x.usage.rows[0]);}),false,false],
  ['extra field',modify2(x=>{x.usage.rows[0].project_label='fixture';}),false,false],
  ['count drift',modify2(x=>{x.costs.rows[0].priced_events='4';}),true,false],
  ['label drift',modify2(x=>{x.costs.rows[0].model='Claude';}),true,false],
  ['unknown version',modify2(x=>{x.schema_version=3;}),false,false],
  ['stale',modify2(x=>{x.captured_at='2026-12-15T07:00:00.000Z';x.published_at='2026-12-15T07:01:00.000Z';}),true,false],
];
for(const [name,payload,structure,admission] of v2Cases){
  assert.equal(v2Canonical(payload),structure,`v2 structural ${name}`);
  assert.equal(admitSnapshot(encode(payload),NOW)!==null,admission,`v2 runtime ${name}`);
  assert.equal(canonical(payload),false,`v1 does not accept v2 ${name}`);
  assert.equal(compiled(payload),false,`v1 standalone does not accept v2 ${name}`);
}
assert.equal(v2Canonical(baseline),false,'v2 structural contract does not silently reinterpret v1');
assert.ok(admitSnapshot(encode(baseline),NOW),'new reader still reads the old v1 data');
console.log(`Dashboard snapshot v2 schema: ${v2Cases.length} structural/runtime agreement and intentional runtime-only denial cases; v1 unchanged.`);
