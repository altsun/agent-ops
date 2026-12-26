// L3: bounded exact model disclosure and aggregation, using synthetic inputs only.
import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash,timingSafeEqual} from 'node:crypto';
import {projectSnapshot} from '../../services/dashboard/local-snapshot/project.mjs';
import {admitSnapshot,APPROVED_MODEL_IDS} from '../../services/dashboard/snapshot-site/snapshot.mjs';
import {publisherArgs,publishOnce} from '../../services/dashboard/local-snapshot/publish.mjs';
import {serveSnapshot} from '../../services/dashboard/snapshot-store/worker.mjs';
import {stage} from '../../services/dashboard/snapshot-site/stage.mjs';
const read=path=>JSON.parse(readFileSync(new URL(path,import.meta.url),'utf8'));
// Independent source of the permitted names: immutable reviewed repository pricing
// catalogs, NOT the production allowlist. No claim about provider execution identity.
const catalog=[...new Set([
  ...['2026-11-08','2026-11-20','2026-12-14'].flatMap(d=>{
    const x=read(`../../config/pricing.openai.${d}.json`);
    // Catalog names are enumerated independently of projection code.
    return Object.values(x).filter(Array.isArray).flat().map(r=>r.model_id).filter(Boolean);
  }),
  ...Object.values(read('../../config/pricing.deepseek.prototype.2026-12-05.json')).filter(Array.isArray).flat().flatMap(r=>r.models??[]),
])].sort();
assert.equal(catalog.length,12,'catalog identity census');
assert.deepEqual([...APPROVED_MODEL_IDS].sort(),catalog);
const legacy=['GPT','Claude','Gemini','DeepSeek','Khác'];
const schema1=read('../../schemas/dashboard-snapshot.v1.schema.json');
const schema2=read('../../schemas/dashboard-snapshot.v2.schema.json');
assert.equal(schema1.properties.schema_version.const,1);
assert.equal(schema2.properties.schema_version.const,2);
assert.deepEqual(schema1.definitions.model.enum,legacy);
assert.deepEqual([...schema2.definitions.model.enum].sort(),[...legacy,...catalog].sort());
assert.equal(schema2.definitions.usage.properties.rows.maxItems,17);
const NOW=new Date('2026-12-15T08:00:00.000Z'), CAP='2026-12-15T07:55:00.000Z';
const bytes=x=>new TextEncoder().encode(JSON.stringify(x));
const publish=x=>({...x,published_at:NOW.toISOString()});
// Literal expected fallback for every negative class; near matches may never
// become a published exact name. The columns encode raw, v1, and v2 output.
const rows=[...catalog.map(id=>[id,id.startsWith('deepseek')?'DeepSeek':'GPT',id]),
  ['GPT','GPT','GPT'], ['gpt-6.2-astra-private-fixture','GPT','GPT'],
  ['GPT-6.2-ASTRA','GPT','GPT'], ['gpt-6.2-astra\n','GPT','GPT'],
  ['deepseek-v4-pro-private-fixture','DeepSeek','DeepSeek'],
  ['Claude.private-fixture','Claude','Claude'], ['Gemini.private-fixture','Gemini','Gemini'],
  ['fixture/opaque-private-label','Khác','Khác'], ['gpt6.2-astra','Khác','Khác'],
  [null,'Khác','Khác'], ['gpt\n','Khác','Khác'], ['','Khác','Khác']];
