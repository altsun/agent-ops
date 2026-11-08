import assert from 'node:assert/strict';
import {spawn} from 'node:child_process';
import {mkdtemp, mkdir, rm, readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join, resolve} from 'node:path';
import {createInterface} from 'node:readline';

// Synthetic fixtures only; never send these through the production telemetry envelope.
const plugin = process.argv[2];
if (!plugin) {
  console.error('Usage: npm run eval:context-mode -- <context-mode plugin directory>');
  process.exit(2);
}
const server = resolve(plugin, 'server.mjs');
const version = JSON.parse(await readFile(resolve(plugin, 'package.json'), 'utf8')).version;
const root = await mkdtemp(join(tmpdir(), 'context-mode-eval-'));
const clients = [];
const results = [];

async function connect(workspace) {
  const cwd = join(root, workspace);
  const home = join(root, 'home');
  await mkdir(cwd, {recursive: true});
  await mkdir(home, {recursive: true});
  // Whitelist environment variables so credentials and user configuration are not inherited.
  const env = Object.fromEntries(['PATH', 'Path', 'SystemRoot', 'WINDIR', 'COMSPEC',
    'PATHEXT'].filter(k => process.env[k]).map(k => [k, process.env[k]]));
  Object.assign(env, {HOME: home, USERPROFILE: home, APPDATA: home, LOCALAPPDATA: home,
    XDG_CONFIG_HOME: home, XDG_DATA_HOME: home, XDG_CACHE_HOME: home,
    CODEX_HOME: join(home, '.codex'), TEMP: root, TMP: root, TMPDIR: root});
  const child = spawn(process.execPath, [server, '--agent', 'codex'],
    {cwd, env, stdio: ['pipe', 'pipe', 'pipe']});
  let id = 0;
  const pending = new Map();
  // Drain stderr without recording paths or incidental plugin diagnostics.
  child.stderr.resume();
  const lines = createInterface({input: child.stdout});
  const rejectAll = error => {
    for (const p of pending.values()) { clearTimeout(p.timer); p.reject(error); }
    pending.clear();
  };
  child.on('error', rejectAll);
  child.on('exit', () => rejectAll(new Error('MCP server exited')));
  lines.on('line', line => {
    let message;
    try { message = JSON.parse(line); } catch { return; }
    const p = pending.get(message.id);
    if (!p) return;
    pending.delete(message.id);
    clearTimeout(p.timer);
    if (message.error) p.reject(new Error(message.error.message));
    else p.resolve(message.result);
  });
  function request(method, params) {
    return new Promise((resolveResult, reject) => {
      const requestId = ++id;
      const timer = setTimeout(() => {
        pending.delete(requestId);
        reject(new Error(`MCP timeout: ${method}`));
      }, 30000);
      pending.set(requestId, {resolve: resolveResult, reject, timer});
      child.stdin.write(JSON.stringify({jsonrpc: '2.0', id: requestId, method, params}) + '\n');
    });
  }
  const client = {request, child, lines};
  clients.push(client);
  await request('initialize', {protocolVersion: '2024-11-05', capabilities: {},
    clientInfo: {name: 'synthetic-context-mode-eval', version: '1'}});
  child.stdin.write(JSON.stringify({jsonrpc: '2.0', method: 'notifications/initialized'}) + '\n');
  return client;
}
const body = result => (result.content ?? []).filter(c => c.type === 'text')
  .map(c => c.text).join('\n');
