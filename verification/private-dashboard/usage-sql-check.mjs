// Optional bounded SQL verifier. Accepts only an installed PGlite module path,
// creates its own in-memory database and never accepts a connection string.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {dashboardReport} from "../../services/api/src/database.ts";

assert.ok(process.env.PGLITE_ENTRY,"Set PGLITE_ENTRY to local PGlite's dist/index.js");
const {PGlite} = await import(pathToFileURL(resolve(process.env.PGLITE_ENTRY)).href);
const db=new PGlite();
const range={from:"2026-10-31T17:00:00Z",to:"2026-11-30T17:00:00Z",timezone:"Asia/Ho_Chi_Minh"};
const currencies=["CAD","EUR","GBP","JPY","USD",null];
const uuid=i=>"11111111-1111-4111-8111-"+String(i).padStart(12,"0");
const fixture=Array.from({length:1105},(_,i)=>{
  const status=i%7<5?"priced":i%7===5?"unpriced":"missing";
  return {
    id:i+1,project:i%37===0?null:uuid(i+1),model:i%37===0?null:i<8?"Currency tie":'Fixture '+String(i).padStart(4,"0"),
    day:'2026-11-'+String(i%30+1).padStart(2,"0"),kind:"model.request.finished",
    input:i%4===0?"90071992547409999":i%4===1?null:i%4===2?"0":"99",
    output:i%3===0?null:String(i%19),status,currency:status==="priced"?currencies[i%5]:null,
    metric:status==="missing"?null:i%17===16?"api_estimate":"api_equivalent",
  };
});
fixture.push(
  {id:1106,project:null,model:"Boundary start",day:"2026-11-01",time:range.from,kind:"model.request.finished",input:null,output:null,status:"missing"},
  {id:1107,project:null,model:"Boundary end",day:"2026-12-01",time:range.to,kind:"model.request.finished",input:"9999",output:"9999",status:"missing"},
  {id:1108,project:null,model:"Not a request",day:"2026-11-01",kind:"session.ended",input:"9999",output:"9999",status:"missing"},
);

const order=(a,b)=>a===b?0:a===null?1:b===null?-1:a<b?-1:1;
const add=(a,b)=>b==null?a:((a==null?0n:BigInt(a))+BigInt(b)).toString();
function model(kind,group,metric="api_equivalent") {
  const totals = kind==="usage"?{usage_events:"0",input_tokens:null,output_tokens:null}:{unpriced_events:"0"};
  const grouped=new Map();
  const visible=fixture.filter(e=>e.day.startsWith("2026-11-")&&e.kind==="model.request.finished");
  for(const e of visible) {
    const group_key=e[group], project_label=group==="project"&&group_key?"Demo "+group_key.slice(-12):null;
    if(kind==="usage") {
      const rec=grouped.get(group_key)??{group_key,project_label,usage_events:"0",input_tokens:null,output_tokens:null};
      for(const [k,x] of [["usage_events","1"],["input_tokens",e.input],["output_tokens",e.output]]) {
        totals[k]=add(totals[k],x); rec[k]=add(rec[k],x);
      }
      grouped.set(group_key,rec);
    } else {
      const priced=e.status==="priced"&&e.metric===metric;
      const currency=priced?e.currency:null, key=JSON.stringify([group_key,currency]);
      const rec=grouped.get(key)??{group_key,project_label,currency,priced_events:"0",unpriced_events:"0",known_amount:null};
      const count=priced?"priced_events":"unpriced_events";
      rec[count]=add(rec[count],"1");
      if(priced) rec.known_amount=rec.priced_events+".000000000000";
      else totals.unpriced_events=add(totals.unpriced_events,"1");
      grouped.set(key,rec);
    }
  }
  const rows=Array.from(grouped.values()).sort((a,b)=>order(a.group_key,b.group_key)||
    (kind==="usage"?0:order(a.currency,b.currency)));
  return {rows,totals};
}
const adapter=(mutate=s=>s)=>({query(){throw Error("dashboard must use read-only transaction");},
  dashboardQuery:(s,p)=>db.transaction(async tx=>{
    await tx.exec("SET TRANSACTION READ ONLY; SET LOCAL statement_timeout = '4000ms';");
    return (await tx.query(mutate(s),p)).rows;
  })});
