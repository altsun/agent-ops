import assert from 'node:assert/strict';
import test from 'node:test';
import { createHandler } from '../../services/dashboard/site/api/dashboard.mjs';
import { createHandler as worker } from '../../services/dashboard/worker.mjs';
import { env, context } from './fixtures.mjs';

const base = 'https://fixture.example.test';
const req = path => new Request(base+path);
const when = () => new Date('2026-12-31T17:00:00Z');
const handle = createHandler(when);
const exact = worker({clock:when,transport:()=>assert.fail('Cloudflare synthetic mode must not call transport')});

test('isolated Web Handler uses existing UI and response headers, including pagination', async () => {
  for (const path of ['/', '/?group=day&month=2026-11', '/?group=project&usage_page=2&cost_page=2', '/?group=model&month=2026-10']) {
    const direct = handle(req(path));
    const rewritten = handle(req('/api/dashboard'+path.slice(1)));
    const reference = await exact(req(path), {...env,DASHBOARD_MODE:'synthetic'}, context);
    assert.equal(direct.status, reference.status);
    assert.deepEqual([...direct.headers],[...reference.headers]);
    assert.deepEqual([...rewritten.headers],[...direct.headers]);
    assert.equal(rewritten.status,direct.status);
    const body = await direct.text();
    assert.equal(body, await reference.text());
    assert.equal(body, await rewritten.text());
  }
});

test('fixture mode is invariant to forged identity, data-origin headers and config-like query inputs', async () => {
  const ordinary = handle(req('/'));
  const withHeaders = handle(new Request(base+'/',{headers:{
    authorization:'Bearer synthetic-fake-fixture', 'cf-access-authenticated-user-email':'example@example.test',
    'x-vercel-forwarded-for':'192.0.2.1', 'x-forwarded-host':'untrusted.example.test',
  }}));
  assert.equal(await withHeaders.text(), await ordinary.text());
  for (const query of ['mode=live','token=test','group=day&group=model','month=2026-12&month=2026-11'])
    assert.equal(handle(req('/?'+query)).status,400);
});

test('invalid runtime clock fails closed without throwing implementation data', async () => {
  const unavailable = createHandler(()=>{ throw Error('fixture internal detail'); })(req('/'));
  assert.equal(unavailable.status,503);
  assert.equal(unavailable.headers.get('cache-control'),'private, no-store');
  assert.doesNotMatch(await unavailable.text(),/internal detail/);
});
