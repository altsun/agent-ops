import pg from 'pg';
import {execFileSync} from 'node:child_process';
import {startLocal} from '../services/api/src/local.js';
import {migrate} from './migrate.js';

export function validateProductionEnvironment(env: NodeJS.ProcessEnv): void {
  if(env.ENVIRONMENT!=='production') throw new Error('production_environment_required');
  let url: URL;
  try {url=new URL(env.DATABASE_URL??'');}
  catch {throw new Error('production_database_url_required');}
  if(!['postgres:','postgresql:'].includes(url.protocol) ||
      !url.hostname.endsWith('.neon.tech') || url.pathname.endsWith('_test') ||
      url.searchParams.get('sslmode')!=='verify-full')
    throw new Error('non_test_neon_database_with_verified_tls_required');
}

export function migrationDatabaseUrl(env: NodeJS.ProcessEnv): string {
  validateProductionEnvironment(env);
  const python=process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python';
  const connectionString=execFileSync(python,['-c',
    "import sys,keyring; value=keyring.get_password('agentops','database:migration'); sys.exit(1) if not value else sys.stdout.write(value)"],
  {encoding:'utf8',stdio:['ignore','pipe','ignore'],timeout:30000}).trim();
  validateProductionEnvironment({...env,DATABASE_URL:connectionString});
  const runtime=new URL(env.DATABASE_URL!);
  const migration=new URL(connectionString);
  if(runtime.hostname!==migration.hostname || runtime.port!==migration.port ||
      runtime.pathname!==migration.pathname)
    throw new Error('migration_database_target_mismatch');
  return connectionString;
}

if(process.argv[1]?.replaceAll('\\','/').endsWith('/scripts/local-production.ts')) {
  try {
    validateProductionEnvironment(process.env);
    if(process.argv[2]==='migrate') {
      const pool=new pg.Pool({connectionString:migrationDatabaseUrl(process.env)});
      try {await migrate(pool);console.log('Production migrations applied; no fixtures seeded');}
      finally {await pool.end();}
    } else {
      const local=startLocal();
      console.log('Local API listening on loopback; database environment: production');
      for(const signal of ['SIGTERM','SIGINT']) process.on(signal,()=>{void local.close();});
    }
  } catch {
    console.error('Production startup failed. Check environment, verified TLS, credentials and migrations.');
    process.exitCode=1;
  }
}
