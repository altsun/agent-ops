import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import ts from '@typescript/typescript6';

const source = readFileSync(new URL('../../services/api/src/database.ts', import.meta.url), 'utf8');
const importDriver = "import {neon} from '@neondatabase/serverless';";
const contract = 'export function neonDatabase(url: string): Database { const sql = neon(url); return {query: async (text, params) => await sql.query(text, params) as Row[]}; }';

function tokens(node) {
  const scanner = ts.createScanner(ts.ScriptTarget.Latest, true, ts.LanguageVariant.Standard, node.getText());
  const out = [];
  for (let token = scanner.scan(); token !== ts.SyntaxKind.EndOfFileToken; token = scanner.scan()) {
    out.push([token, scanner.getTokenText()]);
  }
  return out;
}

function verify(text) {
  const file = ts.createSourceFile('database.ts', text, ts.ScriptTarget.Latest, true);
  assert.equal(file.parseDiagnostics.length, 0, 'invalid TypeScript');
  const imports = file.statements.filter(s => ts.isImportDeclaration(s) &&
    s.moduleSpecifier.text === '@neondatabase/serverless');
  const factories = file.statements.filter(s => ts.isFunctionDeclaration(s) && s.name?.text === 'neonDatabase');
  assert.equal(imports.length, 1, 'exactly one Neon driver import');
  assert.equal(factories.length, 1, 'exactly one adapter factory');
  const spec = ts.createSourceFile('contract.ts', importDriver + '\n' + contract, ts.ScriptTarget.Latest, true);
  assert.deepEqual(tokens(imports[0]), tokens(spec.statements[0]), 'driver binding changed');
  // The accepted straight-line term reduces to await neon(U).query(T, P)
  // for arbitrary symbolic U, T and P. The cast is erased by TypeScript.
  const body = factories[0].body;
  assert.equal(body?.statements.length, 2, 'query forwarding contract: two statements');
  const returned = body.statements[1];
  assert.ok(ts.isReturnStatement(returned) && returned.expression &&
    ts.isObjectLiteralExpression(returned.expression), 'query forwarding contract: return object');
  assert.deepEqual(tokens(factories[0]), tokens(spec.statements[1]), 'query forwarding contract');
}

// Restrict the npm routing to the project-local compiler executable. Under
// npm's script semantics, no ordering of PATH binary shims changes this route.
function verifyCompilerRoute(scripts) {
  assert.equal(scripts.typecheck, 'node ./node_modules/typescript/bin/tsc --noEmit',
    'compiler routing contract');
  assert.deepEqual(scripts.build.split(' && '), [
    'npm run schemas:build',
    'npm run typecheck',
    'esbuild services/api/src/index.ts --bundle --format=esm --platform=browser --outfile=dist/worker.js',
  ], 'compiler routing contract');
}

const {scripts} = JSON.parse(readFileSync(new URL('../../package.json', import.meta.url), 'utf8'));
verifyCompilerRoute(scripts);
assert.throws(() => verifyCompilerRoute({...scripts, typecheck: 'tsc --noEmit'}),
  /compiler routing contract/);
assert.throws(() => verifyCompilerRoute({...scripts, build: scripts.build.replace('npm run typecheck', 'tsc --noEmit')}),
  /compiler routing contract/);

verify(source);
const mutants = [
  ['automatic semicolon insertion', 'return {query:', 'return\n  {query:'],
  ['legacy call', 'sql.query(text, params)', 'sql(text, params)'],
  ['parameter loss', 'sql.query(text, params)', 'sql.query(text, [])'],
  ['rewritten SQL', 'sql.query(text, params)', 'sql.query(text + " ", params)'],
  ['reordered parameters', 'sql.query(text, params)', 'sql.query(text, [...params].reverse())'],
];
for (const [label, before, after] of mutants) {
  assert.equal(source.split(before).length, 2, 'mutation anchor must be unique');
  assert.throws(() => verify(source.replace(before, after)), /query forwarding contract|invalid TypeScript/, label);
}
console.log('Neon forwarding contract verified; 5/5 forwarding and 2/2 compiler-routing negative controls rejected.');
