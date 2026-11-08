import {spawn} from 'node:child_process';
import {once} from 'node:events';
import pg from 'pg';
import {migrate} from './migrate.js';
import {environment,seed} from '../services/api/tests/helpers.js';
import {startLocal} from '../services/api/src/local.js';

if(process.env.ENVIRONMENT!=='test' || !process.env.DATABASE_URL)
  throw new Error('ENVIRONMENT=test and dedicated DATABASE_URL required');
if(!new URL(process.env.DATABASE_URL).pathname.endsWith('_test'))
  throw new Error('Dedicated _test database required before any migration');
const pool=new pg.Pool({connectionString:process.env.DATABASE_URL});
let local: ReturnType<typeof startLocal>|undefined;
try {
  await migrate(pool); await seed(pool);
  process.env.TOKEN_REGISTRY=(await environment()).TOKEN_REGISTRY;
  local=startLocal(0);
  await once(local.server,'listening');
  const address=local.server.address();
  if(!address || typeof address==='string') throw new Error('invalid_address');
  const python=process.platform==='win32'?'.venv/Scripts/python.exe':'.venv/bin/python';
  const child=spawn(python,['-m','pytest','-m','e2e','-q'],{
    stdio:'inherit',env:{...process.env,AGENTOPS_E2E_URL:`http://127.0.0.1:${address.port}`}});
  const [code]=await once(child,'exit');
  process.exitCode=code??1;
} finally {await local?.close();await pool.end();}
