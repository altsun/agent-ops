import http from 'node:http';
import {Readable} from 'node:stream';
import pg from 'pg';
import {createHandler, type Env} from './index.js';

export function startLocal(port = Number(process.env.PORT??8787)) {
if(!['development','test','production'].includes(process.env.ENVIRONMENT??''))
  throw new Error('Local TCP server requires ENVIRONMENT=development|test|production');
if(!process.env.DATABASE_URL || !process.env.TOKEN_REGISTRY)
  throw new Error('DATABASE_URL and TOKEN_REGISTRY required');
const pool=new pg.Pool({connectionString:process.env.DATABASE_URL,
  options:'-c statement_timeout=15000'});
const handler=createHandler({query:async (sql,params)=>(await pool.query(sql,params)).rows});
const env={DATABASE_URL:process.env.DATABASE_URL,TOKEN_REGISTRY:process.env.TOKEN_REGISTRY,
  ENVIRONMENT:process.env.ENVIRONMENT} as Env;
const server=http.createServer(async (req,res)=>{
  try {
    const init: RequestInit & {duplex?:string}={method:req.method,
      headers:req.headers as Record<string,string>};
    if(req.method!=='GET' && req.method!=='HEAD') {
      init.body=Readable.toWeb(req) as ReadableStream; init.duplex='half';
    }
    const result=await handler(new Request(`http://127.0.0.1${req.url}`,init),env);
    res.writeHead(result.status,Object.fromEntries(result.headers));
    res.end(Buffer.from(await result.arrayBuffer()));
  } catch {res.writeHead(500); res.end();}
});
server.listen(port,'127.0.0.1');
return {server, close:async()=>{
  await new Promise<void>((resolve,reject)=>server.close(error=>error?reject(error):resolve()));
  await pool.end();
}};
}
if(process.argv[1]?.replaceAll('\\','/').endsWith('/services/api/src/local.ts')) {
  const local=startLocal();
  console.log('Local API listening');
  for(const signal of ['SIGTERM','SIGINT']) process.on(signal,()=>{void local.close();});
}
