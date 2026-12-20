import Ajv from 'ajv';
import addFormats from 'ajv-formats';
import standalone from 'ajv/dist/standalone/index.js';
import {readFileSync, mkdirSync, writeFileSync} from 'node:fs';
const ajv = new Ajv({code: {source: true}, allErrors: true, strict: true});
addFormats(ajv);
mkdirSync('services/api/src/validation', {recursive:true});
for (const name of ['telemetry-event', 'ingest-request', 'ingest-response',
  'expense-import', 'pricing-import', 'budget-import', 'reprice-request', 'pricing-attestation', 'dashboard-response',
  'dashboard-snapshot']) {
  const schema = JSON.parse(readFileSync(`schemas/${name}.v1.schema.json`, 'utf8'));
  const validate = ajv.compile(schema);
  writeFileSync(`services/api/src/validation/${name}.cjs`, standalone(ajv, validate));
}