function makeInput(entries,currencySplit,unknown){
  const u=entries.map(([key],i)=>({group_key:key,project_label:null,usage_events:'2',
    input_tokens:unknown&&i===0?null:'90071992547409931',output_tokens:null}));
  const c=entries.flatMap(([key],i)=>[
    {group_key:key,project_label:null,currency:currencySplit&&i===1?'EUR':'USD',known_amount:'0.000000000000000000000001',priced_events:'1',unpriced_events:'0'},
    {group_key:key,project_label:null,currency:null,known_amount:null,priced_events:'0',unpriced_events:'1'},
  ]);
  const known=u.filter(r=>r.input_tokens!==null).length;
  return [{page:1,has_more:false,rows:u,totals:{usage_events:String(entries.length*2),input_tokens:known?String(BigInt(known)*90071992547409931n):null,output_tokens:null}},
    {page:1,has_more:false,rows:c,totals:{unpriced_events:String(entries.length)}}];
}
function oracle(entries,named,currencySplit,unknown){
  // Count indices by their predeclared expected label; dollars are an integer
  // number of 10^-24 units. Derive totals via closed counting formulas, not
  // the source mapper or its aggregation helpers.
  const labels=[...new Set(entries.map(r=>r[named?2:1]))];
  const usage=labels.map(model=>{
    const indices=entries.flatMap((r,i)=>r[named?2:1]===model?[i]:[]);
    const know=indices.filter(i=>!(unknown&&i===0)).length;
    return {model,usage_events:String(indices.length*2),input_tokens:know?String(BigInt(know)*90071992547409931n):null,output_tokens:null};
  });
  const costs=labels.flatMap(model=>{
    const indices=entries.flatMap((r,i)=>r[named?2:1]===model?[i]:[]);
    const result=[];
    for(const currency of ['USD','EUR']){
      const n=indices.filter(i=>(currencySplit&&i===1?'EUR':'USD')===currency).length;
      if(n)result.push({model,currency,known_amount:'0.'+'0'.repeat(23)+n,priced_events:String(n),unpriced_events:'0'});
    }
    result.push({model,currency:null,known_amount:null,priced_events:'0',unpriced_events:String(indices.length)});
    return result;
  });
  const sorted=x=>x.toSorted((a,b)=>JSON.stringify([a.model,a.currency]).localeCompare(JSON.stringify([b.model,b.currency])));
  return {usage:sorted(usage),costs:sorted(costs)};
}
const sorted=x=>x.toSorted((a,b)=>JSON.stringify([a.model,a.currency]).localeCompare(JSON.stringify([b.model,b.currency])));
let worlds=0, namedWitness=0, fallbackWitness=0;
for(let i=0;i<rows.length;i++)for(let j=i;j<rows.length;j++)
for(const named of [false,true])for(const split of [false,true])for(const unknown of [false,true]){
  const entries=i===j?[rows[i]]:[rows[i],rows[j]];
  const [u,c]=makeInput(entries,split,unknown);
  const x=projectSnapshot('2026-12',CAP,u,c,named), expected=oracle(entries,named,split,unknown);
  assert.equal(x.schema_version,named?2:1);
  assert.deepEqual(sorted(x.usage.rows),expected.usage);
  assert.deepEqual(sorted(x.costs.rows),expected.costs);
  assert.deepEqual(x.usage.totals,u.totals);assert.deepEqual(x.costs.totals,c.totals);
  assert.ok(admitSnapshot(bytes(publish(x)),NOW),'valid projected world');
  for(const row of [...x.usage.rows,...x.costs.rows]) assert.ok((named?[...legacy,...catalog]:legacy).includes(row.model));
  namedWitness+=Number(named&&x.usage.rows.some(r=>catalog.includes(r.model)));
  fallbackWitness+=Number(named&&x.usage.rows.some(r=>legacy.includes(r.model)));
  worlds++;
}
assert.ok(namedWitness&&fallbackWitness);
const selected=[rows.find(r=>r[0]==='gpt-6.2-astra'),rows.find(r=>r[0]==='gpt-6.2-astra-private-fixture')];
const [u,c]=makeInput(selected,false,false);
const v1=publish(projectSnapshot('2026-12',CAP,u,c)), v2=publish(projectSnapshot('2026-12',CAP,u,c,true));
assert.equal(v1.schema_version,1);assert.equal(v1.usage.rows.length,1);assert.equal(v2.usage.rows.length,2);
assert.doesNotMatch(JSON.stringify(v2),/private-fixture|group_key|project_label/);
const change=(obj,fn)=>{const x=structuredClone(obj);fn(x);return x;};
const denied=[
  ['v1 with named fields',change(v2,x=>x.schema_version=1)],
  ['future version',change(v2,x=>x.schema_version=3)],
  ['raw usage label',change(v2,x=>x.usage.rows[0].model='gpt-6.2-astra-private-fixture')],
  ['raw cost label',change(v2,x=>x.costs.rows[0].model='fixture/opaque-private-label')],
  ['cross-label count drift',change(v2,x=>{x.costs.rows[0].priced_events='2';})],
  ['different cost label',change(v2,x=>x.costs.rows[0].model='Gemini')],
  ['extra identity',change(v2,x=>x.usage.rows[0].project_id='fixture')],
  ['noncanonical timestamp',change(v2,x=>x.captured_at='2026-12-15T07:45:00Z')],
  ['stale',change(v2,x=>{x.captured_at='2026-12-15T07:00:00.000Z';x.published_at='2026-12-15T07:01:00.000Z';})],
];
for(const [name,x] of denied)assert.equal(admitSnapshot(bytes(x),NOW),null,name);
// A structural v2 schema is intentionally independent of runtime freshness and
// cross-label accounting. The new schema is not substituted for legacy v1.
const source=readFileSync(new URL('../../services/dashboard/snapshot-site/snapshot.mjs',import.meta.url),'utf8');
const project=readFileSync(new URL('../../services/dashboard/local-snapshot/project.mjs',import.meta.url),'utf8');
const importSource=(src,url,rel)=>import('data:text/javascript;base64,'+Buffer.from(src.replace(rel,new URL(rel,url).href)).toString('base64'));
let killed=0;
for(const [from,to,index] of [
 ['x.schema_version===1?familyLabels:[...APPROVED_MODEL_IDS,...familyLabels]','[...APPROVED_MODEL_IDS,...familyLabels]',0],
 ['families.has(r.model) && count(r.usage_events)','count(r.usage_events)',2],
 ['if (byModel.size!==usage.rows.length || usage.rows.some(r=>byModel.get(r.model)!==BigInt(r.usage_events))) return null;','',4],
]){
  const candidate=source.replace(from,to);assert.notEqual(candidate,source);
  const mutant=await importSource(candidate,new URL('../../services/dashboard/snapshot-site/snapshot.mjs',import.meta.url),'../site/window.mjs');
  // For raw usage label, the count/link guard also rejects. Widen all model
  // membership and change both labels to exercise disclosure without drift.
  if(index===2){
    const raw=change(v2,x=>{const label=x.usage.rows[0].model;x.usage.rows[0].model='fixture/opaque-private-label';for(const r of x.costs.rows)if(r.model===label)r.model='fixture/opaque-private-label';});
    const widened=candidate.replace('families.has(r.model) && count(r.priced_events)','count(r.priced_events)');
    assert.notEqual(widened,candidate);const both=await importSource(widened,new URL('../../services/dashboard/snapshot-site/snapshot.mjs',import.meta.url),'../site/window.mjs');
    assert.equal(admitSnapshot(bytes(raw),NOW),null);assert.ok(both.admitSnapshot(bytes(raw),NOW));
  }else assert.ok(mutant.admitSnapshot(bytes(denied[index][1]),NOW));
  killed++;
}
const leaking=project.replace('modelNames&&APPROVED_MODEL_IDS.includes(label)?label:modelFamily(label)','modelNames?label:modelFamily(label)');assert.notEqual(leaking,project);
const leak=await importSource(leaking,new URL('../../services/dashboard/local-snapshot/project.mjs',import.meta.url),'../snapshot-site/snapshot.mjs');
assert.match(JSON.stringify(leak.projectSnapshot('2026-12',CAP,u,c,true)),/private-fixture/);killed++;
const defaultChanged=project.replace('costs,modelNames=false)','costs,modelNames=true)');assert.notEqual(defaultChanged,project);
const def=await importSource(defaultChanged,new URL('../../services/dashboard/local-snapshot/project.mjs',import.meta.url),'../snapshot-site/snapshot.mjs');assert.equal(def.projectSnapshot('2026-12',CAP,u,c).schema_version,2);killed++;
// Opt-in switch and full synthetic sender → actual Worker → Vercel view; no
// network or credentials, a single in-memory object key, rollback to v1.
assert.deepEqual(publisherArgs(['--dry-run-source','--model-names','--isolated-source']),{dryRun:true,hostname:null,isolatedSource:true,modelNames:true});
assert.equal(publisherArgs(['--dry-run-source','--model-names','--model-names']),null);
const host='snapshot.fixture.example',endpoint=`https://${host}/v1/snapshot`;
const readToken=Buffer.alloc(32,7).toString('base64url'),writeToken=Buffer.alloc(32,8).toString('base64url'),sourceToken=Buffer.alloc(32,9).toString('base64url');
const digest=b=>createHash('sha256').update(b).digest();let persisted=null, writes=0;
const env={SNAPSHOT_HOST:host,SNAPSHOT_READ_TOKEN_SHA256:digest(readToken).toString('hex'),SNAPSHOT_WRITE_TOKEN_SHA256:digest(writeToken).toString('hex'),SNAPSHOT:{async get(){return persisted?new Response(persisted).body:null;},async put(key,payload){assert.equal(key,'snapshot-v1');persisted=payload;writes++;}}};
const context={now:()=>NOW,digest,sameBytes:timingSafeEqual};
const ctx={schema_version:1,from:'2026-11-30T17:00:00.000Z',to:'2026-12-31T17:00:00.000Z',timezone:'Asia/Ho_Chi_Minh',coverage:'received_events_only'};
const transport=async(url,init)=>{
  let res;
  if(url===endpoint)res=await serveSnapshot(new Request(url,init),env,context);
  else {
    assert.equal(init.method,'GET');assert.equal(init.headers.Authorization,'Bearer '+sourceToken);
    const parsed=new URL(url);assert.equal(parsed.origin,'http://127.0.0.1:8787');
    const usage=parsed.pathname==='/v1/dashboard/usage';assert.ok(usage||parsed.pathname==='/v1/dashboard/costs');
    res=new Response(JSON.stringify({...ctx,...(usage?u:c),metric:usage?'usage':'api_estimate'}),{headers:{'content-type':'application/json','cache-control':'private, no-store'}});
  }
  Object.defineProperty(res,'url',{value:url});return res;
};
const ambient=globalThis.fetch;globalThis.fetch=()=>{throw Error('unexpected ambient network');};
const scratch=mkdtempSync(join(tmpdir(),'agentops-model-names-'));
let seamDenials=0;
try{
  const staged=join(scratch,'site');stage(staged);
  const {createWebHandler}=await import(pathToFileURL(join(staged,'snapshot-site/vercel.mjs')));
  const handler=createWebHandler({clock:()=>NOW,transport,env:{AGENT_OPS_VERCEL_SNAPSHOT_MODE:'snapshot',AGENT_OPS_VERCEL_SNAPSHOT_HOST:host,AGENT_OPS_VERCEL_SNAPSHOT_URL:endpoint,AGENT_OPS_VERCEL_SNAPSHOT_READ_TOKEN:readToken}});
  for(const modelNames of [true,false]){
    const out=await publishOnce({hostname:host,dryRun:false,modelNames,transport,now:()=>NOW,acquire:async()=>async()=>{},vault:async key=>key==='dashboard:snapshot-publisher'?sourceToken:writeToken});
    assert.deepEqual(out,{status:'published'});assert.ok(persisted);
    const obj=JSON.parse(new TextDecoder().decode(persisted));assert.equal(obj.schema_version,modelNames?2:1);
    const res=await handler(new Request('https://dashboard.fixture.example/'));assert.equal(res.status,200);assert.equal(res.headers.get('cache-control'),'private, no-store');
    const html=await res.text();assert.doesNotMatch(html,/private-fixture/);
    if(modelNames){assert.match(html,/<h3>gpt-6\.2-astra<\/h3>/);assert.match(html,/Tên model được báo cáo/);}else{assert.doesNotMatch(html,/<h3>gpt-6\.2-astra<\/h3>/);assert.match(html,/<h3>GPT<\/h3>/);}
  }
  assert.equal(writes,2);
  // New version must not weaken the real Worker role or storage validation.
  for(const [method,token,body,expected] of [
    ['PUT',readToken,bytes(v2),401], ['GET',writeToken,undefined,401],
    ['PUT',writeToken,bytes(denied[2][1]),422],
  ]){
    const response=await serveSnapshot(new Request(endpoint,{method,headers:{authorization:'Bearer '+token,'content-type':'application/json'},body}),env,context);
    assert.equal(response.status,expected);assert.equal(writes,2);seamDenials++;
  }
  assert.equal(JSON.parse(new TextDecoder().decode(persisted)).schema_version,1,'last safe rollback bytes preserved');
  // A corrupt or stale v2 object must stay unavailable, not become demo data.
  persisted=bytes(denied[2][1]);
  const invalid=await handler(new Request('https://dashboard.fixture.example/'));
  assert.equal(invalid.status,503);assert.doesNotMatch(await invalid.text(),/Dữ liệu giả lập|Bản tổng hợp gần nhất/);seamDenials++;
}finally{globalThis.fetch=ambient;rmSync(scratch,{recursive:true,force:true});}
console.log(JSON.stringify({worlds,namedWitness,fallbackWitness,denials:denied.length,killed,seamDenials,realSeam:'staged v2/rollback v1 PASS',limits:'Bounded synthetic source, actual implementation and in-memory transport only; no hosted deployment or model execution identity.'}));
