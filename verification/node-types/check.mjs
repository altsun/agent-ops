import assert from 'node:assert/strict';
import { readFileSync, realpathSync } from 'node:fs';
import { createRequire } from 'node:module';
import { relative, isAbsolute, join, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

// Adapted from altsun/manga-reader verification/node-types/check.mjs and
// altsun/healthtracker-front-end verification/dependabot/check.mjs:
// stable version parsing, independent tuple oracle, installed evidence, and
// normalize BEFORE mutating LF/CRLF configuration. No third-party imports.
const root = fileURLToPath(new URL('../../', import.meta.url));
const name = '@types/node';
const majorRule = 'version-update:semver-major';
const baseline = 22;
const script = 'node verification/node-types/check.mjs --installed && node verification/node-types/runtime-smoke.mjs';
const normalize = text => text.replace(/\r\n/g, '\n');
const read = path => readFileSync(join(root, path), 'utf8');
const stable = value => {
  assert.equal(typeof value, 'string');
  assert.match(value, /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$/);
  const parts = value.split('.').map(Number);
  assert.ok(parts.every(Number.isSafeInteger));
  return parts;
};
function checkTuple(s, omit = '') {
  const [major, minor] = stable(s.runtime);
  const [typesMajor, typesMinor] = stable(s.pin);
  stable(s.locked);
  if (omit !== 'runtime') assert.equal(major, baseline, 'runtime major');
  if (omit !== 'floor') assert.ok(minor >= 12, 'runtime below 22.12');
  if (omit !== 'major') assert.equal(typesMajor, baseline, 'types major');
  if (omit !== 'peer-floor') assert.ok(typesMinor >= 12, 'types below Vite peer floor');
  if (omit !== 'root') assert.equal(s.lockPin, s.pin, 'lock importer drift');
  if (omit !== 'lock') assert.equal(s.locked, s.pin, 'lock resolution drift');
  if (s.installed && omit !== 'installed') assert.equal(s.actualTypes, s.locked, 'installed types drift');
}

// A deliberately narrow config reader. Changes to schedules, scopes or rules
// require review instead of silently accepting a different policy.
const expectedConfig = `version: 2
updates:
  - package-ecosystem: "npm"
    directory: "/"
    schedule:
      interval: "cron"
      cronjob: "0 1 * * *"
    ignore:
      - dependency-name: "@types/node"
        update-types: ["version-update:semver-major"]
  - package-ecosystem: "uv"
    directory: "/"
    schedule:
      interval: "cron"
      cronjob: "0 1 * * *"
  - package-ecosystem: "github-actions"
    directory: "/"
    schedule:
      interval: "cron"
      cronjob: "0 1 * * *"`;
function checkConfig(text) {
  const value = normalize(text).replace(/\n$/, '');
  assert.equal(value, expectedConfig, 'Dependabot policy changed; review required');
  return JSON.parse(value.split('update-types: ')[1].split('\n')[0]);
}
function jobLines(text, name) {
  const lines = normalize(text).split('\n');
  assert.equal(lines.filter(l => l === 'jobs:').length, 1);
  const jobs = lines.slice(lines.indexOf('jobs:') + 1);
  const header = `  ${name}:`;
  assert.equal(jobs.filter(l => l === header).length, 1, `missing/duplicate job ${name}`);
  const rest = jobs.slice(jobs.indexOf(header) + 1);
  const end = rest.findIndex(l => l.trim() && !l.startsWith('    '));
  return (end < 0 ? rest : rest.slice(0, end)).filter(l => l.trim());
}
function checkWorkflow(text) {
  let firstSetupNode;
  for (const [job, os, tail] of [
    ['api-database', 'ubuntu-latest', [
      '      - uses: astral-sh/setup-uv@v7', '        with:', "          python-version: '3.12'",
      '      - run: uv sync --locked', '      - run: npm ci', '      - run: npm run verify:node-types',
      '      - run: npm run db:migrate:local', '      - run: npm test', '      - run: npm run build',
      '      - run: git diff --exit-code -- services/api/src/validation', '      - run: npm run test:e2e']],
    ['node-windows', 'windows-latest', ['      - run: npm ci', '      - run: npm run verify:node-types', '      - run: npm run typecheck']],
  ]) {
    const lines = jobLines(text, job);
    assert.equal(lines.filter(l => l === `    runs-on: ${os}`).length, 1);
    assert.equal(lines.filter(l => l === '    steps:').length, 1);
    const i = lines.indexOf('    steps:');
    // No job conditional, custom defaults, or continue-on-error in the reviewed job.
    const keys = lines.slice(0, i).filter(l => /^ {4}\S/.test(l));
    assert.deepEqual(keys, job === 'api-database' ? [`    runs-on: ${os}`, '    services:', '    env:'] : [`    runs-on: ${os}`]);
    const steps = lines.slice(i + 1);
    assert.match(steps[0], /^      - uses: actions\/checkout@v[1-9]\d*$/);
    const setupNode = steps[1];
    assert.match(setupNode, /^      - uses: actions\/setup-node@[a-f0-9]{40} # v7\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)$/, 'setup-node must use a full commit pin with a stable v7 release label');
    if (firstSetupNode === undefined) firstSetupNode = setupNode;
    else assert.equal(setupNode, firstSetupNode, 'setup-node pins and release labels must agree');
    assert.deepEqual(steps.slice(2).map(l => l.replace(/astral-sh\/setup-uv@v[1-9]\d*$/, 'astral-sh/setup-uv@v7')),
      ['        with:', "          node-version: '22'", '          cache: npm', ...tail]);
  }
}
function exactResolved(pkg, packageName) {
  stable(pkg?.version);
  const base = packageName.split('/').at(-1);
  assert.equal(pkg.resolved, `https://registry.npmjs.org/${packageName}/-/${base}-${pkg.version}.tgz`);
  assert.match(pkg.integrity, /^sha512-[A-Za-z0-9+/]{86}==$/);
}
function validate(data, evidence) {
  const { manifest: m, lock, workflow, config } = data;
  const p = lock.packages;
  assert.equal(lock.lockfileVersion, 3);
  checkConfig(config);
  checkWorkflow(workflow);
  assert.equal(m.engines.node, '>=22.12', 'engines changed: review supported baseline');
  assert.equal(p[''].engines.node, m.engines.node);
  assert.equal(m.scripts['verify:node-types'], script);
  for (const section of ['dependencies', 'optionalDependencies', 'peerDependencies']) {
    assert.ok(!Object.hasOwn(m[section] ?? {}, name));
    assert.ok(!Object.hasOwn(p[''][section] ?? {}, name));
  }
  const types = p['node_modules/@types/node'];
  const undici = p['node_modules/undici-types'];
  exactResolved(types, name);
  exactResolved(undici, 'undici-types');
  checkTuple({ runtime: evidence?.runtime ?? '22.12.0', pin: m.devDependencies[name],
    lockPin: p[''].devDependencies[name], locked: types.version,
    installed: evidence !== undefined, actualTypes: evidence?.types });
  // Keep one canonical pair; no nested types may shadow the reviewed resolution.
  for (const key of Object.keys(p)) {
    if (key.endsWith('/node_modules/@types/node') || key.endsWith('/node_modules/undici-types'))
      assert.fail(`nested types resolution: ${key}`);
  }
  const range = types.dependencies?.['undici-types'];
  assert.equal(typeof range, 'string');
  assert.ok(range.startsWith('~'), 'unreviewed undici range');
  const [a,b,c] = stable(range.slice(1));
  const [x,y,z] = stable(undici.version);
  assert.ok(a === x && b === y && z >= c, 'undici outside locked types range');
  // These exact reviewed peer ranges both admit types 22 and 26; the major
  // invariant above is therefore required independently of peer satisfaction.
  assert.equal(p['node_modules/vite'].peerDependencies[name], '^20.19.0 || >=22.12.0');
  assert.equal(p['node_modules/vitest'].peerDependencies[name], '^22.0.0 || >=24.0.0');
  assert.equal(p['node_modules/vite'].engines.node, '^20.19.0 || >=22.12.0');
  assert.equal(p['node_modules/vitest'].engines.node, '^22.12.0 || ^24.0.0 || >=26.0.0');
  assert.equal(p['node_modules/@types/pg'].dependencies[name], '*');
  if (evidence) assert.equal(evidence.undici, undici.version, 'installed undici drift');
  return types.version;
}
function installedPackage(req, pkg) {
  const file = realpathSync(req.resolve(`${pkg}/package.json`));
  const rel = relative(realpathSync(root), file);
  assert.ok(rel && !isAbsolute(rel) && rel.split(sep)[0] === 'node_modules', 'package outside checkout');
  const data = JSON.parse(readFileSync(file, 'utf8'));
  assert.equal(data.name, pkg);
  return {file, version: data.version};
}
function installedEvidence() {
  const req = createRequire(join(root, 'package.json'));
  const types = installedPackage(req, name);
  const undici = installedPackage(createRequire(types.file), 'undici-types');
  const pg = installedPackage(req, '@types/pg');
  assert.equal(installedPackage(createRequire(pg.file), name).file, types.file, 'pg types resolution drift');
  for (const dep of ['vite', 'vitest']) {
    const pkg = installedPackage(req, dep);
    assert.equal(installedPackage(createRequire(pkg.file), name).file, types.file, `${dep} types resolution drift`);
  }
  return {runtime: process.versions.node, types: types.version, undici: undici.version};
}
function accepts(fn) {
  try { fn(); return true; }
  catch (err) { if (err instanceof assert.AssertionError) return false; throw err; }
}
function tupleModel() {
  // Independent, labeled equivalence classes; oracle never calls stable(),
  // checkTuple(), or reuses the implementation's numeric comparisons.
  const runtimes = [['22.12.0',true],['22.16.0',true],['22.11.9',false],['26.6.12',false],['26.20.0',false]];
  const pins = [['22.20.8',true],['22.21.0',true],['22.11.0',false],['26.6.11',false],['26.6.12',false],['26.20.0',false]];
  const values = pins.map(p => p[0]);
  const states = [];
  for (const [runtime, r] of runtimes) for (const [pin, p] of pins)
    for (const lockPin of values) for (const locked of values) for (const actualTypes of values)
      for (const installed of [false,true]) {
        const s = {runtime,pin,lockPin,locked,actualTypes,installed};
        const expected = r && p && lockPin === pin && locked === pin && (!installed || actualTypes === pin);
        states.push([s,expected]);
        assert.equal(accepts(() => checkTuple(s)), expected, JSON.stringify(s));
      }
  const mutants = ['runtime','floor','major','peer-floor','root','lock','installed'];
  for (const omit of mutants) assert.ok(states.some(([s,e]) => !e && accepts(() => checkTuple(s,omit))), `surviving mutant ${omit}`);
  for (const invalid of ['22.20.8\n','22.20.8-rc.0','^22.20.8','022.20.8',undefined])
    assert.throws(() => stable(invalid), assert.AssertionError);
  return [states.length,mutants.length];
}
function policyModel(rules) {
  const states = [];
  for (const eco of ['npm','uv','github-actions']) for (const pkg of [name,'pg','typescript','actions/checkout'])
    for (const security of [false,true]) for (const [next,level,same] of [
      ['22.20.9','patch',true],['22.21.0','minor',true],['23.0.0','major',false],['26.6.12','major',false]]) {
      states.push({eco,pkg,security,next,level,same});
    }
  const eligible = s => s.security || s.eco !== 'npm' || s.pkg !== name || !rules.includes('version-update:semver-'+s.level);
  const oracle = s => !(s.eco === 'npm' && s.pkg === name && !s.security && !s.same);
  const verify = f => states.forEach(s => assert.equal(f(s),oracle(s),JSON.stringify(s)));
  verify(eligible);
  const mutants = [() => true, s => s.eco !== 'npm' || s.pkg !== name || s.same,
    s => s.security || s.pkg !== name || s.same, s => s.security || s.eco !== 'npm' || s.same,
    s => eligible(s) && (s.security || s.pkg !== name || s.level !== 'minor')];
  for (const m of mutants) assert.throws(() => verify(m), assert.AssertionError);
  return [states.length,mutants.length];
}
function setupNodePinModel(workflow) {
  const liveRefs = ['api-database', 'node-windows'].map(job => {
    const lines = jobLines(workflow, job);
    return lines[lines.indexOf('    steps:') + 2];
  });
  const synthetic = 'a'.repeat(40);
  const prefix = '      - uses: actions/setup-node@';
  // Oracle: manually labeled reference classes; valid pairs share the same
  // symbolic identity. It does not parse the workflow or execute the pin rule.
  const cases = [
    ['actual upstream release', liveRefs[0], 'live'],
    ['distinct stable v7 release', prefix + synthetic + ' # v7.3.0', 'next'],
    ['same SHA, different valid label', prefix + synthetic + ' # v7.3.1', 'relabeled'],
    ['same label, different valid SHA', prefix + 'b'.repeat(40) + ' # v7.3.0', 'repinned'],
    ['floating major', prefix + 'v7', null],
    ['floating patch', prefix + 'v7.2.0', null],
    ['short SHA', prefix + synthetic.slice(1) + ' # v7.2.0', null],
    ['long SHA', prefix + synthetic + 'a # v7.2.0', null],
    ['uppercase SHA', prefix + synthetic.toUpperCase() + ' # v7.2.0', null],
    ['non-hex SHA', prefix + 'g' + synthetic.slice(1) + ' # v7.2.0', null],
    ['missing label', prefix + synthetic, null],
    ['different major', prefix + synthetic + ' # v8.2.0', null],
    ['floating label', prefix + synthetic + ' # v7', null],
    ['leading zero', prefix + synthetic + ' # v7.02.0', null],
    ['pre-release label', prefix + synthetic + ' # v7.2.0-rc.1', null],
    ['build metadata label', prefix + synthetic + ' # v7.2.0+build', null],
    ['wrong action', '      - uses: actions/checkout@' + synthetic + ' # v7.2.0', null],
    ['trailing content', prefix + synthetic + ' # v7.2.0 extra', null],
  ];
  assert.equal(new Set(cases.map(([, line]) => line)).size, cases.length, 'duplicate model control');
  const canonical = normalize(workflow);
  const first = canonical.indexOf(liveRefs[0]);
  const second = canonical.indexOf(liveRefs[1], first + liveRefs[0].length);
  assert.ok(first >= 0 && second > first, 'cannot locate the two action steps');
  const withRefs = (a, b) => canonical.slice(0, first) + a
    + canonical.slice(first + liveRefs[0].length, second) + b
    + canonical.slice(second + liveRefs[1].length);
  let accepted = 0, rejected = 0;
  for (const encode of [s => s, s => s.replaceAll('\n', '\r\n'),
    s => s.split('\n').map((l, i) => i % 2 ? '\r\n' + l : i ? '\n' + l : l).join('')]) {
    for (const [a, aLine, aIdentity] of cases) for (const [b, bLine, bIdentity] of cases) {
      const expected = aIdentity !== null && aIdentity === bIdentity;
      const fixture = encode(withRefs(aLine, bLine));
      if (expected) {
        checkWorkflow(fixture);
        accepted++;
      } else {
        assert.throws(() => checkWorkflow(fixture), {
          name: 'AssertionError',
          message: /setup-node must use a full commit pin|setup-node pins and release labels must agree/,
        }, `${a} / ${b}`);
        rejected++;
      }
    }
  }
  assert.deepEqual([accepted, rejected], [12, 960], 'pin acceptance/rejection witnesses');
  return [accepted, rejected];
}
function regressions(data) {
  const mutations = [
    d => { d.manifest.devDependencies[name] = '26.6.12'; d.lock.packages[''].devDependencies[name] = '26.6.12';
      Object.assign(d.lock.packages['node_modules/@types/node'], {version:'26.6.12',resolved:'https://registry.npmjs.org/@types/node/-/node-26.6.12.tgz'}); },
    d => { d.lock.packages[''].devDependencies[name] = '26.6.11'; },
    d => { d.lock.packages['node_modules/@types/node'].version = '26.6.11'; },
    d => { d.manifest.engines.node = '>=26'; },
    d => { d.lock.packages[''].engines.node = '>=26'; },
    d => { d.lock.packages['node_modules/pg/node_modules/@types/node'] = {version:'26.6.12'}; },
    d => { d.lock.packages['node_modules/@types/node'].dependencies['undici-types'] = '~8.9.0'; },
    d => { d.lock.packages['node_modules/vite'].peerDependencies[name] = '>=26'; },
    d => { d.lock.packages['node_modules/vitest'].engines.node = '>=26'; },
    d => { d.manifest.scripts['verify:node-types'] = 'echo skipped'; },
    d => { d.config = d.config.replace('    ignore:\n      - dependency-name: "@types/node"\n        update-types: ["version-update:semver-major"]\n',''); },
    d => { d.config = d.config.replace('"@types/node"','"*"'); },
    d => { d.config = d.config.replace(majorRule,'version-update:semver-patch'); },
    d => { d.config = d.config.replace('update-types:', 'versions:'); },
    d => { d.config = d.config.replace('    ignore:', '    open-pull-requests-limit: 0\n    ignore:'); },
    d => { d.workflow = d.workflow.replace("node-version: '22'", "node-version: '26'"); },
    d => { d.workflow = d.workflow.replace('      - run: npm run verify:node-types\n',''); },
    d => { d.workflow = d.workflow.replace('      - run: npm ci','      - run: npm install'); },
    d => { d.workflow = d.workflow.replace('  node-windows:', '  node-windows:\n    if: false'); },
    d => { d.workflow = d.workflow.replace('      - run: npm run verify:node-types','      - run: npm run verify:node-types\n        continue-on-error: true'); },
  ];
  const encoders = [s => s,s => s.replace(/\n/g,'\r\n'),s => s.split('\n').map((l,i) => i%2 ? '\r\n'+l : i ? '\n'+l : l).join('')];
  let count = 0;
  for (const encode of encoders) {
    const base = {...data, config:encode(normalize(data.config)),workflow:encode(normalize(data.workflow))};
    validate(base);
    for (const mutate of mutations) {
      const d = structuredClone(base);
      d.config = normalize(d.config); d.workflow = normalize(d.workflow);
      const before = JSON.stringify(d);
      mutate(d);
      assert.notEqual(JSON.stringify(d),before,'negative control did not change input');
      d.config = encode(d.config); d.workflow = encode(d.workflow);
      assert.throws(() => validate(d),assert.AssertionError); count++;
    }
  }
  const good = {runtime:'22.16.0',types:data.manifest.devDependencies[name],undici:data.lock.packages['node_modules/undici-types'].version};
  validate(data,good);
  for (const bad of [{...good,runtime:'26.6.12'},{...good,types:'26.6.12'},{...good,undici:'8.9.0'}]) {
    assert.throws(() => validate(data,bad),assert.AssertionError); count++;
  }
  return count;
}
const args = process.argv.slice(2);
assert.ok(args.length === 0 || (args.length === 1 && args[0] === '--installed'), 'unknown argument');
const data = {manifest:JSON.parse(read('package.json')),lock:JSON.parse(read('package-lock.json')),
  config:read('.github/dependabot.yml'),workflow:read('.github/workflows/ci.yml')};
const version = validate(data,args.length ? installedEvidence() : undefined);
const [tuples,tupleMutants] = tupleModel();
const [policies,policyMutants] = policyModel(checkConfig(data.config));
const [pinsAccepted, pinsRejected] = setupNodePinModel(data.workflow);
console.log(`Node types ${version}: ${tuples} tuple states, ${tupleMutants} weakened-invariant mutants; ${policies} policy states, ${policyMutants} policy mutants; ${regressions(data)} input controls rejected (LF, CRLF, mixed); ${pinsAccepted} setup-node pin pairs accepted and ${pinsRejected} rejected. ${args.length ? 'Installed evidence checked.' : 'Static metadata only.'}`);
