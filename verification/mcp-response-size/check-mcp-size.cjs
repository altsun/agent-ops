// Rerunnable synthetic-only MCP response-size proposal. No provider input, files or network.
"use strict";
const assert=require("node:assert/strict");
const scalarSource="function project(row) {\n  const k=row.kind;\n  if (k!==\"reported_compact_jsonrpc_bytes\" && k!==\"synthetic_utf8_sample_bytes\") return {kind:\"unsupported\",state:\"invalid\",bytes:null};\n  const v=row.bytes;\n  if (v===undefined || v===null) return {kind:k,state:\"unknown\",bytes:null};\n  if (!Number.isSafeInteger(v) || v<0) return {kind:k,state:\"invalid\",bytes:null};\n  return {kind:k,state:\"known\",bytes:v===0?0:v};\n}";
const aggregateSource="function aggregate(rows) {\n  const names=[\"reported_compact_jsonrpc_bytes\",\"synthetic_utf8_sample_bytes\"];\n  return names.map(kind=>{\n    const group=rows.filter(x=>x.kind===kind), known=group.filter(x=>x.state===\"known\").map(x=>x.bytes).sort((a,b)=>a-b);\n    const rank=p=>known.length?known[Math.ceil(known.length*p)-1]:null;\n    return {kind,known:known.length,unknown:group.filter(x=>x.state===\"unknown\").length,invalid:group.filter(x=>x.state===\"invalid\").length,total:known.length?known.reduce((n,v)=>n+BigInt(v),0n).toString():null,p50:rank(.5),p95:rank(.95)};\n  });\n}";
const projectFrom=src=>Function(src+";return project")();
const aggregateFrom=src=>Function(src+";return aggregate")();
const K="reported_compact_jsonrpc_bytes", S="synthetic_utf8_sample_bytes";
const kinds=[K,S,"unverified"];
const table=[[undefined,"unknown"],[null,"unknown"],[0,"known"],[1,"known"],[16,"known"],[9007199254740991,"known"],[-1,"invalid"],[1.5,"invalid"],[true,"invalid"],["1","invalid"],[9007199254740992,"invalid"],[NaN,"invalid"],[Infinity,"invalid"],[{},"invalid"],[[],"invalid"]];
const fixtures=[];for(const kind of kinds)for(const [bytes,state] of table){const expected=kind==="unverified"?{kind:"unsupported",state:"invalid",bytes:null}:{kind,state,bytes:state==="known"?bytes:null};fixtures.push([{kind,bytes,extra:"SYNTHETIC_DISCARD_MARKER",tokens:123,identity:"SYNTHETIC_ID"},expected]);}
const sharedJSON=[
  ["1.0","known",1],["1e0","known",1],["-0.0","known",0],["0e5","known",0],
  ["1.5","invalid",null],["1e-1","invalid",null],["9007199254740991.0","known",9007199254740991],
  ["9007199254740992.0","invalid",null],["-1.0","invalid",null],["true","invalid",null],
  ["false","invalid",null],["null","unknown",null],['"1.0"',"invalid",null],["1e400","invalid",null]
];
for(const kind of kinds)for(const [wire,state,bytes] of sharedJSON){
  const expected=kind==="unverified"?{kind:"unsupported",state:"invalid",bytes:null}:{kind,state,bytes};
  fixtures.push([{kind,bytes:JSON.parse(wire)},expected]);
}
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b)&&Object.is(a.bytes,b.bytes);
const project=projectFrom(scalarSource);let fp=0,fn=0,wrong=0;
for(const [i,e] of fixtures){const x=project(i);if(x.state==="known"&&e.state!=="known")fp++;if(x.state!=="known"&&e.state==="known")fn++;if(!eq(x,e))wrong++;}
assert.equal(fp,0);assert.equal(fn,0);assert.equal(wrong,0);
const variants=[
["coerce string/bool",scalarSource.replace("!Number.isSafeInteger(v)","!Number.isSafeInteger(Number(v))")],
["unknown to zero",scalarSource.replace('state:"unknown",bytes:null','state:"known",bytes:0')],
["drop lower bound",scalarSource.replace(" || v<0","")],
["drop safe integer bound",scalarSource.replace("!Number.isSafeInteger(v)","!Number.isInteger(v)")],
["accept unverified source",scalarSource.replace('if (k!=="reported_compact_jsonrpc_bytes" && k!=="synthetic_utf8_sample_bytes")','if (false)')],
["leak unrelated input",scalarSource.replace('return {kind:k,state:"known",bytes:v===0?0:v};','return {...row,kind:k,state:"known",bytes:v===0?0:v};')],
["conflate kinds",scalarSource.replace('return {kind:k,state:"known",bytes:v===0?0:v};','return {kind:"reported_compact_jsonrpc_bytes",state:"known",bytes:v===0?0:v};')],
["noncanonical negative zero",scalarSource.replace("bytes:v===0?0:v","bytes:v")]
];
const scalarMutants=variants.map(([name,src])=>{assert.notEqual(src,scalarSource);assert(fixtures.some(([i,e])=>!eq(projectFrom(src)(i),e)),name);return name});
const unicode=[["",0],["A",1],["\u00e9",2],["\u6f22",3],["\u{1f642}",4],["a\u00e9\u6f22\u{1f642}",10],["e\u0301",3],["\r\n",2]];
const byteLength=s=>{let n=0;for(const c of s){const k=c.codePointAt(0);if(k>=0xd800&&k<=0xdfff)return null;n+=k<=0x7f?1:k<=0x7ff?2:k<=0xffff?3:4;}return n;};
for(const [v,e] of unicode)assert.equal(byteLength(v),e);
assert.equal(byteLength("\ud800"),null);
const row=(kind,state,bytes=null)=>({kind,state,bytes});
const e=(kind,known,unknown,invalid,total,p50,p95)=>({kind,known,unknown,invalid,total,p50,p95});
const MAX=9007199254740991;
const cases=[
[[],[e(K,0,0,0,null,null,null),e(S,0,0,0,null,null,null)]],
[[row(K,"unknown"),row(K,"invalid"),row(S,"known",0)],[e(K,0,1,1,null,null,null),e(S,1,0,0,"0",0,0)]],
[[row(K,"known",20),row(K,"known",0),row(K,"known",10),row(K,"unknown"),row(S,"known",3),row(S,"known",7)],[e(K,3,1,0,"30",10,20),e(S,2,0,0,"10",3,7)]],
[[row(K,"known",MAX),row(K,"known",MAX)],[e(K,2,0,0,"18014398509481982",MAX,MAX),e(S,0,0,0,null,null,null)]],
[Array.from({length:20},(_,i)=>row(K,"known",i+1)),[e(K,20,0,0,"210",10,19),e(S,0,0,0,null,null,null)]],
[[row(K,"known",MAX),row(K,"known",2)],[e(K,2,0,0,"9007199254740993",2,MAX),e(S,0,0,0,null,null,null)]]
];
const aggregate=aggregateFrom(aggregateSource);for(const [rows,expected] of cases)assert.deepEqual(aggregate(rows),expected);
const aggregateVariants=[
["combine domains",aggregateSource.replace("rows.filter(x=>x.kind===kind)","rows")],
["unknown as zero",aggregateSource.replace('known=group.filter(x=>x.state==="known").map(x=>x.bytes)','known=group.map(x=>x.bytes??0)')],
["unsafe sum",aggregateSource.replace("known.reduce((n,v)=>n+BigInt(v),0n)","known.reduce((n,v)=>n+v,0)")],
["empty as zero",aggregateSource.replace(".toString():null",'.toString():"0"')],
["wrong percentile rank",aggregateSource.replace("Math.ceil(known.length*p)-1","Math.floor(known.length*p)")]
];
const aggregateMutants=aggregateVariants.map(([name,src])=>{assert.notEqual(src,aggregateSource);assert(cases.some(([i,e])=>!eq(aggregateFrom(src)(i),e)),name);return name});
console.log(JSON.stringify({syntheticOnly:true,scalarWorlds:fixtures.length,sharedJSONWorlds:sharedJSON.length*kinds.length,known:fixtures.filter(([,e])=>e.state==="known").length,fp,fn,wrong,scalarMutants:scalarMutants.length,unicodeCases:unicode.length,loneSurrogateRefused:true,aggregateBatches:cases.length,aggregateMutants:aggregateMutants.length,providerCalls:0}));
