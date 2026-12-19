// Uses only a fresh, owned PostgreSQL cluster on a temporary loopback port.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { mkdtempSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:net";
import { once } from "node:events";
import { tmpdir } from "node:os";
import { isAbsolute, join } from "node:path";
import pg from "pg";
import { migrate } from "../../scripts/migrate.ts";
import { event, seed } from "../../services/api/tests/helpers.ts";
import { tcpDatabase } from "../../services/api/src/database.ts";
import { snapshotApi, verifyReadOnly } from "../../services/dashboard/local-snapshot/listen.ts";

const bin=process.argv[2];
if(process.argv.length!==3 || !isAbsolute(bin??"")) throw Error("absolute PostgreSQL bin directory required");
const root=mkdtempSync(join(tmpdir(),"agentops-listener-native-")), data=join(root,"data");
const password=randomBytes(24).toString("hex"), pgUser="snapshot_fixture_admin", db="dashboard_listener_fixture_test";
const passfile=join(root,"password");
const reserver=createServer();
reserver.listen(0,"127.0.0.1");
await once(reserver,"listening");
const port=reserver.address().port;
await new Promise(resolve=>reserver.close(resolve));
const pgBin=(name,args)=>execFileSync(join(bin,name+(process.platform==="win32"?".exe":"")),args,
  {env:{PATH:process.env.PATH,HOME:root,TMPDIR:root,LANG:"C"},stdio:"ignore",timeout:60_000,windowsHide:true});
const config={host:"127.0.0.1",port,user:pgUser,password,ssl:false,max:1,connectionTimeoutMillis:2000,query_timeout:5500};
let admin, writer, reader, unguarded, ownedServerStarted=false;
try {
  writeFileSync(passfile,password+"\n",{mode:0o600,flag:"wx"});
  pgBin("initdb",["-D",data,"-U",pgUser,"--pwfile="+passfile,"--auth-host=scram-sha-256",
    "--auth-local=scram-sha-256","--no-locale","-E","UTF8"]);
  rmSync(passfile);
  pgBin("pg_ctl",["-D",data,"-l",join(root,"server.log"),"-w","-t","25","-o",
    "-h 127.0.0.1 -p "+port+" -c unix_socket_directories='' -c max_connections=12", "start"]);
  ownedServerStarted=true;
  admin=new pg.Client({...config,database:"postgres"});
  await admin.connect();
  const {rows:[identity]}=await admin.query("SELECT current_setting('data_directory') AS dir,host(inet_server_addr()) AS host,inet_server_port() AS port,version() AS engine");
  assert.equal(realpathSync(identity.dir),realpathSync(data));
  assert.deepEqual([identity.host,identity.port],["127.0.0.1",port]);
  await admin.query("CREATE DATABASE "+db);
  writer=new pg.Pool({...config,database:db});
  await migrate(writer);
  const savedEnv=process.env.ENVIRONMENT,savedUrl=process.env.DATABASE_URL;
  process.env.ENVIRONMENT="test";
  process.env.DATABASE_URL="postgresql://127.0.0.1:"+port+"/"+db;
  try { await seed(writer); }
  finally {
    if(savedEnv===undefined) delete process.env.ENVIRONMENT;else process.env.ENVIRONMENT=savedEnv;
    if(savedUrl===undefined) delete process.env.DATABASE_URL;else process.env.DATABASE_URL=savedUrl;
  }
  const fixture=event({occurred_at:"2026-11-15T05:00:00.000Z"});
  const {rows:[inserted]}=await writer.query("SELECT ingest_events($1::jsonb,$2::uuid,true,true) AS ingest",
    [JSON.stringify([fixture]),fixture.device_id]);
  assert.equal(inserted.ingest[0].status,"accepted");

  // Same fixture role deliberately used on both writer and reader connection:
  // native default/transaction constraints, not role privileges, deny writing.
  reader=new pg.Pool({...config,database:db,options:"-c default_transaction_read_only=on -c statement_timeout=4500"});
  const first=await reader.connect();
  try {
    await verifyReadOnly(first);
    await assert.rejects(first.query("CREATE TABLE snapshot_should_not_exist (n int)"),{code:"25006"});
  } finally { first.release(); }
  let guarded=0;
  const fixed=()=>new Date("2026-11-15T07:00:00.000Z");
  const digest=createHash("sha256").update("fixture-native-source-token").digest("hex");
  const handle=snapshotApi(tcpDatabase(reader,async client=>{await verifyReadOnly(client);guarded++;}),digest,fixed);
  const query=new URLSearchParams({from:"2026-10-31T17:00:00.000Z",to:"2026-11-30T17:00:00.000Z",
    metric:"api_equivalent",group_by:"model",timezone:"Asia/Ho_Chi_Minh",page:"1"});
  const request=kind=>({method:"GET",target:"/v1/dashboard/"+kind+"?"+query,address:"127.0.0.1",
    headers:{host:"127.0.0.1:8789",authorization:"Bearer fixture-native-source-token"}});
  const usage=await handle(request("usage")), costs=await handle(request("costs"));
  assert.equal(usage.status,200);assert.equal(costs.status,200);
  assert.equal((await usage.json()).totals.usage_events,"1");
  assert.equal((await costs.json()).rows[0].priced_events,"1");
  assert.equal(guarded,2);
  assert.equal((await handle(request("projects"))).status,404);
  assert.equal(guarded,2);
  unguarded=new pg.Pool({...config,database:db,options:"-c default_transaction_read_only=off"});
  const wrong=snapshotApi(tcpDatabase(unguarded,verifyReadOnly),digest,fixed);
  assert.equal((await wrong(request("usage"))).status,503);
  assert.equal((await writer.query("SELECT to_regclass('public.snapshot_should_not_exist') AS name")).rows[0].name,null);
  console.log(JSON.stringify({engine:identity.engine,reports:2,server_read_only_write_denial:true,
    wrong_default_gate:true,owned_synthetic_cluster:true,windows_vault_read:false,listener_port_opened:false}));
} finally {
  await Promise.allSettled([admin?.end(),writer?.end(),reader?.end(),unguarded?.end()]);
  if(ownedServerStarted) pgBin("pg_ctl",["-D",data,"-m","fast","-w","-t","25","stop"]);
  rmSync(root,{recursive:true,force:true});
}
