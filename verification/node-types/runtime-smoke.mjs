// Synthetic runtime behavior only: no real credentials, network, DB or ACL.
import assert from 'node:assert/strict';
import { open, link, unlink, readFile, readdir, mkdtemp, rm } from 'node:fs/promises';
import { randomUUID, createHash } from 'node:crypto';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { Readable } from 'node:stream';
import { tmpdir } from 'node:os';
import { join, isAbsolute } from 'node:path';
import { pathToFileURL, fileURLToPath } from 'node:url';
import http from 'node:http';

const dir = await mkdtemp(join(tmpdir(),'agentops-node-smoke-'));
try {
  const path = join(dir,`a ${randomUUID()}.tmp`);
  const dest = join(dir,'published.jsonl');
  const file = await open(path,'wx',0o600);
  try { await file.writeFile('abc'); await file.sync(); }
  finally { await file.close(); }
  await assert.rejects(open(path,'wx'),{code:'EEXIST'});
  await link(path,dest);
  await assert.rejects(link(path,dest),{code:'EEXIST'});
  await unlink(path);
  assert.deepEqual(await readdir(dir),['published.jsonl']);
  const content = await readFile(dest,'utf8');
  assert.equal(content,'abc');
  assert.equal(createHash('sha256').update(content).digest('hex'),
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
  assert.ok(isAbsolute(fileURLToPath(pathToFileURL(dest))));
  assert.equal(fileURLToPath(pathToFileURL(dest)),dest);
  const request = new Request('http://localhost.invalid/', {method:'POST',body:Readable.toWeb(Readable.from([Buffer.from('abc')])),duplex:'half'});
  assert.equal(await request.text(),'abc');
  assert.equal(typeof http.createServer,'function'); // no listen() or socket
  const bytes = new TextEncoder().encode('abc');
  assert.equal(Buffer.from(await crypto.subtle.digest('SHA-256',bytes)).toString('hex'),
    'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
  assert.equal(new TextDecoder('utf-8',{fatal:true}).decode(bytes),'abc');
  assert.throws(() => new TextDecoder('utf-8',{fatal:true}).decode(Uint8Array.of(255)),TypeError);
  assert.deepEqual(await Response.json({ok:true}).json(),{ok:true});
  assert.equal(AbortSignal.timeout(1000).aborted,false);
  const envPath = join(dir,'fixture.env');
  const envFile = await open(envPath,'wx');
  try { await envFile.writeFile('AGENTOPS_SMOKE=synthetic\n'); } finally { await envFile.close(); }
  const child = spawn(process.execPath,[`--env-file=${envPath}`,'-e','process.stdout.write(process.env.AGENTOPS_SMOKE || "")'],
    {timeout:10000,stdio:['ignore','pipe','pipe'],env:process.platform === 'win32' ? {SystemRoot:process.env.SystemRoot,WINDIR:process.env.WINDIR} : {}});
  let out = ''; child.stdout.setEncoding('utf8'); child.stdout.on('data',chunk => {out+=chunk;});
  const [code] = await once(child,'close');
  assert.equal(code,0); assert.equal(out,'synthetic');
  // Behavioral negative control: wrong content cannot pass the stream oracle.
  const wrong = new Request('http://localhost.invalid/', {method:'POST',body:Readable.toWeb(Readable.from([Buffer.from('wrong')])),duplex:'half'});
  const wrongText = await wrong.text();
  assert.throws(() => assert.equal(wrongText,'abc'),assert.AssertionError);
  console.log(`Runtime API smoke passed on Node ${process.versions.node} (${process.platform}); synthetic only.`);
} finally { await rm(dir,{recursive:true,force:true}); }
