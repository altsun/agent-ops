// Fixture-specific independent oracle; no dashboard SQL or application pricing code.
import assert from 'node:assert/strict';
export const uuid=n=>`00000000-0000-4000-8000-${n.toString(16).padStart(12,'0')}`;
const amount=n=>{const scaled=BigInt(n)*29600000000n;return `${scaled/1000000000000n}.${(scaled%1000000000000n).toString().padStart(12,'0')}`;};
export function checkReport(body,kind,min,max) {
  assert.equal(body.rows.length,1); assert.equal(body.has_more,false);
  assert.equal(body.rows[0].group_key,'synthetic-model');
  const row=body.rows[0]; const n=Number(kind==='usage'?row.usage_events:row.priced_events);
  assert.ok(Number.isSafeInteger(n)&&n>=min&&n<=max);
  if(kind==='usage') {
    assert.equal(row.input_tokens,String(n*12000));assert.equal(row.output_tokens,String(n*2500));
    assert.deepEqual(body.totals,{usage_events:String(n),input_tokens:String(n*12000),output_tokens:String(n*2500)});
  } else {
    assert.equal(row.currency,'USD');assert.equal(row.known_amount,amount(n));
    assert.equal(row.unpriced_events,'0');assert.deepEqual(body.totals,{unpriced_events:'0'});
  }
}

export function verifyAck(results,events) {
  assert.ok(Array.isArray(results)&&results.length===events.length);
  const expected=new Set(events.map(e=>e.event_id));let count=0;
  for(const r of results) {assert.ok(expected.delete(r.event_id),'Missing/duplicate/foreign ACK');if(r.status==='accepted')count++;}
  assert.equal(expected.size,0);return count;
}

export function checkLedgerRows(rows,n) {
  assert.equal(rows.length,n);
  for(let i=0;i<n;i++) assert.deepEqual(rows[i],{id:uuid(i+1),input:'12000',output:'2500',
    amount:'0.029600000000',status:'priced',metric:'api_equivalent',currency:'USD'});
}
