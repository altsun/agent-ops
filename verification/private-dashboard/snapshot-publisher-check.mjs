import assert from 'node:assert/strict';
import http from 'node:http';
import {once} from 'node:events';
import {mkdtemp,readFile,rm,stat} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {publishOnce,publisherArgs} from '../../services/dashboard/local-snapshot/publish.mjs';
import {directTransport} from '../../services/dashboard/local-snapshot/direct-transport.mjs';
import {acquireFileGate} from '../../services/dashboard/local-snapshot/file-gate.mjs';
import {admitSnapshot} from '../../services/dashboard/snapshot-site/snapshot.mjs';
const CAPTURE='2026-12-15T07:45:00.000Z';
const good=()=>new Date(CAPTURE);
const SOURCE_TOKEN='A'.repeat(43), WRITER_TOKEN='B'.repeat(42)+'A';
const SOURCE_KEY='dashboard:snapshot-publisher',WRITER_KEY='snapshot-store:writer';
const HOST='sink.example.com', DEST=`https://${HOST}/v1/snapshot`;
const usage={schema_version:1,from:'2026-11-30T17:00:00.000Z',to:'2026-12-31T17:00:00.000Z',
  timezone:'Asia/Ho_Chi_Minh',coverage:'received_events_only',metric:'usage',page:1,has_more:false,
  rows:[{group_key:'gpt-local-secret-model',project_label:null,usage_events:'5',input_tokens:'20',output_tokens:null}],
  totals:{usage_events:'5',input_tokens:'20',output_tokens:null}};
const costs={...usage,metric:'api_estimate',rows:[
  {group_key:'gpt-local-secret-model',project_label:null,currency:'USD',priced_events:'3',unpriced_events:'0',known_amount:'0.005'},
  {group_key:'gpt-local-secret-model',project_label:null,currency:null,priced_events:'0',unpriced_events:'2',known_amount:null}],
  totals:{unpriced_events:'2'}};
const reports={usage,costs};
function route(kind,port=8787) {
  const query=new URLSearchParams({
    from:usage.from,to:usage.to,metric:kind==='usage'?'api_equivalent':'api_estimate',
    group_by:'model',timezone:'Asia/Ho_Chi_Minh',page:'1',
  });
  return `http://127.0.0.1:${port}/v1/dashboard/${kind}?${query}`;
}
const matchMap=Object.fromEntries([8787,8789].flatMap(port=>['usage','costs'].map(kind=>
  [route(kind,port),kind])));
