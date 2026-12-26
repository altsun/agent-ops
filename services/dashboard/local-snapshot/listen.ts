import http from "node:http";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { readFileSync, statSync } from "node:fs";
import { isAbsolute, resolve } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import { parseEnv } from "node:util";
import pg, { type Pool, type PoolClient, type PoolConfig } from "pg";
import { createHandler } from "../../api/src/index.js";
import { beginReadOnlyDashboardTransaction, tcpDatabase, type Database } from "../../api/src/database.js";
import { createSnapshotSourceAdmission, SOURCE_HOST, SOURCE_PORT } from "./source-policy.mjs";

const repoPython=fileURLToPath(new URL("../../../.venv/Scripts/python.exe",import.meta.url));
const vaultScript="import re,sys; from keyring.backends.Windows import WinVaultKeyring; " +
  "v=WinVaultKeyring().get_password('agentops','dashboard:snapshot-publisher'); " +
  "sys.exit(1) if not v or not re.fullmatch(r'[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]',v) else sys.stdout.write(v)";
const cipher="sha256";

function sourceBearerDigest(): string {
  if(process.platform!=="win32") throw Error("windows_vault_required");
  // Native Vault output is used solely in this pipe and is never printed.
  const raw=execFileSync(repoPython,["-I","-c",vaultScript],{
    stdio:["ignore","pipe","ignore"],timeout:5000,maxBuffer:1024,windowsHide:true,
  });
  try {
    if(raw.length!==43) throw Error("snapshot_source_credential_invalid");
    return createHash(cipher).update(raw).digest("hex");
  } finally { raw.fill(0); }
}

export function productionReadPoolConfig(env: {ENVIRONMENT?: string; DATABASE_URL?: string}): PoolConfig {
  try {
    if(env.ENVIRONMENT!=="production") throw Error();
    const url=new URL(env.DATABASE_URL??"");
    if(!["postgres:","postgresql:"].includes(url.protocol) ||
        url.hostname.length>253 ||
        !/^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+neon\.tech$/i.test(url.hostname) ||
        (url.port!=="" && url.port!=="5432") || url.hash ||
        url.searchParams.getAll("sslmode").length!==1 || url.searchParams.get("sslmode")!=="verify-full" ||
        [...url.searchParams.keys()].some(key=>key!=="sslmode"))
      throw Error();
    const database=decodeURIComponent(url.pathname.slice(1)), user=decodeURIComponent(url.username),
      password=decodeURIComponent(url.password);
    if(!/^[A-Za-z0-9_.-]{1,63}$/.test(database) || /_test$/i.test(database) ||
        !user || !password || [user,password].some(v=>v.includes("\0"))) throw Error();

    // Parse and explicitly pass fields: the URI never controls pg startup/TLS
    // options, listener address, pool size, timeouts, or a database fallback.
    return {host:url.hostname,port:5432,database,user,password,
      ssl:{rejectUnauthorized:true,servername:url.hostname},
      application_name:"agentops-snapshot-source",
      max:1,connectionTimeoutMillis:2000,query_timeout:5500,idleTimeoutMillis:1000};
  } catch {
    throw Error("production_neon_verify_full_required");
  }
}

export async function verifyReadOnly(client: Pick<PoolClient,"query">): Promise<void> {
  const result=await client.query("SELECT current_setting('transaction_read_only') AS readonly_actual");
  if(result.rows.length!==1 || result.rows[0]?.readonly_actual!=="on") throw Error("snapshot_source_not_read_only");
}

export async function probeSnapshotReadOnly(pool: Pick<Pool,"connect">): Promise<void> {
  const client=await pool.connect();
  let broken=false;
  try {
    await beginReadOnlyDashboardTransaction(client,verifyReadOnly);
  } catch (error) {
    broken=true;
    throw error;
  } finally {
    try { await client.query("ROLLBACK"); }
    catch {
      broken=true;
      throw Error("snapshot_source_probe_rollback");
    } finally { client.release(broken); }
  }
}

export function snapshotApi(database: Database, hash: string, clock = () => new Date()) {
  if(!/^[a-f0-9]{64}(?![\s\S])/.test(hash) || !database.dashboardQuery)
    throw Error("snapshot_source_invalid_adapter");
  const isolated={
    query:async()=>{throw Error("snapshot_source_legacy_query_denied");},
    dashboardQuery:database.dashboardQuery,
  };
  const env={DATABASE_URL:"",ENVIRONMENT:"production" as const,
    TOKEN_REGISTRY:JSON.stringify([{hash,device_id:null,scopes:["dashboard:read"],revoked:false}])};
  return createSnapshotSourceAdmission((req: Request, now: Date)=>
    createHandler(isolated,()=>now)(req,env),clock);
}

export function assertNoPgStartupOptions(env: {PGOPTIONS?: string}): void {
  // pg reads PGOPTIONS even when PoolConfig omits "options". Do not inherit
  // settings that may be rejected by a pooler or affect the source session.
  if(env.PGOPTIONS) throw Error("snapshot_source_ambient_pgoptions");
}

async function serve(configPath: string) {
  if(process.platform!=="win32" || !isAbsolute(configPath)) throw Error("windows_source_config_required");
  const file=statSync(configPath);
  if(!file.isFile() || file.size>65_536) throw Error("snapshot_source_config_size");
  assertNoPgStartupOptions(process.env);
  const config=productionReadPoolConfig(parseEnv(readFileSync(configPath,"utf8")));
  const hash=sourceBearerDigest();
  const pool=new pg.Pool(config);
  // Unused idle-client errors never disclose connection details through Node.
  pool.on("error",()=>{});
  try {
    await probeSnapshotReadOnly(pool);
    const handle=snapshotApi(tcpDatabase(pool,verifyReadOnly),hash);
    const server=http.createServer({maxHeaderSize:8192,requestTimeout:6500,headersTimeout:2500},
      async (req,res)=>{
        try {
          if (req.headersDistinct.host?.length!==1 || (req.headersDistinct.authorization?.length??0)>1) {
            res.writeHead(400,{"Cache-Control":"private, no-store",Connection:"close"});
            res.end();
            return;
          }
          const result=await handle({method:req.method,target:req.url,headers:req.headers,
            address:req.socket.remoteAddress});
          const bytes=Buffer.from(await result.arrayBuffer());
          res.writeHead(result.status,{...Object.fromEntries(result.headers),Connection:"close"});
          res.end(bytes);
        } catch {
          res.writeHead(503,{"Cache-Control":"private, no-store",Connection:"close"});
          res.end();
        }
      });
    await new Promise<void>((resolve,reject)=>{
      server.once("error",reject);
      server.listen(SOURCE_PORT,SOURCE_HOST,()=>{
        server.removeListener("error",reject);
        resolve();
      });
    });
    server.on("error",()=>{process.exitCode=1;server.close(()=>{void pool.end();});});
    for(const signal of ["SIGINT","SIGTERM"]) process.once(signal,()=>{
      server.close(()=>{void pool.end();});
    });
    console.log("Agent Ops snapshot read-only listener ready on 127.0.0.1:8789");
  } catch {
    await pool.end();
    throw Error("snapshot_source_startup");
  }
}

if(process.argv[1] && pathToFileURL(resolve(process.argv[1])).href===import.meta.url) {
  try {
    if(process.argv.length!==4 || process.argv[2]!=="--source-config" || !process.argv[3])
      throw Error("snapshot_source_arguments");
    await serve(process.argv[3]);
  } catch {
    console.error("Agent Ops snapshot source did not start. Check Windows Vault, isolated port 8789 and verified read-only database configuration.");
    process.exitCode=1;
  }
}
