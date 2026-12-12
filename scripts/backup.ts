/** Consistent portable JSONL export of database state, never tokens or credentials. */
import pg from 'pg';
import {open,link,unlink} from 'node:fs/promises';
import {randomUUID,createHash} from 'node:crypto';

const tables: Record<string,string[]>={
  schema_migrations:[],devices:[],projects:[],sessions:[],telemetry_events:[],
  pricing_request_attestations:[],price_versions:['input_rate','cached_input_rate','output_rate'],
  cost_evaluations:['amount'],expenses:['amount'],budgets:[],budget_notifications:[],
  admin_imports:[],reprice_operations:[],
  deepseek_catalog_imports:[],deepseek_calendar_versions:[],deepseek_schedule_versions:[],
  deepseek_rate_versions:['peak_cache_hit','peak_cache_miss','peak_output',
    'off_peak_cache_hit','off_peak_cache_miss','off_peak_output'],
  deepseek_rate_models:[],deepseek_billing_attestations:[]
};
const output=process.argv[2];
if(!output || !process.env.DATABASE_URL) throw new Error('Output and DATABASE_URL required');
const temp=output+'.'+randomUUID()+'.tmp';
const pool=new pg.Pool({connectionString:process.env.DATABASE_URL});
let success=false, ownedTemp=false;
try {
  // Keep both the staged file and the final hard link private on POSIX.
  const file=await open(temp,'wx',0o600);
  ownedTemp=true;
  try {
    const client=await pool.connect();
    const hash=createHash('sha256'); let count=0;
    try {
      await client.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');
      for(const [table,decimals] of Object.entries(tables)) {
        // Only the above hardcoded table/column allowlist enters SQL syntax.
        const money=decimals.length?' || jsonb_build_object('+decimals.map(
          c=>`'${c}',r.${c}::text`).join(',')+')':'';
        await client.query(`DECLARE backup_rows NO SCROLL CURSOR FOR
          SELECT (to_jsonb(r)${money})::text AS row FROM ${table} r`);
        for(;;) {
          const rows=await client.query('FETCH FORWARD 100 FROM backup_rows');
          for(const item of rows.rows) {
            const line=`{"schema_version":1,"table":"${table}","row":${item.row}}\n`;
            hash.update(line); await file.write(line); count++;
          }
          if(rows.rowCount!<100) break;
        }
        await client.query('CLOSE backup_rows');
      }
      await client.query('COMMIT'); await file.sync();
      await link(temp,output); success=true;
      console.log(JSON.stringify({rows:count,sha256:hash.digest('hex'),format:'agentops-database-jsonl-v1'}));
    } catch(error) {await client.query('ROLLBACK');throw error;}
    finally {client.release();}
  } finally {await file.close();}
} catch {
  console.error('Backup failed; check database access and choose a new output file.');
  process.exitCode=1;
} finally {
  if(ownedTemp) await unlink(temp).catch(()=>{});
  await pool.end();
  if(!success) process.exitCode=1;
}