function options(overrides={}) {
  const {host=HOST,dry=false,lock=true,source='good',first='ok',second='ok',writer='good',sink='ok',time='valid',isolatedSource=false}=overrides;
  const trace=[],captured=[], reportParts={usage:first,costs:second};let nowCalls=0;
  const input={
    hostname:dry?null:host,dryRun:dry,isolatedSource,
    acquire:async()=>{trace.push('lock');if(!lock)return null;return async()=>{trace.push('release');};},
    vault:async key=>{
      assert.ok([SOURCE_KEY,WRITER_KEY].includes(key));
      trace.push(key);
      if(key===SOURCE_KEY)return source==='good'?SOURCE_TOKEN:null;
      return writer==='good'?WRITER_TOKEN:writer==='same'?SOURCE_TOKEN:null;
    },
    now:()=>{
      const first=nowCalls++===0;
      return first||time==='valid'?good():time==='stale'?new Date(good().getTime()+600001):
        time==='rewind'?new Date(good().getTime()-1):new Date('2027-01-01T00:00:00.000Z');
    },
    transport:async (url,init)=>{
      captured.push([url,init]);assert.equal(init.redirect,'error'); assert.equal(init.cache,'no-store');
      assert.equal(init.credentials,'omit');assert.ok(init.signal instanceof AbortSignal);
      assert.equal(init.headers['Cache-Control'],'no-store');
      assert.equal(init.headers['Accept-Encoding'],'identity');
      const match=matchMap[url];
      if(match) {
        trace.push(match);assert.equal(init.headers.Authorization,'Bearer '+SOURCE_TOKEN);
        assert.equal(init.method,'GET');assert.equal(init.body,undefined);
        const k=reportParts[match],body=structuredClone(reports[match]);
        if(k==='truncated')body.has_more=true;
        if(k==='drift'){body.totals.unpriced_events='3';body.rows[1].unpriced_events='3';}
        const bytes=(k==='oversize'?'x'.repeat(1024*1024+1):JSON.stringify(body));
        const response=new Response(bytes,{status:k==='busy'?503:200,headers:{
          'content-type':'application/json; charset=utf-8',
          'cache-control':k==='cached'?'public, max-age=1':'private, no-store',
          ...(k==='encoded'?{'Content-Encoding':'gzip'}:{}),
          ...(k==='length'?{'Content-Length':'3'}:{}),
        }});
        return {status:response.status,redirected:k==='redirect',url:k==='wrong_url'?url+'wrong':url,
          body:response.body,headers:response.headers};
      }
      assert.equal(url,DEST);assert.equal(init.headers.Authorization,'Bearer '+WRITER_TOKEN);
      assert.equal(init.method,'PUT');assert.equal(init.headers['Content-Type'],'application/json');
      const offered=JSON.parse(new TextDecoder().decode(init.body));
      assert.ok(admitSnapshot(init.body,new Date(offered.published_at)));
      assert.doesNotMatch(new TextDecoder().decode(init.body),/gpt-local-secret-model|Bearer|[AB]{42}/);
      trace.push('PUT');
      if(sink==='fail')throw Error('private payload and credentials must not surface');
      return {status:sink==='busy'?503:204,redirected:sink==='redirect',url:sink==='wrong_url'?DEST+'wrong':DEST,body:null,
        headers:new Headers({'Cache-Control':sink==='cached'?'max-age=1':'no-store'})};
    },
  };
  return {input,trace,captured};
}

// Independent trace oracle: literal permitted trace prefixes, based on boundary
// class and storage commit uncertainty, not the implementation's helpers.
function expect({host=HOST,dry=false,lock=true,source='good',first='ok',second='ok',writer='good',sink='ok',time='valid'}) {
  if(!dry&&host!==HOST)return ['configuration_unavailable',[]];
  if(!lock)return ['busy',['lock']];
  const path=['lock',SOURCE_KEY];
  let status='source_unavailable';
  if(source==='good'){
    path.push('usage');
    if(first==='ok'){
      path.push('costs');
      if(second==='ok'&&time==='valid'){
        if(dry)status='source_validated_no_write';
        else{
          path.push(WRITER_KEY);
          if(writer==='good'){
            path.push('PUT');
            status=sink==='ok'?'published':'write_unconfirmed';
          }
        }
      }
    }
  }
  return [status,[...path,'release']];
}
let cases=0,writes=0,success=0,uncertain=0;
for(const dry of [false,true])
for(const host of [HOST,'https://wrong/path'])
for(const lock of [false,true])
for(const source of ['good','missing'])
for(const first of ['ok','busy','redirect'])
for(const second of ['ok','truncated','drift'])
for(const writer of ['good','missing','same'])
for(const sink of ['ok','fail','redirect'])
for(const time of ['valid','stale','rollover','rewind']){
  const config={host,dry,lock,source,first,second,writer,sink,time};
  const {input,trace}=options(config);const [status,expected]=expect(config);
  assert.deepEqual(await publishOnce(input),{status});
  assert.deepEqual(trace,expected);cases++;
  writes+=Number(trace.includes('PUT'));success+=Number(status==='published');uncertain+=Number(status==='write_unconfirmed');
}
assert.ok(writes&&success&&uncertain);
for(const bad of ['oversize','cached','encoded','length','wrong_url']) {
  const {input,trace}=options({first:bad});assert.deepEqual(await publishOnce(input),{status:'source_unavailable'});
  assert.deepEqual(trace,['lock',SOURCE_KEY,'usage','release']);
}
for(const bad of ['cached','busy','wrong_url']) {
  const {input,trace}=options({sink:bad});assert.deepEqual(await publishOnce(input),{status:'write_unconfirmed'});
  assert.equal(trace.filter(x=>x==='PUT').length,1);
}
assert.deepEqual(publisherArgs(['--dry-run-source']),{dryRun:true,hostname:null,isolatedSource:false});
assert.deepEqual(publisherArgs(['--snapshot-host',HOST]),{dryRun:false,hostname:HOST,isolatedSource:false});
assert.deepEqual(publisherArgs(['--dry-run-source','--isolated-source']),{dryRun:true,hostname:null,isolatedSource:true});
assert.deepEqual(publisherArgs(['--isolated-source','--snapshot-host',HOST]),{dryRun:false,hostname:HOST,isolatedSource:true});
for(const args of [[],['--dry-run-source','--isolated-source','--isolated-source'],['--isolated-source','8788','--dry-run-source'],['--snapshot-host','127.0.0.1'],['--snapshot-host','sink.example.com:1234'],
  ['--snapshot-host','sink.example.com\n'],['--dry-run-source','--snapshot-host',HOST],
  ['--snapshot-host','user@sink.example.com'],['--snapshot-host','sink.example.com/evil']])assert.equal(publisherArgs(args),null);

