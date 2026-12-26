import {APPROVED_MODEL_IDS} from '../snapshot-site/snapshot.mjs';
const LIMIT=10n**24n, MONEY_SCALE=10n**24n;
const countPattern=/^[0-9]{1,24}(?![\s\S])/;
const amountPattern=/^[0-9]{1,30}(?:\.[0-9]{1,24})?(?![\s\S])/;
const currencyPattern=/^[A-Z]{3}(?![\s\S])/;
const count=x=>{if(typeof x!=='string'||!countPattern.test(x)) throw Error('snapshot_count');return BigInt(x);};
const bounded=x=>{if(x<0n||x>=LIMIT)throw Error('snapshot_count_overflow');return x.toString();};
const nullableCount=x=>x===null?null:count(x);
const addKnown=(x,y)=>x===null&&y===null?null:(x??0n)+(y??0n);
const outCount=x=>x===null?null:bounded(x);
const parseAmount=x=>{
  if(typeof x!=='string'||!amountPattern.test(x))throw Error('snapshot_amount');
  const [int,frac='']=x.split('.');
  return BigInt(int)*MONEY_SCALE+BigInt(frac.padEnd(24,'0'));
};
const outAmount=x=>{
  if(x===null)return null;
  const frac=(x%MONEY_SCALE).toString().padStart(24,'0').replace(/0+$/,'');
  const result=(x/MONEY_SCALE).toString()+(frac?'.'+frac:'');
  if(!amountPattern.test(result))throw Error('snapshot_amount_overflow');
  return result;
};
const families=['GPT','Claude','Gemini','DeepSeek','Khác'];
export function modelFamily(label) {
  if(typeof label!=='string')return 'Khác';
  return families.slice(0,4).find(f=>new RegExp('^'+f+'(?:[._-]|(?![\\s\\S]))','i').test(label))??'Khác';
}
const cmp=(a,b)=>a<b?-1:a>b?1:0;
// Only an exact match to an approved catalog ID may leave the client.
export function snapshotModelLabel(label,modelNames=false) {
  return modelNames&&APPROVED_MODEL_IDS.includes(label)?label:modelFamily(label);
}

export function projectSnapshot(month,capturedAt,usage,costs,modelNames=false) {
  if(typeof modelNames!=='boolean')throw Error('snapshot_model_mode');
  const labels=modelNames?[...APPROVED_MODEL_IDS,...families]:families;
  const byModel=(a,b)=>labels.indexOf(a.model)-labels.indexOf(b.model);
  if(!Array.isArray(usage.rows)||!Array.isArray(costs.rows)||usage.rows.length>100||costs.rows.length>100||
      usage.has_more!==false||costs.has_more!==false||usage.page!==1||costs.page!==1)
    throw Error('snapshot_incomplete');
  const usageFamilies=new Map(), costFamilies=new Map(), costCounts=new Map();
  const usageTotals={usage_events:0n,input_tokens:null,output_tokens:null};let totalUnpriced=0n;
  const seenUsage=new Set(),seenCosts=new Map(),rawUsageCounts=new Map(),rawCostCounts=new Map();
  for(const row of usage.rows){
    if(row.project_label!==null||seenUsage.has(row.group_key))throw Error('snapshot_group_identity');
    seenUsage.add(row.group_key);
    const model=snapshotModelLabel(row.group_key,modelNames);
    const target=usageFamilies.get(model)??{model,usage_events:0n,input_tokens:null,output_tokens:null};
    const n=count(row.usage_events), i=nullableCount(row.input_tokens), o=nullableCount(row.output_tokens);
    rawUsageCounts.set(row.group_key,n);
    for(const bucket of [target,usageTotals]) {
      bucket.usage_events+=n;
      bucket.input_tokens=addKnown(bucket.input_tokens,i);
      bucket.output_tokens=addKnown(bucket.output_tokens,o);
    }
    usageFamilies.set(model,target);
  }
  for(const row of costs.rows) {
    if(row.project_label!==null)throw Error('snapshot_group_identity');
    const seen=seenCosts.get(row.group_key)??new Set();
    if(seen.has(row.currency))throw Error('snapshot_group_identity');
    seen.add(row.currency); seenCosts.set(row.group_key,seen);
    const model=snapshotModelLabel(row.group_key,modelNames);
    const priced=count(row.priced_events), unpriced=count(row.unpriced_events);
    rawCostCounts.set(row.group_key,(rawCostCounts.get(row.group_key)??0n)+priced+unpriced);
    const currency=priced===0n?null:row.currency;
    if(currency===null ? row.known_amount!==null || priced!==0n :
        typeof currency!=='string'||!currencyPattern.test(currency)) throw Error('snapshot_cost_state');
    const amount=currency===null?null:parseAmount(row.known_amount);
    const key=`${model}:${currency??''}`;
    const target=costFamilies.get(key)??{model,known_amount:null,currency,priced_events:0n,unpriced_events:0n};
    target.known_amount=addKnown(target.known_amount,amount);
    target.priced_events+=priced;target.unpriced_events+=unpriced;
    totalUnpriced+=unpriced;costCounts.set(model,(costCounts.get(model)??0n)+priced+unpriced);
    costFamilies.set(key,target);
  }
  if(usageTotals.usage_events!==count(usage.totals.usage_events)||
      usageTotals.input_tokens!==nullableCount(usage.totals.input_tokens)||
      usageTotals.output_tokens!==nullableCount(usage.totals.output_tokens)||
      totalUnpriced!==count(costs.totals.unpriced_events)||
      rawUsageCounts.size!==rawCostCounts.size||
      [...rawUsageCounts].some(([label,n])=>n!==rawCostCounts.get(label))||
      [...usageFamilies].some(([m,r])=>r.usage_events!==costCounts.get(m))||
      [...costCounts.keys()].some(m=>!usageFamilies.has(m))) throw Error('snapshot_inconsistent_totals');
  const usageFields=r=>({usage_events:bounded(r.usage_events),input_tokens:outCount(r.input_tokens),output_tokens:outCount(r.output_tokens)});
  const usageRows=[...usageFamilies.values()].sort(byModel).map(r=>({model:r.model,...usageFields(r)}));
  const costRows=[...costFamilies.values()].sort((a,b)=>byModel(a,b)||
    (a.currency===null?1:b.currency===null?-1:cmp(a.currency,b.currency))).map(r=>
    ({model:r.model,known_amount:outAmount(r.known_amount),currency:r.currency,
      priced_events:bounded(r.priced_events),unpriced_events:bounded(r.unpriced_events)}));
  return {schema_version:modelNames?2:1,month,captured_at:capturedAt,
    usage:{totals:usageFields(usageTotals),rows:usageRows},
    costs:{totals:{unpriced_events:bounded(totalUnpriced)},rows:costRows}};
}
