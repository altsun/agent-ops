/** Opt-in synthetic load. Restricted to a local database ending in _perf_test. */
import {randomUUID} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import pg from 'pg';
import {migrate} from './migrate.js';
import {costReport} from '../services/api/src/database.js';
import {fixture,seed} from '../services/api/tests/helpers.js';

const url=new URL(process.env.DATABASE_URL??'');
if(process.env.ENVIRONMENT!=='test'||process.env.ALLOW_PERFORMANCE_TEST!=='1'||
  !['localhost','127.0.0.1'].includes(url.hostname)||!url.pathname.endsWith('_perf_test'))
  throw new Error('Explicit isolated local _perf_test database required');
const pool=new pg.Pool({connectionString:url.toString()});
try {
  await migrate(pool); await seed(pool);
  const begin=performance.now();
  for(let i=0;i<1000;i++) {
    const events=Array.from({length:100},()=>({...fixture.event,event_id:randomUUID()}));
    await pool.query('SELECT ingest_events($1::jsonb,$2::uuid,true,true)',
      [JSON.stringify(events),fixture.event.device_id]);
  }
  const ingested=performance.now();
  const db={query:async(s:string,p:unknown[])=>(await pool.query(s,p)).rows};
  const rows=await costReport(db,{from:'2026-11-01T00:00:00Z',to:'2026-12-01T00:00:00Z',
    metric:'api_equivalent',group:'project',timezone:'Asia/Ho_Chi_Minh',project:null,device:null});
  if(rows[0]?.usage_events!=='100000'||rows[0]?.known_amount!=='2960.000000000000')
    throw new Error('load_report_mismatch');
  console.log(JSON.stringify({synthetic:true,events:'100000',
    ingest_ms:Math.round(ingested-begin),report_ms:Math.round(performance.now()-ingested),
    known_amount:rows[0].known_amount,scope:'local_TCP_only'}));
} catch {
  console.error('Isolated performance check failed; no production data was used.');
  process.exitCode=1;
} finally {await pool.end();}
