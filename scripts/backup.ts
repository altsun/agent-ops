/** Consistent portable JSONL export of database state, never tokens or credentials. */
import pg from 'pg';
import {open,link,unlink} from 'node:fs/promises';
import {randomUUID,createHash} from 'node:crypto';
import {spawn} from 'node:child_process';
import {isAbsolute} from 'node:path';
import {fileURLToPath} from 'node:url';

interface Stage {
  write(line:string):Promise<unknown>;
  publish():Promise<void>;
  close():Promise<void>;
}

async function windowsStage(output:string):Promise<Stage> {
  // Do not resolve Python through PATH, execute a shell, or forward credentials.
  const python=process.env.AGENTOPS_WINDOWS_PYTHON;
  if(!python || !/^[A-Za-z]:[\\/]/.test(python) || !isAbsolute(python) ||
     !/[\\/]python\.exe$/i.test(python)) {
    throw Error('Set AGENTOPS_WINDOWS_PYTHON to a trusted absolute python.exe path');
  }
  const helper=fileURLToPath(new URL('../src/agentops/windows_private_export.py',import.meta.url));
  const child=spawn(python,['-I','-S','-B',helper,output],{
    stdio:['pipe','pipe','ignore'],windowsHide:true,
    env:{SystemRoot:process.env.SystemRoot,WINDIR:process.env.WINDIR},
  });
  let stdout='', failed=false, settled=false;
  let readyResolve!:(value:boolean)=>void;
  const ready=new Promise<boolean>(resolve=>{readyResolve=resolve;});
  child.on('error',()=>{failed=true;readyResolve(false);});
  child.stdin.on('error',()=>{failed=true;readyResolve(false);});
  child.stdout.on('error',()=>{failed=true;readyResolve(false);});
  child.stdout.setEncoding('utf8');
  child.stdout.on('data',(chunk:string)=>{
    stdout+=chunk;
    if(stdout.length>32){failed=true;readyResolve(false);child.kill();return;}
    if(stdout.includes('\n')) readyResolve(stdout==='READY\n' || stdout==='READY\r\n');
  });
  const done=new Promise<number|null>(resolve=>child.once('close',code=>{
    settled=true;readyResolve(false);resolve(code);
  }));
  let committed=false;
  const close=async()=>{
    if(!child.stdin.destroyed && !child.stdin.writableEnded) child.stdin.end();
    await done;
  };
  if(!await ready || failed || settled){await close();throw Error('Windows private stage refused');}
  return {
    write:async(line)=>{
      if(failed || settled || committed || !line.endsWith('\n') || line.slice(0,-1).includes('\n'))
        throw Error('Windows private stage unavailable');
      await new Promise<void>((resolve,reject)=>child.stdin.write('D'+line,'utf8',error=>
        error?reject(error):resolve()));
    },
    publish:async()=>{
      if(failed || settled || committed) throw Error('Windows private stage unavailable');
      committed=true;
      child.stdin.end('C\n');
      if(await done!==0 || failed || stdout.replace(/\r/g,'')!=='READY\nOK\n')
        throw Error('Windows private publication failed');
    },
    close,
  };
}


const tables: Record<string,string[]>={
  schema_migrations:[],devices:[],projects:[],sessions:[],telemetry_events:[],
  pricing_request_attestations:[],price_versions:['input_rate','cached_input_rate','output_rate'],
  cost_evaluations:['amount'],expenses:['amount'],budgets:[],budget_notifications:[],
  admin_imports:[],reprice_operations:[],
  deepseek_catalog_imports:[],deepseek_calendar_versions:[],deepseek_schedule_versions:[],
  deepseek_rate_versions:['peak_cache_hit','peak_cache_miss','peak_output',
    'off_peak_cache_hit','off_peak_cache_miss','off_peak_output'],
  deepseek_rate_models:[],deepseek_billing_attestations:[],
  deepseek_price_activation_actions:[],deepseek_billing_mode_declarations:[]
};
const output=process.argv[2];
if(!output || !process.env.DATABASE_URL) throw new Error('Output and DATABASE_URL required');
const temp=output+'.'+randomUUID()+'.tmp';
const pool=new pg.Pool({connectionString:process.env.DATABASE_URL});
let success=false, ownedTemp=false;
try {
  // Keep both the staged file and the final hard link private on POSIX.
  let stage:Stage;
  if(process.platform==='win32') {
    stage=await windowsStage(output);
  } else {
    const file=await open(temp,'wx',0o600);
    ownedTemp=true;
    stage={
      write:line=>file.write(line),
      publish:async()=>{await file.sync();await link(temp,output);},
      close:()=>file.close(),
    };
  }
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
            hash.update(line); await stage.write(line); count++;
          }
          if(rows.rowCount!<100) break;
        }
        await client.query('CLOSE backup_rows');
      }
      await client.query('COMMIT');
      await stage.publish(); success=true;
      console.log(JSON.stringify({rows:count,sha256:hash.digest('hex'),format:'agentops-database-jsonl-v1'}));
    } catch(error) {await client.query('ROLLBACK');throw error;}
    finally {client.release();}
  } finally {await stage.close();}
} catch {
  console.error('Backup failed; check database access and choose a new output file.');
  process.exitCode=1;
} finally {
  if(ownedTemp) await unlink(temp).catch(()=>{});
  await pool.end();
  if(!success) process.exitCode=1;
}
