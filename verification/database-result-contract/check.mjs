import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {stripTypeScriptTypes} from 'node:module';
import {runInNewContext} from 'node:vm';
import Ajv from 'ajv';
import addFormats from 'ajv-formats';
import responseValidator from '../../services/api/src/validation/ingest-response.cjs';
import * as actual from '../../services/api/src/database-result.ts';
const require=(ok,m)=>{if(!ok)throw Error(m)};
const sha=x=>createHash('sha256').update(x).digest('hex');
const bindings={
 'schemas/ingest-response.v1.schema.json':'92d22dde59995d0a4a9f3177dc77f37f7acab43c954ed9100e4613d857a60bec',
 'services/api/src/validation/ingest-response.cjs':'e0912e5aa3f0b41b8a96ba15feb0d44149d2785050b8e837459736fcb7ed7054',
 'scripts/build-schemas.mjs':'68853cd5f8e34e2b9a9fa680abc70ed4b211a2ccfe05c82bcb14b6ad613713fd',
 'services/api/src/database-result.ts':'009bdba524a0c420925d39c0cc970717605dc655b4945603794f25f87d143a3f',
 'services/api/src/index.ts':'b9447564f784223954fec4bc27f3dd0fec00119c99037b896fc54b55d1622eb5',
 'services/api/src/management.ts':'b71e1ba634b71909d27a40bf2c0bb753d5368d0b0a2f6c4f0c6273bcb649e469',
 'services/api/tests/database.test.ts':'933cea8cb857b3b0c41c4fe68187d21be8a1063448115e61f214cbaaa1f952ff',
 'services/api/tests/contract.test.ts':'e9d67699799e6593041e18677180c27108077df62388a2908e7b04e2e159aa8d',
 'services/api/tests/database-result-contract.test.ts':'939599a679961900c54eb83bd4b98e3f72373d9563b20062cfdce89e781db729'
};
const root=new URL('../../',import.meta.url);
for(const [p,h] of Object.entries(bindings))require(sha(readFileSync(new URL(p,root)))===h,'source identity '+p);
const source=readFileSync(new URL('services/api/src/database-result.ts',root),'utf8');
const objects=[['plain',{},'object'],['nullproto',Object.create(null),'object'],['null',null,'bad'],
 ['scalar','fixture','bad'],['number',3,'bad'],['date',new Date(0),'bad'],
 ['empty',[],'array'],['records',[{}],'array'],['mixed',[{},null],'bad'],['hole',Array(1),'bad']];
