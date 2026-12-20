import assert from 'node:assert/strict';

// Nearest rank, including failed requests in the all-attempts distribution.
export function latency(values) {
  assert.ok(values.every(v => Number.isFinite(v) && v >= 0));
  if (!values.length) return {n:0,p50_ms:null,p95_ms:null};
  const sorted=[...values].sort((a,b)=>a-b);
  return {n:sorted.length,p50_ms:sorted[Math.ceil(sorted.length*.50)-1],
    p95_ms:sorted[Math.ceil(sorted.length*.95)-1]};
}
export function summarize({ingest,reports,elapsedMs,reportElapsedMs=elapsedMs,poolSamples,serverSamples,poolMax}) {
  assert.ok(Number.isFinite(elapsedMs) && elapsedMs>0 && poolSamples.length && serverSamples.length);
  assert.ok(Number.isFinite(reportElapsedMs) && reportElapsedMs>0);
  assert.ok(Number.isSafeInteger(poolMax) && poolMax>0);
  const accepted=ingest.reduce((n,r)=>{
    assert.ok(Number.isSafeInteger(r.attempted) && Number.isSafeInteger(r.accepted) &&
      r.attempted>0 && r.accepted>=0 && r.accepted<=r.attempted);
    return n+r.accepted;
  },0);
  const attempted=ingest.reduce((n,r)=>n+r.attempted,0);
  const outcomes={ok:0,capacity:0,timeout:0,pre_adapter_503:0,pool_timeout:0,client_timeout:0,other:0};
  for(const r of reports) {
    assert.ok(Object.hasOwn(outcomes,r.outcome)); outcomes[r.outcome]++;
  }
  for(const s of poolSamples) assert.ok(Number.isInteger(s.total) && Number.isInteger(s.idle) &&
    Number.isInteger(s.waiting) && s.total>=s.idle && s.idle>=0 && s.total<=poolMax && s.waiting>=0);
  for(const s of serverSamples) assert.ok(Number.isInteger(s.connections) && s.connections>=0 &&
    Number.isInteger(s.headroom) && Number.isInteger(s.slots) && s.slots>=0 &&
    typeof s.ingestInFlight==='boolean');
  const peakBusy=poolSamples.reduce((max,s)=>Math.max(max,s.total-s.idle),-Infinity);
  const reportLatency=Object.fromEntries(Object.keys(outcomes).map(k=>[k,latency(reports.filter(r=>r.outcome===k).map(r=>r.ms))]));
  return {ingestion:{attempted_events:attempted,accepted_events:accepted,failed_events:attempted-accepted,
      requests:ingest.length,failed_requests:ingest.filter(r=>r.accepted!==r.attempted).length,
      all_attempts:latency(ingest.map(r=>r.ms)),success:latency(ingest.filter(r=>r.accepted===r.attempted).map(r=>r.ms)),
      events_per_second:accepted*1000/elapsedMs,elapsed_ms:elapsedMs},
    reports:{attempts:reports.length,outcomes,all_attempts:latency(reports.map(r=>r.ms)),by_outcome:reportLatency,
      elapsed_ms:reportElapsedMs,attempts_per_second:reports.length*1000/reportElapsedMs,
      successful_per_second:outcomes.ok*1000/reportElapsedMs,
      by_kind:Object.fromEntries(['usage','costs'].map(k=>[k,latency(reports.filter(r=>r.kind===k).map(r=>r.ms))]))},
    pool:{max:poolMax,peak_total:poolSamples.reduce((max,s)=>Math.max(max,s.total),-Infinity),peak_busy:peakBusy,
      min_headroom:poolMax-peakBusy,peak_waiting:poolSamples.reduce((max,s)=>Math.max(max,s.waiting),-Infinity),samples:poolSamples.length},
    server:{peak_connections:serverSamples.reduce((max,s)=>Math.max(max,s.connections),-Infinity),
      min_nonreserved_headroom:serverSamples.reduce((min,s)=>Math.min(min,s.headroom),Infinity),
      peak_slots:serverSamples.reduce((max,s)=>Math.max(max,s.slots),-Infinity),
      two_slots_with_ingest_samples:serverSamples.filter(s=>s.slots===2 && s.ingestInFlight).length,
      samples:serverSamples.length}};
}
export function compare(baseline,mixed) {
  const a=baseline.ingestion,b=mixed.ingestion;
  assert.ok(a.attempted_events===b.attempted_events && a.requests===b.requests && baseline.reports.attempts===0);
  const ratio=(x,y)=>x>0?y/x:null;
  return {p50_ratio:ratio(a.all_attempts.p50_ms,b.all_attempts.p50_ms),
    p95_ratio:ratio(a.all_attempts.p95_ms,b.all_attempts.p95_ms),
    throughput_ratio:ratio(a.events_per_second,b.events_per_second),
    workload_valid:a.failed_events===0 && b.failed_events===0 && mixed.reports.attempts>0 &&
      mixed.reports.outcomes.ok>0 && mixed.reports.outcomes.other===0 &&
      mixed.reports.outcomes.pool_timeout===0 && mixed.reports.outcomes.client_timeout===0 &&
      mixed.server.peak_slots<=2 && mixed.server.two_slots_with_ingest_samples>0};
}
