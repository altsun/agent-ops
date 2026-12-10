/** Explicitly launched disposable loopback API. Never contacts a model provider.
 * Reuses production-shaped local API/ingest and migrations, but no seed/TRUNCATE.
 * Run from pinned checkout with existing node_modules and schemas built offline.
 */
import http from 'node:http';
import {once} from 'node:events';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {readFileSync, lstatSync, realpathSync} from 'node:fs';
import {resolve, join} from 'node:path';
import pg from 'pg';
import {migrate} from '../../../scripts/migrate.js';
import {startLocal} from '../../../services/api/src/local.js';

function check(condition: unknown): asserts condition {
  if (!condition) throw new Error('test_boundary');
}

async function main() {
  check(execFileSync('git',['rev-parse','HEAD'],{encoding:'utf8',stdio:['ignore','pipe','pipe']}).trim()==='5d6892c436e2e0d2843c4417c08da512acaa9a74');
  execFileSync('git',['diff','--quiet','--no-ext-diff','--no-textconv','HEAD','--'],{stdio:'ignore'});
  const [mode, caseArg, db, user, dbPort, approval, ...extra] = process.argv.slice(2);
  check(['prepare','drop-ack','normal'].includes(mode??'') && approval==='--confirm-disposable' && !extra.length);
  check(db && /^agentops_[a-z0-9_]{1,40}_test$/.test(db));
  check(user && /^[a-zA-Z0-9_]{1,63}$/.test(user));
  check(dbPort && /^\d{1,5}$/.test(dbPort) && +dbPort>=1 && +dbPort<=65535);
  check(caseArg && realpathSync(resolve(caseArg)).toLowerCase()===resolve(caseArg).toLowerCase());
  const cfgPath=join(resolve(caseArg),'data','config.json');
  check(!lstatSync(cfgPath).isSymbolicLink() && lstatSync(cfgPath).size<=65536 && realpathSync(cfgPath).toLowerCase()===cfgPath.toLowerCase());
  const cfg=JSON.parse(readFileSync(cfgPath,'utf8'));
  check(cfg.environment==='test' && typeof cfg.device_id==='string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(cfg.device_id));
  check(typeof cfg.api_url==='string' && /^http:\/\/127\.0\.0\.1:\d{1,5}\/?$/.test(cfg.api_url));
  const port=Number(new URL(cfg.api_url).port); check(port>0 && port<=65535);
  const password=process.env.AGENTOPS_NATIVE_TEST_PGPASSWORD??'';
  // Do not inherit a live DATABASE_URL, token registry, service or libpq override.
  for (const k of Object.keys(process.env)) if (/^PG/i.test(k) || /^DATABASE_URL$|^TOKEN_REGISTRY$/i.test(k)) delete process.env[k];
  check(!process.env.ENVIRONMENT || process.env.ENVIRONMENT==='test');
  const uri=new URL(`postgresql://127.0.0.1:${dbPort}/${db}`);
  uri.username=user; uri.password=password; uri.searchParams.set('sslmode','disable');
  process.env.DATABASE_URL=uri.toString(); process.env.ENVIRONMENT='test';
  const hash=(s:string)=>createHash('sha256').update(s).digest('hex');
  process.env.TOKEN_REGISTRY=JSON.stringify([
    {hash:hash('synthetic-upload-token'),device_id:cfg.device_id,scopes:['events:write','projects:register'],revoked:false},
    {hash:hash('synthetic-report-token'),device_id:null,scopes:['reports:read'],revoked:false},
  ]);
  const pool=new pg.Pool({connectionString:uri.toString(),connectionTimeoutMillis:5000,query_timeout:15000});
  try {
    const boundary=await pool.query(`SELECT current_database() AS db, inet_server_addr()='127.0.0.1'::inet AS local`);
    check(boundary.rows[0]?.db===db && boundary.rows[0]?.local===true);
    if (mode==='prepare') {
      const existing=await pool.query(`SELECT count(*)::int AS n FROM information_schema.tables WHERE table_schema='public'`);
      check(existing.rows[0]?.n===0);
      await migrate(pool);
      // Same example price as helpers.ts, without its destructive fixture reset.
      await pool.query(`INSERT INTO price_versions(price_id,model_provider,model_id,currency,input_rate,cached_input_rate,output_rate,effective_from,source_url,verified_at,verification_status,equivalent_verified,mapping_notes)
        VALUES('81fc065a-083a-491d-b3f4-c5542d6a5581','openai','synthetic-model','USD',2,0.2,8,'2026-01-01T00:00:00Z','https://example.invalid/synthetic-price',now(),'example',true,'SYNTHETIC test only')`);
      console.log('DISPOSABLE_TEST_DATABASE_PREPARED'); return;
    }
    const bad=await pool.query(`SELECT EXISTS(SELECT 1 FROM telemetry_events WHERE device_id<>$1::uuid) OR EXISTS(SELECT 1 FROM price_versions WHERE verification_status<>'example') AS bad`,[cfg.device_id]);
    check(bad.rows[0]?.bad===false);
  } finally {await pool.end();}
  const upstream=startLocal(0);
  await once(upstream.server,'listening');
  const addr=upstream.server.address(); check(addr && typeof addr!=='string');
  const target=`http://127.0.0.1:${addr.port}/v1/events/batch`;
  const proxy=http.createServer(async(req,res)=>{
    try {
      if (req.method!=='POST' || req.url!=='/v1/events/batch' || req.headers.authorization!=='Bearer synthetic-upload-token') {
        res.writeHead(403); res.end(); return;
      }
      const chunks:Buffer[]=[]; let size=0;
      for await(const chunk of req) {
        size+=chunk.length;
        if(size>131072){res.writeHead(413); res.end(); return;}
        chunks.push(Buffer.from(chunk));
      }
      const reply=await fetch(target,{method:'POST',headers:{Authorization:'Bearer synthetic-upload-token','Content-Type':'application/json'},body:new Uint8Array(Buffer.concat(chunks)),redirect:'error',signal:AbortSignal.timeout(18000)});
      const raw=await reply.text();
      if(mode==='drop-ack' && reply.ok) {
        const ack=JSON.parse(raw);
        if(Array.isArray(ack.results) && ack.results.length && ack.results.every((r:{status:string})=>r.status==='accepted'||r.status==='duplicate')){
          // Only after real ingest responds successfully. No fake SQL or fake ACK.
          console.log('COMMITTED_ACK_DROPPED'); res.destroy(); return;
        }
      }
      res.writeHead(reply.status,{'Content-Type':'application/json'}); res.end(raw);
    } catch {if(!res.headersSent){res.writeHead(502); res.end();}else res.destroy();}
  });
  try {
    proxy.listen(port,'127.0.0.1'); await once(proxy,'listening');
    console.log(mode==='drop-ack'?'TEST_ENDPOINT_DROP_ACK':'TEST_ENDPOINT_NORMAL');
    await new Promise<void>(done=>{
      process.once('SIGINT',done); process.once('SIGTERM',done);
    });
  } finally {
    proxy.closeAllConnections(); await new Promise<void>(done=>proxy.close(()=>done())); await upstream.close();
  }
}
main().catch(()=>{console.error('BLOCKED: disposable loopback endpoint failed');process.exitCode=1;});
