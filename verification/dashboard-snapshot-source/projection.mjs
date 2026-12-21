import assert from 'node:assert/strict';
import {projectSnapshot,modelFamily} from '../../services/dashboard/local-snapshot/project.mjs';

const fixed=new Date('2026-12-02T14:00:00.000Z');
const keys=['gpt-4-private','GPT-5-private','claude-2-private','nonshared/private-name', null];
const alias=['GPT','GPT','Claude','Khác','Khác'];
const groups=labels=>labels.map((group_key,i)=>({group_key,project_label:null,usage_events:'2',
  input_tokens:i%2?'10':null,output_tokens:i%2?null:'11'}));
const usageTotals={usage_events:'10',input_tokens:'20',output_tokens:'33'};
const usage={page:1,has_more:false,totals:usageTotals,rows:groups(keys)};
const costs={page:1,has_more:false,totals:{unpriced_events:'5'},rows:keys.flatMap((group_key,i)=>[
  {group_key,project_label:null,currency:null,known_amount:null,priced_events:'0',unpriced_events:'1'},
  {group_key,project_label:null,currency:i===1?'EUR':'USD',known_amount:i===0?'1.12':'0.03',priced_events:'1',unpriced_events:'0'},
])};
const expectedUsage={
  totals:usageTotals,rows:[
    {model:'GPT',usage_events:'4',input_tokens:'10',output_tokens:'11'},
    {model:'Claude',usage_events:'2',input_tokens:null,output_tokens:'11'},
    {model:'Khác',usage_events:'4',input_tokens:'10',output_tokens:'11'},
  ],
};
const expectedCosts={
  totals:{unpriced_events:'5'},rows:[
    {model:'GPT',known_amount:'0.03',currency:'EUR',priced_events:'1',unpriced_events:'0'},
    {model:'GPT',known_amount:'1.12',currency:'USD',priced_events:'1',unpriced_events:'0'},
    {model:'GPT',known_amount:null,currency:null,priced_events:'0',unpriced_events:'2'},
    {model:'Claude',known_amount:'0.03',currency:'USD',priced_events:'1',unpriced_events:'0'},
    {model:'Claude',known_amount:null,currency:null,priced_events:'0',unpriced_events:'1'},
    {model:'Khác',known_amount:'0.06',currency:'USD',priced_events:'2',unpriced_events:'0'},
    {model:'Khác',known_amount:null,currency:null,priced_events:'0',unpriced_events:'2'},
  ],
};
const expected={schema_version:1,month:'2026-12',captured_at:fixed.toISOString(),usage:expectedUsage,costs:expectedCosts};
const run=(u,c)=>projectSnapshot('2026-12',fixed.toISOString(),u,c);
assert.deepEqual(run(usage,costs),expected);
assert.deepEqual(keys.map(modelFamily),alias);
assert.deepEqual(['gemini', 'Claude.config','DeepSeek_v3','gpt\n','hgpt-1','claudePrivate'].map(modelFamily),
  ['Gemini','Claude','DeepSeek','Khác','Khác','Khác']);
for(const [section,mutate] of [
  ['usage',x=>x.has_more=true], ['costs',x=>x.has_more=true], ['usage',x=>x.page=2],
  ['usage',x=>x.rows[0].project_label='no-export'], ['costs',x=>x.rows[0].project_label='no-export'],
  ['costs',x=>x.rows.push({...x.rows[0]})], ['usage',x=>x.rows.push({...x.rows[0]})],
  ['costs',x=>x.rows[0].known_amount='42'], ['costs',x=>x.rows[1].known_amount='0.1e0'],
  ['costs',x=>x.rows[1].currency=null], ['usage',x=>x.totals.input_tokens='999'],
  ['usage',x=>x.totals.output_tokens=null], ['costs',x=>x.totals.unpriced_events='99'],
  ['costs',x=>x.rows[0].group_key='gemini-NEW'],
  ['costs',x=>x.rows[0].group_key='gpt-NEW-same-family'],
]) {
  const u=structuredClone(usage),c=structuredClone(costs);
  mutate(section==='usage'?u:c); assert.throws(()=>run(u,c),/^Error: snapshot_/);
}

// Independent event-sequence oracle. (null means unknown, never numeric zero.)
let histories=0;
for(let mask=0;mask<4096;mask++){
  const events=[];
  for(let j=0;j<6;j++){
    const v=(mask>>(2*j))&3, group_key=keys[j%keys.length];
    events.push({group_key,model:alias[j%keys.length],input:v===1?null:3,output:v<2?null:7,
      amountCents:v===0?null:11,currency:v===2?'EUR':v===0?null:'USD'});
  }
  const known=(evs,k)=>evs.some(e=>e[k]!==null)?String(evs.reduce((n,e)=>n+(e[k]??0),0)):null;
  const aggregate=(evs)=>({usage_events:String(evs.length),input_tokens:known(evs,'input'),output_tokens:known(evs,'output')});
  const costRows=(evs,id)=>{
    const pick=evs.filter(e=>e.currency===id);
    const cents=pick.reduce((n,e)=>n+(e.amountCents??0),0);
    return {currency:id,known_amount:id===null?null:String(cents/100),priced_events:id===null?'0':String(pick.length),
      unpriced_events:id===null?String(pick.length):'0'};
  };
  const u={page:1,has_more:false,totals:aggregate(events),rows:keys.map(group_key=>({
    group_key,project_label:null,...aggregate(events.filter(e=>e.group_key===group_key))}))};
  const unpriced_events=String(events.filter(e=>e.amountCents===null).length), ids=['EUR','USD',null];
  const c={page:1,has_more:false,totals:{unpriced_events},rows:keys.flatMap(group_key=>{
    const evs=events.filter(e=>e.group_key===group_key);
    return ids.filter(id=>evs.some(e=>e.currency===id)).map(id=>({group_key,project_label:null,...costRows(evs,id)}));
  })};
  const got=run(u,c), order=[...new Set(alias)], expectedU=order.map(model=>({model,...aggregate(events.filter(e=>e.model===model))}));
  const expectedC=order.flatMap(model=>{const evs=events.filter(e=>e.model===model);
    return ids.filter(id=>evs.some(e=>e.currency===id)).map(id=>({model,...costRows(evs,id)}));});
  assert.deepEqual(got.usage.rows,expectedU);
  assert.deepEqual(got.costs.rows,expectedC);histories++;
}

console.log({histories,scope:'bounded synthetic report pair projection and redaction'});
export {fixed,usage,costs,expected};
