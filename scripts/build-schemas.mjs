import Ajv from 'ajv';
import addFormats from 'ajv-formats';
import standalone from 'ajv/dist/standalone/index.js';
import {readFileSync, mkdirSync, writeFileSync} from 'node:fs';
const ajv = new Ajv({code: {source: true}, allErrors: false, strict: true});
addFormats(ajv);
mkdirSync('services/api/src/validation', {recursive:true});
for (const name of ['telemetry-event', 'ingest-request', 'ingest-response',
  'expense-import', 'pricing-import', 'budget-import', 'reprice-request', 'pricing-attestation', 'dashboard-response',
  'dashboard-snapshot', 'deepseek-scheduled-pricing-import', 'deepseek-price-activation',
  'deepseek-billing-mode-declaration']) {
  const schema = JSON.parse(readFileSync(`schemas/${name}.v1.schema.json`, 'utf8'));
  const validate = ajv.compile(schema);
  writeFileSync(`services/api/src/validation/${name}.cjs`, standalone(ajv, validate));
}