async function property(db,kind,group,pages,metric="api_equivalent") {
  const expected=model(kind,group,metric);
  for (const page of pages) {
    const got=await dashboardReport(db,kind,{...range,group,page,metric});
    assert.deepEqual(got,{page,has_more:page*100<expected.rows.length,totals:expected.totals,
      rows:expected.rows.slice((page-1)*100,page*100)});
  }
}
try {
  await db.exec(`
    CREATE TABLE projects(id uuid PRIMARY KEY,slug text NOT NULL);
    CREATE TABLE telemetry_events(event_id integer PRIMARY KEY, project_id uuid, occurred_at timestamptz,
      event_kind text, envelope jsonb, input_tokens bigint, output_tokens bigint);
    CREATE TABLE current_cost_evaluations(event_id integer PRIMARY KEY, currency text, status text,
      metric text, amount numeric(24,12));
  `);
  const data=JSON.stringify(fixture);
  const events="jsonb_to_recordset($1::jsonb) AS r(id integer,project uuid,model text,day text,time text,kind text,input bigint,output bigint,status text,currency text,metric text)";
  await db.query(`INSERT INTO projects SELECT project,'Demo '||right(project::text,12) FROM ${events} WHERE project IS NOT NULL`,[data]);
  await db.query(`INSERT INTO telemetry_events SELECT id,project,coalesce(time,day||'T08:00Z')::timestamptz,
    kind,jsonb_build_object('model',model),input,output FROM ${events} ORDER BY id DESC`,[data]);
  await db.query(`INSERT INTO current_cost_evaluations SELECT id,currency,status,metric,
    CASE WHEN status='priced' THEN 1 END FROM ${events} WHERE status<>'missing'`,[data]);
  let states=0;
  for(const kind of ["usage","costs"]) for(const group of ["model","project","day"])
  for(const metric of kind==="usage"?["api_equivalent"]:["api_equivalent","api_estimate"]) {
    const pages=Array.from({length:Math.ceil(model(kind,group,metric).rows.length/100)+1},(_,i)=>i+1);
    await property(adapter(),kind,group,pages,metric);
    states+=pages.length;
  }
  const [budget]=await adapter().dashboardQuery("SELECT current_setting('transaction_read_only') AS readonly, current_setting('statement_timeout') AS timeout",[]);
  assert.deepEqual(budget,{readonly:"on",timeout:"4s"});
  const [outside]= (await db.query("SELECT current_setting('transaction_read_only') AS readonly, current_setting('statement_timeout') AS timeout")).rows;
  assert.deepEqual(outside,{readonly:"off",timeout:"0"});
  for(const [before,after,kind,group,page,metric] of [
    ["LIMIT $4 OFFSET $5","LIMIT $4 OFFSET ($5*0)","usage","model",2],
    ["FROM grouped) AS totals","FROM paged) AS totals","usage","project",1],
    ["FROM grouped) AS totals","FROM paged) AS totals","costs","project",1],
    ["LEFT JOIN current_cost_evaluations","JOIN current_cost_evaluations","costs","day",1],
    ['currency COLLATE "C" NULLS LAST','currency COLLATE "C" DESC NULLS FIRST',"costs","model",1],
    ["(c.metric=$7 OR c.metric IS NULL)","(c.metric='api_equivalent' OR c.metric IS NULL)","costs","model",1,"api_estimate"],
  ]) {
    let changed=false;
    await assert.rejects(property(adapter(s=>{
      changed=s.includes(before); return s.replaceAll(before,after);
    }),kind,group,[page],metric),assert.AssertionError);
    assert.equal(changed,true);
  }
  console.log(`Dashboard SQL: ${states} page states over 1,108 synthetic events, six rejected controls, read-only and 4s timeout local to transaction.`);
} finally {await db.close();}
