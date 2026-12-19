// Finite exhaustive request-state abstraction plus a dependency-closure check.
import { strict as assert } from 'node:assert';
import { mkdtempSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { pathToFileURL } from 'node:url';

const base = 'https://dashboard.example.test';
const clock = () => new Date('2026-12-31T17:00:00Z');
const source = new URL('../../services/dashboard/site/', import.meta.url);
const text = name => readFileSync(new URL(name, source), 'utf8');
const entry = 'api/dashboard.mjs';
const manifest = {
  [entry]: ['../view.mjs'],
  'view.mjs': ['./window.mjs'],
  'window.mjs': [],
  'vercel.json': null,
  'public/robots.txt': null,
};

function inspect(file, contents) {
  const imports = [...contents.matchAll(/^import .* from "([^"]+)";$/gm)].map(m => m[1]);
  assert.deepEqual(imports, manifest[file], 'unexpected dependency');
  assert.doesNotMatch(contents, /\b(?:fetch\s*\(|XMLHttpRequest|WebSocket|EventSource|process|globalThis|eval|new\s+Function|require\s*\(|import\s*\(|DASHBOARD_REPORT_(?:ORIGIN|TOKEN))\b|\b(?:fetch|require|import)\s*\(/, 'unexpected ambient capability');
}

const config = JSON.parse(text('vercel.json'));
assert.deepEqual(config, {
  framework: null, fluid: true, installCommand: '', buildCommand: '',
  outputDirectory: 'public', rewrites: [{ source: '/', destination: '/api/dashboard' }],
}, 'only local root rewrite and no build hooks');
assert.equal(text('public/robots.txt'), 'User-agent: *\nDisallow: /\n');

const bundle = mkdtempSync(join(tmpdir(), 'agent-ops-vercel-check-'));
for (const [file, imports] of Object.entries(manifest)) {
  const contents = text(file);
  if (imports) inspect(file, contents);
  const target = join(bundle, file);
  mkdirSync(dirname(target), {recursive:true});
  writeFileSync(target, contents);
}
assert.deepEqual(readdirSync(join(bundle,'public')), ['robots.txt']);
assert.deepEqual(readdirSync(join(bundle,'api')), ['dashboard.mjs']);

const methods = ['GET','POST','HEAD','OPTIONS'];
const routes = [['/',true],['/api/dashboard',true],['/api/dashboard/',false],['/api/events',false],['/dashboard',false]];
// Approved cases are tagged specification witnesses, deliberately not taken
// from dashboardPage(), monthOptions(), or filter(). Civil time is ICT UTC+7.
const groups = [['',true],['group=model',true],['group=project',true],['group=day',true],['group=toString',false]];
const months = [['',true],['month=2027-01',true],['month=2026-12',true],['month=2026-11',true],['month=2026-10',false]];
const pages = key => ['', key+'=1', key+'=2', key+'=9999999999', key+'=10000000000', key+'=01', key+'=1%0A']
  .map((q,i)=>[q,i<4]);
const extra = [['',true],['group=model&group=day',false],['usage_page=1&usage_page=2',false],['origin=https://fake.invalid',false]];
const statusText = {400:'Bộ lọc không hợp lệ.',404:'Không tìm thấy trang.',405:'Phương thức không được hỗ trợ.'};
const headers = {
  'content-type': 'text/html; charset=utf-8', 'cache-control': 'private, no-store',
  'referrer-policy': 'no-referrer', 'x-content-type-options': 'nosniff', 'x-frame-options': 'DENY',
  'x-robots-tag': 'noindex, nofollow',
  'content-security-policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
};
const counts = {200:0,400:0,404:0,405:0};
const toURL = (route,pairs) => base + route + (pairs.length ? '?' + pairs.join('&') : '');
const noNetwork = globalThis.fetch;
let fetches=0;
globalThis.fetch = () => { fetches++; throw Error('unexpected network'); };

async function compare(handler, method, url, expect) {
  // No actual headers or body can be inspected by the implementation: requesting
  // either is a capability violation, independent of any response assertions.
  const req = {method,url,
    get headers() { throw Error('unexpected header access'); },
    get body() { throw Error('unexpected body access'); }};
  const response = await handler(req);
  assert.equal(response.status,expect,method+' '+url);
  assert.deepEqual(Object.fromEntries(response.headers),headers);
  const body = await response.text();
  if (expect===200) {
    assert.match(body, /Dữ liệu giả lập/);
    assert.doesNotMatch(body, /Báo cáo đã nhận|<script|fake\.invalid/);
  } else assert.equal(body, statusText[expect]);
  assert.equal(fetches,0,'network called');
}
try {
  const {createHandler}=await import(pathToFileURL(join(bundle,entry)));
  const handle=createHandler(clock);
  for (const method of methods) for (const route of routes) for (const group of groups)
  for (const month of months) for (const usage of pages('usage_page')) for (const cost of pages('cost_page'))
  for (const x of extra) {
    const choices=[group,month,usage,cost,x];
    const expect=method!=='GET'?405:!route[1]?404:choices.every((item)=>item[1])?200:400;
    await compare(handle,method,toURL(route[0],choices.map(item=>item[0]).filter(Boolean)),expect);
    counts[expect]++;
  }
  for (const [code, count] of Object.entries(counts)) assert.ok(count>0,'reachable '+code);
  const workspaceEntry=await import(new URL(entry,source));
  const attachment = await workspaceEntry.default.fetch(new Request(base));
  assert.equal(attachment.status,200,'actual default Web Handler positive witness');

  const cases=[
    ['request.method !== "GET"', 'false', 'POST','/',405],
    ['url.pathname !== "/" && url.pathname !== "/api/dashboard"', 'false','GET','/api/events',404],
    ['filter(url, clock())','filter(new URL("/", url), clock())','GET','/?group=toString',400],
    ['synthetic(view), "synthetic"','synthetic(view), "live"','GET','/',200],
  ];
  for (const [i,[old,mutated,method,url,expected]] of cases.entries()) {
    assert.ok(text(entry).includes(old));
    const candidate=text(entry).replace(old,mutated);
    const out=join(bundle,'api','mutant-'+i+'.mjs');
    writeFileSync(out,candidate);
    const {createHandler:make}=await import(pathToFileURL(out));
    await assert.rejects(compare(make(clock),method,base+url,expected),assert.AssertionError);
  }
  assert.throws(()=>inspect(entry,text(entry)+'\nimport { request } from "node:https";'),/unexpected dependency/);
  assert.throws(()=>inspect(entry,text(entry)+'\nfetch("https://fake.invalid");'),/unexpected ambient capability/);
  console.log('Vercel fixture dashboard:',counts,'; 6 rejected negative controls; isolated bundle loaded.');
} finally {
  globalThis.fetch=noNetwork;
  rmSync(bundle,{recursive:true,force:true});
}
