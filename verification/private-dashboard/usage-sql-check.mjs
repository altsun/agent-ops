// Optional SQL probe: point PGLITE_ENTRY at an installed package's dist/index.js.
// Use a new in-memory engine; does not accept a connection string.
import assert from "node:assert/strict";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {dashboardUsageReport,costReport} from "../../services/api/src/database.ts";

assert.ok(process.env.PGLITE_ENTRY,"Set PGLITE_ENTRY to local PGlite's dist/index.js");
const {PGlite} = await import(pathToFileURL(resolve(process.env.PGLITE_ENTRY)).href);
const db=new PGlite();
try {
  await db.exec(`
    CREATE TABLE telemetry_events(event_id integer PRIMARY KEY, project_id uuid, device_id uuid,
      occurred_at timestamptz, event_kind text, envelope jsonb, received_at timestamptz,
      input_tokens bigint, output_tokens bigint, cached_input_tokens bigint);
    CREATE TABLE current_cost_evaluations(event_id integer PRIMARY KEY, currency text, status text,
      metric text, amount numeric(24,12));
    INSERT INTO telemetry_events VALUES
      (1,null,null,'2026-11-08T07:00Z','model.request.finished','{"model":"fixture"}','2026-11-08T07:00Z',12000,2500,0),
      (2,null,null,'2026-11-08T08:00Z','model.request.finished','{"model":"fixture"}','2026-11-08T08:00Z',12000,2500,0),
      (3,null,null,'2026-11-08T09:00Z','session.ended','{"model":"fixture"}','2026-11-08T09:00Z',null,null,null),
      (4,null,null,'2026-11-30T17:00Z','model.request.finished','{"model":"fixture"}','2026-11-30T17:00Z',9900,100,0);
    INSERT INTO current_cost_evaluations VALUES
      (1,'USD','priced','api_equivalent',0.0296), (2,null,'unpriced','api_equivalent',null);
  `);
  const adapter={query:async(s,p)=>(await db.query(s,p)).rows};
  const range={from:"2026-10-31T17:00:00Z",to:"2026-11-30T17:00:00Z",timezone:"Asia/Ho_Chi_Minh"};
  for(const [group,group_key] of [["model","fixture"],["day","2026-11-08"],["project",null]]){
    const usage=await dashboardUsageReport(adapter,{...range,group});
    assert.deepEqual(usage,[{group_key,usage_events:"2",input_tokens:"24000",output_tokens:"5000"}]);
    const cost=await costReport(adapter,{...range,group,metric:"api_equivalent",project:null,device:null});
    assert.deepEqual(cost.map(r=>[r.currency,r.known_amount]),[["USD","0.029600000000"],[null,null]]);
    const wrong=await costReport(adapter,{...range,group,metric:"all",project:null,device:null});
    assert.notEqual(wrong.length,usage.length,"legacy per-currency rows cannot be used for dashboard usage");
  }
  console.log("Dashboard SQL: all three groups yield one usage row while retaining two cost rows; legacy currency-group negative control rejected.");
} finally {await db.close();}