const carriers=[
 ['one',v=>[{result:v}],true],['none',()=>[],false],['two',v=>[{result:v},{result:v}],false],
 ['wrong-key',v=>[{different:v}],false],['extra',v=>[{result:v,extra:0}],false],
 ['null-row',()=>[null],false],['array-row',v=>[[v]],false],['inherited',v=>[Object.create({result:v})],false],
 ['not-array',v=>({result:v}),false],['hole',()=>Array(1),false],
 ['nullproto',v=>[Object.assign(Object.create(null),{result:v})],true]
];
let mutationMode=false;
function invoke(fn,...args){try{return {ok:true,value:fn(...args)}}catch(e){require(e?.message==='database_result_contract' || (mutationMode&&e?.name==='TypeError'),'unexpected error');return {ok:false}}}
function scalarModel(f){
 let cases=0,accepted=0,rejected=0,mismatch=0;
 for(const [_,v,kind] of objects)for(const [__,wrap,rowOK] of carriers)for(const target of ['object','array']){
  const want=rowOK&&kind===target;
  const got=invoke(target==='object'?f.databaseRecord:f.databaseRecords,wrap(v),'result');
  if(got.ok!==want||(got.ok&&got.value!==v))mismatch++;
  cases++;want?accepted++:rejected++;
 }
 return {cases,accepted,rejected,mismatch};
}
const eventShapes=[
 ['a',{event_id:'a'},true,'a'],['b',{event_id:'b'},true,'b'],['c',{event_id:'c'},true,'c'],
 ['null',null,false,null],['missing',{},false,null],['inherited',Object.create({event_id:'a'}),false,null],
 ['numeric',{event_id:1},false,null],['array',[],false,null],['uppercase',{event_id:'A'},false,null]
];
function* arrays(n,seq=[]){if(seq.length===n){yield seq;return}for(const x of eventShapes)yield* arrays(n,[...seq,x]);}
function ingestModel(f){
 let cases=0,accepted=0,rejected=0,mismatch=0;
 for(const [ids,labels] of [[[],[]],[['a'],['a']],[['A'],['a']],[['b'],['b']],[['a','b'],['a','b']],[['A','b'],['a','b']],[['b','a'],['a','b']],[['a','a'],null],[['a','A'],null],[['a',1],null]])for(let n=0;n<=3;n++)for(const seq of arrays(n)){
  const names=seq.map(x=>x[3]),valid=seq.every(x=>x[2]);
  const want=valid&&labels!==null&&JSON.stringify(names.slice().sort())===JSON.stringify(labels);
  const value=seq.map(x=>x[1]);const got=invoke(f.databaseIngestResults,[{results:value}],ids);
  if(got.ok!==want||(got.ok&&got.value!==value))mismatch++;
  cases++;want?accepted++:rejected++;
 }
 for(const r of [[],[{results:[]} ,{results:[]}],[{results:null}],[{wrong:[]}],[{results:[{}]}]]){
  if(invoke(f.databaseIngestResults,r,[]).ok)mismatch++;cases++;rejected++;
 }
 return {cases,accepted,rejected,mismatch};
}
const scalar=scalarModel(actual),ingest=ingestModel(actual);
require(scalar.mismatch===0&&ingest.mismatch===0&&scalar.accepted>0&&ingest.accepted>0&&scalar.rejected>0&&ingest.rejected>0,'oracle mismatch or vacuity');
function variant(replacements){
 let s=source;
 for(const [old,next] of replacements){require(s.split(old).length===2,'mutation anchor');s=s.replace(old,next);}
 s=stripTypeScriptTypes(s,{mode:'strip'}).replaceAll('export function','function');
 return runInNewContext(s+'\n({databaseRecord,databaseRecords,databaseIngestResults})',{Object,Array,Set,Error});
}
const mutants={
 row_count: [['rows.length!==1 || ','']],
 extra_field: [[' || Object.keys(rows[0]).length!==1','']],
 object_shape: [["if(!record(value)) throw Error('database_result_contract');","if(false) throw Error('database_result_contract');"]],
 array_member: [["for(const row of value) if(!record(row)) throw Error('database_result_contract');","for(const row of value) if(false) throw Error('database_result_contract');"]],
 canonical_expected:[["return id.toLowerCase();","return id;"]],
 event_identity:[["if(!Object.hasOwn(row,'event_id') || typeof id!=='string' ||\n       id!==id.toLowerCase() || !remaining.delete(id))","if(false)"],["if(remaining.size!==0) throw Error('database_result_contract');","if(false) throw Error('database_result_contract');"]]
};
let killed={};mutationMode=true;
for(const [name,r] of Object.entries(mutants)){const f=variant(r);const bad=scalarModel(f).mismatch+ingestModel(f).mismatch;require(bad>0,'mutation survived '+name);killed[name]=bad;}
const schemaBytes=readFileSync(new URL('schemas/ingest-response.v1.schema.json',root),'utf8');
const oldSchema=schemaBytes.replace(',\n                  "session_source_conflict"','');
require(sha(oldSchema)==='1aedeb6cedbfed6380565b596f2695233b2b5c86d53c6ff2b93d96df237d22b3','historical schema inverse');
const historical=JSON.parse(readFileSync(new URL('verification/schema-failfast/manifest.json',root),'utf8'));
let unchanged=0;
for(const [file,h] of Object.entries(historical.candidate_generated)){
 if(file==='ingest-response.cjs')continue;
 require(sha(readFileSync(new URL('services/api/src/validation/'+file,root)))===h,'unrelated generated validator changed '+file);
 unchanged++;
}
require(unchanged===12,'other validator count');
const ajv=new Ajv({allErrors:false,strict:true});addFormats(ajv);
const prior=ajv.compile(JSON.parse(oldSchema));
const codes=['invalid_event','event_id_conflict','device_mismatch','project_unregistered','session_source_conflict'];
const validID='00000000-0000-4000-8000-000000000001';
const envelope={schema_version:1,batch_id:validID,received_at:'2026-12-25T00:00:00Z'};
let schemaCases=0,schemaGood=0,schemaBad=0,oldMismatch=0;
for(const code of [...codes,'unknown','',null])for(const status of ['accepted','duplicate','rejected'])for(const retryable of [true,false,null]){
 const result={event_id:validID,status,code,retryable};
 const want=status==='rejected'&&codes.includes(code)&&typeof retryable==='boolean';
 const x={...envelope,results:[result]};
 require(responseValidator(x)===want,'response schema oracle mismatch');
 const oldWant=want&&code!=='session_source_conflict';
 require(prior(x)===oldWant,'prior schema unexpected');
 if(oldWant!==want)oldMismatch++;
 schemaCases++;want?schemaGood++:schemaBad++;
}
for(const status of ['accepted','duplicate']){
 const x={...envelope,results:[{event_id:validID,status}]};
 require(responseValidator(x)&&prior(x),'ordinary accepted result');schemaCases++;schemaGood++;
}
require(oldMismatch===2&&schemaGood>0&&schemaBad>0,'historical missing-code mutant');
const responseSchema={cases:schemaCases,accepted:schemaGood,rejected:schemaBad,historical_missing_code_controls:oldMismatch,unchanged_other_validators:unchanged};
console.log(JSON.stringify({responseSchema,node:process.version,bindings,scalar,ingest,mutants:killed,limits:'Finite JSON row/cardinality/identity admission only; actual handler tests separately cover response schema and HTTP 503. No guarantee of DB provenance, commit status, or arbitrary payload validity.'},null,2));
