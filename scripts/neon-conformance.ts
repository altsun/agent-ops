/** Explicit isolated staging check. Never runs automatically or on production. */
import {randomUUID} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {neonDatabase} from '../services/api/src/database.js';

if(process.env.ENVIRONMENT!=='test' || process.env.ALLOW_NEON_CONFORMANCE!=='1')
  throw new Error('Explicit ALLOW_NEON_CONFORMANCE=1 and ENVIRONMENT=test required');
const url=new URL(process.env.DATABASE_URL??'');
if(!url.hostname.endsWith('.neon.tech')||!url.pathname.endsWith('_test'))
  throw new Error('Dedicated Neon _test database required; never production');
const db=neonDatabase(url.toString());
const fixture=JSON.parse(readFileSync('tests/fixtures/event.json','utf8'));
if(fixture.synthetic!==true) throw new Error('Synthetic wrapper required');
const project=randomUUID(), device=randomUUID();
const event={...fixture.event,event_id:randomUUID(),project_id:project,device_id:device,
  project_slug:'synthetic-neon-conformance',model:'synthetic-unpriced-neon'};
const ingest=async(value:unknown)=>(await db.query(
  'SELECT ingest_events($1::jsonb,$2::uuid,true,false) AS results',
  [JSON.stringify([value]),device]))[0]!.results as {status:string;code?:string}[];
try {
  if((await ingest(event))[0]?.status!=='accepted') throw new Error('acceptance_failed');
  if((await ingest(event))[0]?.status!=='duplicate') throw new Error('replay_failed');
  if((await ingest({...event,model:'conflicting-model'}))[0]?.code!=='event_id_conflict')
    throw new Error('conflict_failed');
  const rows=await db.query(`SELECT count(*)::text AS n FROM telemetry_events
    WHERE event_id=$1::uuid`,[event.event_id]);
  if(rows[0]!.n!=='1') throw new Error('double_count');
  console.log('Neon HTTP commit/replay/conflict passed; synthetic rows retained in isolated test DB.');
} catch {
  console.error('Neon conformance failed. Inspect isolated test setup without logging secrets.');
  process.exitCode=1;
}