// Explicit isolated route never probes the default port or retries through it.
for(const first of ['ok','busy']) {
  const fixture=options({dry:true,isolatedSource:true,first});
  assert.deepEqual(await publishOnce(fixture.input),{status:first==='ok'?'source_validated_no_write':'source_unavailable'});
  const urls=fixture.captured.map(([url])=>url);
  assert.deepEqual(urls,first==='ok'?[route('usage',8789),route('costs',8789)]:[route('usage',8789)]);
}
for(const isolatedSource of ['8789',8789,null]) {
  const fixture=options({dry:true,isolatedSource});
  assert.deepEqual(await publishOnce(fixture.input),{status:'configuration_unavailable'});
  assert.deepEqual(fixture.trace,[]);
}

// Busy overlap with the first admission actively awaiting its usage transport.
let locked=false, resume, entered;
const waiting=new Promise(done=>{entered=done;});
const gate=async()=>{if(locked)return null;locked=true;return async()=>{locked=false;};};
const paused=options({dry:true});
const send=paused.input.transport;paused.input.acquire=gate;
paused.input.transport=async(u,o)=>{if(u===route('usage')){
  entered();await new Promise(done=>{resume=done;});}return send(u,o);};
const pending=publishOnce(paused.input);await waiting;
assert.deepEqual(await publishOnce(paused.input),{status:'busy'});assert.equal(paused.trace.filter(e=>e===SOURCE_KEY).length,1);
resume();assert.deepEqual(await pending,{status:'source_validated_no_write'});

// Native cross-platform HTTP handling; no credential access, HTTPS, or calls
// outside ephemeral loopback. Ignore redirects, disable proxy, abort body reads.
let requests=0;
const server=http.createServer((req,res)=>{
  requests++;
  if(req.url==='/redirect'){res.writeHead(302,{Location:'/forbidden'}).end();return;}
  if(req.url==='/slow'){res.writeHead(200,{'Content-Type':'application/json'});res.write('{');return;}
  res.end('fixture');
});
server.listen(0,'127.0.0.1');await once(server,'listening');
try {
  const base=`http://127.0.0.1:${server.address().port}`;
  const response=await directTransport(base+'/redirect',{method:'GET',signal:AbortSignal.timeout(1500),headers:{}});
  assert.equal(response.status,302);await response.body.cancel();assert.equal(requests,1);
  const slow=await directTransport(base+'/slow',{method:'GET',signal:AbortSignal.timeout(1500),headers:{}});
  const reader=slow.body.getReader();assert.deepEqual(await reader.read(),{done:false,value:new Uint8Array([123])});
  await assert.rejects(reader.read());reader.releaseLock();assert.equal(requests,2);
} finally {server.closeAllConnections();await new Promise(ok=>server.close(ok));}

