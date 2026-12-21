import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import Ajv from "ajv";
import compiled from "../../services/api/src/validation/dashboard-response.cjs";
import {fakeReport} from "./fixtures.mjs";

const schema=JSON.parse(readFileSync(new URL("../../schemas/dashboard-response.v1.schema.json",import.meta.url),"utf8"));
const canonical=new Ajv({strict:true}).compile(schema);
const from="2026-11-30T17:00:00.000Z", to="2026-12-31T17:00:00.000Z";
const q=new URLSearchParams({from,to,timezone:"Asia/Ho_Chi_Minh"});
const fixtures=await Promise.all(["usage","costs","projects"].map(async kind =>
  [kind, await fakeReport(`https://fixture.invalid/v1/dashboard/${kind}?${q}`).json()]));
const variants=[
  ["as-is", p=>p,true],
  ["unknown field in envelope",p=>({...p,administrative:"unused"}),false],
  ["unknown field in row",p=>({...p,rows:[{...p.rows[0],telemetry:"unused"}]}),false],
  ["missing version",p=>{delete p.schema_version;return p;},false],
  ["foreign version",p=>({...p,schema_version:2}),false],
  ["empty report",p=>({...p,rows:[]}),true],
  ["max row ceiling",p=>({...p,rows:Array.from({length:p.limit??100},()=>p.rows[0])}),true],
  ["above row ceiling",p=>({...p,rows:Array.from({length:(p.limit??100)+1},()=>p.rows[0])}),false],
  ["row not object",p=>({...p,rows:[null]}),false],
];
let count=0;
for(const [kind,payload] of fixtures) {
  const mutations=variants.concat(kind==="projects"?[
    ["invalid project ID",p=>({...p,rows:[{...p.rows[0],id:"not-a-uuid"}]}),false],
    ["empty slug",p=>({...p,rows:[{...p.rows[0],slug:""}]}),false],
  ]:kind==="usage"?[
    ["missing month total",p=>{delete p.totals;return p;},false],
    ["invalid page",p=>({...p,page:0}),false],
    ["unknown input",p=>({...p,rows:[{...p.rows[0],input_tokens:null}]}),true],
    ["numeric input instead of exact string",p=>({...p,rows:[{...p.rows[0],input_tokens:32}]}),false],
    ["cost metric with usage rows",p=>({...p,metric:"api_equivalent"}),false],
    ["cost estimate metric with usage rows",p=>({...p,metric:"api_estimate"}),false],
  ]:[
    ["unknown amount and currency",p=>({...p,rows:[{...p.rows[0],known_amount:null,currency:null}]}),true],
    ["float amount",p=>({...p,rows:[{...p.rows[0],known_amount:0.1}]}),false],
    ["usage metric with cost rows",p=>({...p,metric:"usage"}),false],
    ["API estimate cost metric",p=>({...p,metric:"api_estimate"}),true],
    ["unknown cost metric",p=>({...p,metric:"actual"}),false],
  ]);
  for (const [name,make,expected] of mutations) {
    const p=make(structuredClone(payload));
    const before=JSON.stringify(p);
    assert.equal(canonical(p),expected,`${kind}: ${name}`);
    assert.equal(compiled(p),expected,`${kind} standalone: ${name}`);
    assert.equal(JSON.stringify(p),before);
    count++;
  }
}
// Independent witness rejects schema changes that would let an internal field through.
const mutant=structuredClone(schema);
mutant.definitions.usage.properties.rows.items.additionalProperties=true;
const exposed={...fixtures[0][1],rows:[{...fixtures[0][1].rows[0],telemetry:"unused"}]};
assert.equal(new Ajv({strict:true}).compile(mutant)(exposed),true);
assert.equal(compiled(exposed),false);
console.log(`Dashboard wire contract: ${count} cases, one widened-projection negative control, schema and Worker validator agree.`);
