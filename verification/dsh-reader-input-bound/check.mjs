import assert from 'node:assert/strict'
import {createHash} from 'node:crypto'
import {mkdtempSync,readFileSync,writeFileSync,rmSync,symlinkSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {runInNewContext} from 'node:vm'
import {readBoundedSession,MAX_COMPRESSED_BYTES} from '../../src/agentops/dsh_reader_input.mjs'

const sha = data => createHash('sha256').update(data).digest('hex')
const ROOT = new URL('../../src/agentops/',import.meta.url)
const helper = readFileSync(new URL('dsh_reader_input.mjs',ROOT),'utf8')
const reader = readFileSync(new URL('dsh_session_reader.mjs',ROOT),'utf8')
assert.equal(sha(helper),'bbaba52df71ddb4bea573f4a7ef67005cf791fc585d09dc517e02e90372b01c7')
assert.equal(sha(reader),'bf1dad23a5871d2b9021ddd5bce1395843add1c80a4965b08c4ca7ba975e0df2')
assert.equal(MAX_COMPRESSED_BYTES,256*1024*1024)
assert.equal((reader.match(/readBoundedSession\(file\)/g)||[]).length,1)
assert.ok(!reader.includes('readFileSync('))
assert.ok(reader.includes('maxOutputLength: MAX_DECOMPRESSED_BYTES'))

const flags={O_RDONLY:0,O_NOFOLLOW:16,O_NONBLOCK:32}
function stat(size,regular,identity=1n,revision=1n) {
  return {size:BigInt(size),dev:1n,ino:identity,mtimeNs:revision,ctimeNs:revision,
    isFile:()=>regular,isSymbolicLink:()=>!regular}
}
const CAP=2
function world(fn,w) {
  let opened=0,closed=0,reads=0,readBytes=0,lstatCalls=0,fstatCalls=0,capturedFlags=null
  const initial=stat(w.size,w.regular)
  const open=stat(w.size,w.openRegular,w.replaced?2n:1n)
  const deferred=Buffer.alloc(w.actual,65)
  const io={
    constants:flags,
    lstatSync(){return ++lstatCalls===1?initial:stat(w.size,true,w.pathChanged?2n:1n)},
    openSync(_path,f){opened++;capturedFlags=f;return 7},
    fstatSync(){return ++fstatCalls===1?open:stat(w.size,w.openRegular,w.replaced?2n:1n,w.changed?2n:1n)},
    readSync(fd,buf,offset,length,position) {
      assert.equal(fd,7)
      assert.equal(offset,position)
      assert.ok(length>0 && offset+length<=w.size+1,'sentinel budget')
      reads++
      const n=Math.min(length,w.chunk,Math.max(0,deferred.length-position))
      deferred.copy(buf,offset,position,position+n);readBytes+=n
      return n
    },
    closeSync(fd){assert.equal(fd,7);closed++},
  }
  let output=null,code=null
  try{output=fn('synthetic-session',{io,maxBytes:CAP,platform:w.platform})}
  catch(e){if(e instanceof assert.AssertionError)throw e;code=e.code??e.message}
  // The independently specified acceptance domain is a bounded, unchanged
  // regular snapshot: exact size, same opened and final identities/revisions.
  const acceptable=w.regular&&w.openRegular&&w.size<=CAP&&!w.replaced&&
      w.actual===w.size&&!w.changed&&!w.pathChanged
  assert.equal(output!==null,acceptable,'snapshot domain')
  if(acceptable)assert.deepEqual(output,deferred)
  else {
    const expected=!w.regular?'session_not_file':w.size>CAP?'session_too_large':
      !w.openRegular?'session_not_file':w.replaced?'session_changed':
      w.size===CAP&&w.actual>CAP?'session_too_large':'session_changed'
    assert.equal(code,expected,'known refusal reason')
  }
  assert.ok(readBytes<=w.size+1,'read cap')
  assert.equal(closed,opened,'one close per successful open')
  if(!w.regular||w.size>CAP)assert.equal(opened,0,'pre-open admission')
  if(!w.regular||w.size>CAP||!w.openRegular||w.replaced)assert.equal(reads,0,'no rejected object read')
  if(opened)assert.equal(capturedFlags,w.platform==='win32'?0:48,'platform open flags')
  return acceptable
}
function* worlds(){
  for(const platform of ['win32','linux'])for(let size=0;size<=3;size++)for(let actual=0;actual<=4;actual++)
  for(const regular of [true,false])for(const openRegular of [true,false])
  for(const replaced of [true,false])for(const changed of [true,false])
  for(const pathChanged of [true,false])for(const chunk of [1,2])
    yield {platform,size,actual,regular,openRegular,replaced,changed,pathChanged,chunk}
}
function evaluate(fn){
  let total=0,accepted=0
  for(const w of worlds()){accepted+=world(fn,w)?1:0;total++}
  assert.deepEqual([total,accepted],[2560,12])
  return {total,accepted,refused:total-accepted}
}
// Reproduce the missing bound in the exact former read block, with a fake
// size/read API and tiny buffer. No real file is opened by the baseline.
let baselineObservation = 'not_replayed'
if(process.argv[2]){
  const old=readFileSync(process.argv[2],'utf8')
  assert.equal(sha(old),'c89efb6aea628da77ffd108b75540764f34639cb1295b2e68e1b739fc1327550')
  const start=old.indexOf('let raw\ntry {')
  const end=old.indexOf('\nlet text',start)
  assert.ok(start>=0&&end>start)
  let requested=0
  const bytes=runInNewContext(old.slice(start,end)+'\nraw.length',{
    file:'synthetic-baseline',MAX_COMPRESSED_BYTES:2,
    statSync:()=>({size:1,isFile:()=>true}),
    readFileSync:()=>{requested++;return Buffer.alloc(3)},
    fail:()=>{throw Error('unexpected baseline refusal')},
  },{timeout:1000})
  assert.deepEqual([requested,bytes],[1,3])
  baselineObservation='tiny_fixture_read_exceeded_initial_cap'
}
const results=evaluate(readBoundedSession)

const mutations=[
  ["stat.size > BigInt(limit)","false"],
  ["if (!sameSnapshot(initial, opened))","if (false)"],
  ["Buffer.alloc(size + 1)","Buffer.alloc(size)"],
  [" || !sameSnapshot(opened, finished)",""],
  [" || !sameSnapshot(opened, current)",""],
  ["io.closeSync(fd)","void fd"],
  ["flags |= nofollow","flags |= 0"],
  ["flags |= nonblock","flags |= 0"]
]
let killed=0
for(const [from,to] of mutations){
  assert.equal(helper.split(from).length,2,'exact mutation anchor')
  const modified=helper.replace(from,to)
  const mod=await import('data:text/javascript;base64,'+Buffer.from(modified).toString('base64'))
  assert.throws(()=>evaluate(mod.readBoundedSession),assert.AssertionError)
  killed++
}

// Isolated IO faults do not return any bytes, and every successful open
// has one attempted close even when a later operation fails.
let faultControls=0
for(const fault of ['open','fstat','read','read-negative','read-oversized','final-stat','final-path','close']){
  let opened=0,closed=0,stats=0,paths=0
  const good=stat(1,true)
  const fail=()=>{throw Error('synthetic-io-fault')}
  const io={
    constants:flags,
    lstatSync(){paths++;if(fault==='final-path'&&paths===2)fail();return good},
    openSync(){if(fault==='open')fail();opened++;return 7},
    fstatSync(){stats++;if(fault==='fstat'||(fault==='final-stat'&&stats===2))fail();return good},
    readSync(_fd,buffer,offset,length){if(fault==='read')fail();if(fault==='read-negative')return -1;if(fault==='read-oversized')return length+1;if(offset)return 0;buffer[offset]=65;return 1},
    closeSync(){closed++;if(fault==='close')fail()},
  }
  const expected=fault==='read-negative'||fault==='read-oversized'?'session_unreadable':'synthetic-io-fault'
  assert.throws(()=>readBoundedSession('synthetic',{io,maxBytes:CAP,platform:'linux'}),e=>(e.code??e.message)===expected)
  assert.equal(opened,closed)
  faultControls++
}

// Missing or invalid mandatory POSIX open flags are a refusal before open,
 // not a fallback to a weaker path. Windows has a separate explicit policy.
let flagControls=0
for(const constants of [
  {O_RDONLY:0,O_NONBLOCK:32},
  {O_RDONLY:0,O_NOFOLLOW:0,O_NONBLOCK:32},
  {O_RDONLY:0,O_NOFOLLOW:16},
  {O_RDONLY:0,O_NOFOLLOW:16,O_NONBLOCK:0},
  {O_RDONLY:0,O_NOFOLLOW:16,O_NONBLOCK:16},
  {O_RDONLY:0,O_NOFOLLOW:0x100000000,O_NONBLOCK:32},
  {O_RDONLY:0,O_NOFOLLOW:16,O_NONBLOCK:0x100000000},
]){
  let opens=0
  assert.throws(()=>readBoundedSession('synthetic',{maxBytes:CAP,platform:'linux',io:{
    constants,lstatSync:()=>stat(0,true),openSync(){opens++;throw Error('unexpected open')},
  }}),e=>e.code==='session_input_flags_unavailable')
  assert.equal(opens,0)
  flagControls++
}
{
  let opens=0,closes=0
  assert.deepEqual(readBoundedSession('synthetic',{maxBytes:CAP,platform:'win32',io:{
    constants:{O_RDONLY:0},lstatSync:()=>stat(0,true),openSync(){opens++;return 7},
    fstatSync:()=>stat(0,true),readSync:()=>0,closeSync(){closes++},
  }}),Buffer.alloc(0))
  assert.deepEqual([opens,closes],[1,1])
  flagControls++
}

// Bounded actual filesystem controls; no real session files.
const dir=mkdtempSync(join(tmpdir(),'dsh-input-synthetic-'))
let disk=0
try{
  const path=join(dir,'fixture.jsonl')
  for(const size of [0,1,2,3]){
    writeFileSync(path,Buffer.alloc(size,65))
    if(size<=CAP)assert.deepEqual(readBoundedSession(path,{maxBytes:CAP}),Buffer.alloc(size,65))
    else assert.throws(()=>readBoundedSession(path,{maxBytes:CAP}),e=>e.code==='session_too_large')
    disk++
  }
  assert.throws(()=>readBoundedSession(dir,{maxBytes:CAP}),e=>e.code==='session_not_file');disk++
  if(process.platform!=='win32'){
    const alias=join(dir,'alias.jsonl')
    symlinkSync(path,alias)
    assert.throws(()=>readBoundedSession(alias,{maxBytes:CAP}),e=>e.code==='session_not_file');disk++
  }
  assert.throws(()=>readBoundedSession(path,{maxBytes:MAX_COMPRESSED_BYTES+1}),RangeError);disk++
}finally{rmSync(dir,{recursive:true,force:true})}
console.log(JSON.stringify({worlds:results,mutants:killed,filesystemControls:disk,faultControls,flagControls,baselineObservation,platform:process.platform,node:process.version,
  maxBytes:MAX_COMPRESSED_BYTES,scope:'Actual helper, synthetic FS state space and small files only; no real cache/session, no general path ancestry or output memory proof.'}))