// Test the actual gate with 20 overlapping file creations. Verify exactly
// one winner, no shareable contents, and successful subsequent acquisition.
const scratch=await mkdtemp(join(tmpdir(),'snapshot-publisher-fixture-'));
try {
  const file=join(scratch,'exclusive.lock');
  const slots=await Promise.all(Array.from({length:20},()=>acquireFileGate(file)));
  assert.equal(slots.filter(Boolean).length,1);
  assert.equal((await stat(file)).size,0);
  await slots.find(Boolean)();
  const reclaimed=await acquireFileGate(file);assert.ok(reclaimed);await reclaimed();
} finally {await rm(scratch,{recursive:true,force:true});}

// Treat each fault as an alternate implementation; the same independent
// expected trace must reject the behavior for a specific tested reason.
const candidateUrl=new URL('../../services/dashboard/local-snapshot/publish.mjs',import.meta.url);
const candidateSource=(await readFile(candidateUrl,'utf8')).replace(
  /(from ['"])(\.\.?\/[^'"]+)(['"])/g,(_,prefix,path,suffix)=>prefix+new URL(path,candidateUrl).href+suffix);
let controls=0;
for(const [from,to,scenario] of [
  ["if(!release)return state('busy');",'', {lock:false}],
  ["if(dryRun){prepare();return state('source_validated_no_write');}",'',{dry:true}],
  ["const usage=await read('usage','api_equivalent','usage'), costs=await read('costs','api_estimate','api_estimate');",
    "const [usage,costs]=await Promise.all([read('usage','api_equivalent','usage'),read('costs','api_estimate','api_estimate')]);",{first:'busy'}],
  ["response.status!==200||response.redirected||response.url!==url",
    "response.status!==200||response.url!==url",{first:'redirect'}],
  ['if(writerToken===sourceToken)missing();','',{writer:'same'}],
  ['!dryRun&&Date.parse(window.to)-publish.getTime()<=WRITE_TIMEOUT','false',{nearRollover:true}],
]) {
  assert.ok(candidateSource.includes(from));
  const mutantUrl='data:text/javascript;base64,'+Buffer.from(candidateSource.replace(from,to)).toString('base64');
  const {publishOnce:mutant}=await import(mutantUrl);
  const {input,trace}=options(scenario);
  let expected=expect(scenario);
  if(scenario.nearRollover) {
    input.now=()=>new Date('2026-12-31T16:59:58.000Z');
    // Frozen source fixture remains valid for December; only remaining
    // travel to month cutoff is insufficient for a live write.
    expected=['source_unavailable',['lock',SOURCE_KEY,'usage','costs','release']];
    const witness=options();
    witness.input.now=input.now;
    assert.deepEqual(await publishOnce(witness.input),{status:expected[0]});
    assert.deepEqual(witness.trace,expected[1]);
  }
  const actual=await mutant(input);
  assert.notDeepEqual([actual.status,trace],expected);
  controls++;
}

// A transport not honoring AbortSignal must still settle and cannot retry.
const harness=options(); const put=harness.input.transport;let attempts=0;
harness.input.transport=async(url,init)=>{
  if(init.method!=='PUT')return put(url,init);
  attempts++;return await new Promise(()=>{});
};
assert.deepEqual(await publishOnce(harness.input),{status:'write_unconfirmed'});assert.equal(attempts,1);
console.log(JSON.stringify({cases,writes,success,uncertain,controls,isolatedSourcePin:true,fileGate:true,overlap:true,timeoutNoRetry:true,
  nativeLoopback:true,scope:'synthetic transport and mocked Vault only; no real data or credentials'}));