async function call(client, name, args) {
  return client.request('tools/call', {name, arguments: args});
}
async function check(name, fn) {
  const start = performance.now();
  try {
    await fn();
    results.push({name, pass: true, ms: Math.round(performance.now() - start)});
  } catch (error) {
    results.push({name, pass: false, error: error.message,
      ms: Math.round(performance.now() - start)});
  }
}
try {
  const a = await connect('workspace-a');
  await check('tool-contract', async () => {
    const {tools} = await a.request('tools/list', {});
    for (const name of ['ctx_execute', 'ctx_search', 'ctx_batch', 'ctx_resume']) {
      assert.ok(tools.some(t => t.name === name), `Missing ${name}`);
    }
  });
  await check('execute-exact-answer', async () => {
    const r = await call(a, 'ctx_execute', {language: 'javascript',
      code: 'console.log("SYNTHETIC_SUM=" + [2,3,5].reduce((a,b)=>a+b,0))'});
    assert.ok(!r.isError);
    assert.match(body(r), /SYNTHETIC_SUM=10/);
  });
  await check('execution-error-visible', async () => {
    const r = await call(a, 'ctx_execute', {language: 'javascript',
      code: 'throw new Error("SYNTHETIC_FAILURE_719")'});
    assert.match(body(r), /SYNTHETIC_FAILURE_719/);
  });
  await check('invalid-arguments-rejected', async () => {
    try {
      const r = await call(a, 'ctx_execute', {language: 'javascript'});
      assert.equal(r.isError, true, 'Missing code must be rejected');
    } catch (error) {
      if (error.code === 'ERR_ASSERTION') throw error;
      assert.match(error.message, /code|required|invalid/i);
    }
  });
  await check('batch-recall', async () => {
    const r = await call(a, 'ctx_batch', {
      commands: ['echo SYNTHETIC_BATCH_MAPLE_418', 'echo SYNTHETIC_BATCH_CEDAR_925'],
      queries: ['SYNTHETIC_BATCH_MAPLE_418', 'SYNTHETIC_BATCH_CEDAR_925']});
    assert.ok(!r.isError);
    assert.match(body(r), /SYNTHETIC_BATCH_MAPLE_418/);
    assert.match(body(r), /SYNTHETIC_BATCH_CEDAR_925/);
  });
  await check('large-output-bounded', async () => {
    const r = await call(a, 'ctx_execute', {language: 'javascript',
      code: 'for(let i=0;i<6000;i++) console.log(i===3179 ? "SYNTHETIC_NEEDLE_ORCHID_719 status=failed" : `SYNTHETIC_ROW_${i} ${"x".repeat(120)}`)',
      intent: 'SYNTHETIC_NEEDLE_ORCHID_719'});
    assert.ok(!r.isError);
    assert.ok(body(r).length < 80000, 'Output exceeded 80k characters');
  });
  await check('indexed-output-recall', async () => {
    const r = await call(a, 'ctx_search', {queries: ['SYNTHETIC_NEEDLE_ORCHID_719']});
    assert.ok(!r.isError);
    assert.match(body(r), /SYNTHETIC_NEEDLE_ORCHID_719 status=failed/);
  });
  await check('workspace-isolation', async () => {
    const b = await connect('workspace-b');
    const r = await call(b, 'ctx_search', {queries: ['SYNTHETIC_NEEDLE_ORCHID_719']});
    assert.ok(!r.isError);
    assert.doesNotMatch(body(r), /SYNTHETIC_NEEDLE_ORCHID_719 status=failed/);
  });
  await check('resume-empty-session', async () => {
    const r = await call(a, 'ctx_resume', {});
    assert.ok(!r.isError);
    assert.ok(body(r).length > 0);
  });
} catch (error) {
  results.push({name: 'harness', pass: false, error: error.message});
} finally {
  await Promise.all(clients.map(async ({child, lines}) => {
    lines.close();
    if (child.exitCode === null) {
      const exited = new Promise(resolveExit => child.once('exit', resolveExit));
      child.kill();
      await exited;
    }
  }));
  await rm(root, {recursive: true, force: true});
}
console.log(JSON.stringify({synthetic: true, pluginVersion: version, results,
  passed: results.filter(r => r.pass).length, total: results.length}, null, 2));
process.exitCode = results.some(r => !r.pass) ? 1 : 0;
