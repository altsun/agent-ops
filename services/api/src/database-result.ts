import type {Row} from './database.js';

// A successful scalar SELECT returns exactly one row with the expected own
// JSON field. A malformed adapter result must not become a successful ACK.
function record(value: unknown): value is Row {
  if (value===null || typeof value!=='object' || Array.isArray(value)) return false;
  const prototype=Object.getPrototypeOf(value);
  return prototype===Object.prototype || prototype===null;
}
function scalar(rows: unknown, field: string): unknown {
  if (!Array.isArray(rows) || rows.length!==1 || !record(rows[0]) ||
      !Object.hasOwn(rows[0],field) || Object.keys(rows[0]).length!==1)
    throw Error('database_result_contract');
  return rows[0][field];
}
export function databaseRecord(rows: unknown, field: string): Row {
  const value=scalar(rows,field);
  if(!record(value)) throw Error('database_result_contract');
  return value;
}
export function databaseRecords(rows: unknown, field: string): Row[] {
  const value=scalar(rows,field);
  if(!Array.isArray(value)) throw Error('database_result_contract');
  for(const row of value) if(!record(row)) throw Error('database_result_contract');
  return value as Row[];
}
export function databaseIngestResults(rows: unknown, expected: readonly unknown[]): Row[] {
  const value=databaseRecords(rows,'results');
  // PostgreSQL UUID values are returned canonically lowercased, while the
  // request admits uppercase/mixed-case spelling. Compare the same identity.
  const canonical=expected.map(id=>{
    if(typeof id!=='string') throw Error('database_result_contract');
    return id.toLowerCase();
  });
  const remaining=new Set(canonical);
  if(remaining.size!==expected.length || value.length!==expected.length)
    throw Error('database_result_contract');
  for(const row of value) {
    const id=row.event_id;
    if(!Object.hasOwn(row,'event_id') || typeof id!=='string' ||
       id!==id.toLowerCase() || !remaining.delete(id)) throw Error('database_result_contract');
  }
  if(remaining.size!==0) throw Error('database_result_contract');
  return value;
}
