import {readFileSync} from 'node:fs';
import {randomUUID} from 'node:crypto';
import type pg from 'pg';
import {digest, type Env} from '../src/index.js';

export const fixture=JSON.parse(readFileSync('tests/fixtures/event.json','utf8'));
export const device=fixture.event.device_id as string;
export const event=(overrides: Record<string,unknown>={})=>
  ({...structuredClone(fixture.event),event_id:randomUUID(),...overrides});
export async function environment(): Promise<Env> {
  return {DATABASE_URL:'unused',ENVIRONMENT:'test',TOKEN_REGISTRY:JSON.stringify([
    {hash:await digest('synthetic-upload-token'),device_id:device,
      scopes:['events:write','projects:register'],revoked:false},
    {hash:await digest('synthetic-report-token'),device_id:null,scopes:['reports:read'],revoked:false},
    {hash:await digest('revoked-token'),device_id:device,scopes:['events:write'],revoked:true},
    {hash:await digest('no-register-token'),device_id:device,scopes:['events:write'],revoked:false}
  ])};
}
export function batch(events: unknown[], token='synthetic-upload-token') {
  return new Request('http://localhost/v1/events/batch',{method:'POST',
    headers:{'Content-Type':'application/json','Authorization':`Bearer ${token}`},
    body:JSON.stringify({schema_version:1,batch_id:randomUUID(),events})});
}
export async function seed(pool: pg.Pool): Promise<void> {
  if(process.env.ENVIRONMENT!=='test' || !new URL(process.env.DATABASE_URL!).pathname.endsWith('_test'))
    throw new Error('Dedicated _test database and ENVIRONMENT=test required');
  await pool.query(`TRUNCATE telemetry_events, cost_evaluations, sessions, devices,
    projects,price_versions CASCADE`);
  await pool.query(`INSERT INTO price_versions(price_id,model_provider,model_id,currency,
    input_rate,cached_input_rate,output_rate,effective_from,source_url,verified_at,
    verification_status,equivalent_verified,mapping_notes)
    VALUES('81fc065a-083a-491d-b3f4-c5542d6a5581','openai','synthetic-model','USD',
      2,0.2,8,'2026-01-01T00:00:00Z','https://example.invalid/synthetic-price',now(),
      'example',true,'SYNTHETIC: test fixture only, never import into production')`);
}
