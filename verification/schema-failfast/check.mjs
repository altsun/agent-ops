import Ajv from "ajv";
import addFormats from "ajv-formats";
import standalone from "ajv/dist/standalone/index.js";
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from "node:fs";
import {createHash} from "node:crypto";
import {createRequire} from "node:module";
import {join,dirname} from "node:path";
import {fileURLToPath} from "node:url";

const P=dirname(fileURLToPath(import.meta.url)), ROOT=join(P,"../.."), requireCjs=createRequire(import.meta.url);
const need=(x,m)=>{if(!x)throw Error(m)};
const sha=x=>createHash("sha256").update(x).digest("hex");
const manifest=JSON.parse(readFileSync(join(P,"manifest.json"),"utf8"));
need(process.argv.length===3,"Usage: node verification/schema-failfast/check.mjs <oracle-output.json>");
const rowsBytes=readFileSync(process.argv[2]);
need(sha(rowsBytes)===manifest.expanded_fixtures_sha256,"precommitted fixture identity");
need(sha(readFileSync(join(ROOT,"scripts/build-schemas.mjs")))===manifest.candidate_generator_sha256,"generator identity");
need(sha(readFileSync(join(ROOT,"package-lock.json")))===manifest.lock_sha256,"lock identity");
for(const [name,version] of Object.entries(manifest.packages)){
 const info=JSON.parse(readFileSync(join(ROOT,"node_modules",name,"package.json"),"utf8"));
 need(info.name===name&&info.version===version,"toolchain package identity "+name);
}
const names=["telemetry-event","ingest-request","ingest-response","expense-import","pricing-import","budget-import","reprice-request","pricing-attestation","dashboard-response","dashboard-snapshot","deepseek-scheduled-pricing-import","deepseek-price-activation","deepseek-billing-mode-declaration"];
const rows=JSON.parse(rowsBytes);
need(rows.length===manifest.expanded_case_count&&names.length===13,"input census");
const tmp=mkdtempSync(join(ROOT,".schema-failfast-fixture-"));
try{
 const beforeAjv=new Ajv({code:{source:true},allErrors:true,strict:true});
 const afterAjv=new Ajv({code:{source:true},allErrors:false,strict:true});
 addFormats(beforeAjv);addFormats(afterAjv);
 const validators=new Map(),families=new Map(),per={};
 for(const name of names){
  const rel="schemas/"+name+".v1.schema.json",schemaBytes=readFileSync(join(ROOT,rel));
  need(sha(schemaBytes)===manifest.schemas[rel],"schema identity "+name);
  const schema=JSON.parse(schemaBytes),file=name+".cjs";
  const before=standalone(beforeAjv,beforeAjv.compile(schema)),after=standalone(afterAjv,afterAjv.compile(schema));
  const actual=join(ROOT,"services/api/src/validation",file);
  need(sha(before)===manifest.baseline_generated[file]&&sha(after)===manifest.candidate_generated[file]&&sha(readFileSync(actual))===manifest.candidate_generated[file],"generated identity "+file);
  const baseline=join(tmp,file);writeFileSync(baseline,before,{flag:"wx"});
  validators.set(file,[requireCjs(baseline),requireCjs(actual)]);
 }
 let accepted=0,rejected=0,maxBefore=0,maxAfter=0,strictReduction=0,alwaysAcceptKilled=0,alwaysRejectKilled=0;
 const alwaysAccept=()=>true,alwaysReject=()=>false;
 for(const r of rows){
  const [a,b]=validators.get(r.name+".cjs");
  const x=a(structuredClone(r.value)),ea=a.errors?.length??0;
  const y=b(structuredClone(r.value)),eb=b.errors?.length??0;
  need(x===r.expected&&y===r.expected&&typeof x==="boolean","independent oracle disagreement "+r.name+" "+r.case_id);
  need(eb<=manifest.candidate_error_count_bound,"precommitted diagnostic count bound "+r.name+" "+r.case_id);
  if(alwaysAccept(r.value)!==r.expected)alwaysAcceptKilled++;
  if(alwaysReject(r.value)!==r.expected)alwaysRejectKilled++;
  if(!r.expected){rejected++;need(eb>0,"nonvacuous rejection");}
  else{accepted++;need(ea===0&&eb===0,"valid error state stale");}
  if(eb<ea)strictReduction++;
  maxBefore=Math.max(maxBefore,ea);maxAfter=Math.max(maxAfter,eb);
  const stats=per[r.name]??={cases:0,baselineMax:0,candidateMax:0};
  stats.cases++;stats.baselineMax=Math.max(stats.baselineMax,ea);stats.candidateMax=Math.max(stats.candidateMax,eb);
  if(r.resource_family?.endsWith(":extra")&&!r.expected){
   const l=families.get(r.resource_family)??[];l.push({n:r.repeat,ea,eb});families.set(r.resource_family,l);
  }
 }
 let flatFamilies=0,accumulatingFamilies=0;
 for(const [name,list] of families){
  need(list.length===7,"family census "+name);
  need(new Set(list.map(x=>x.eb)).size===1,"candidate accumulated extra-property errors "+name);
  flatFamilies++;
  if(list.find(x=>x.n===64).ea>list.find(x=>x.n===1).ea)accumulatingFamilies++;
 }
 need(accepted===manifest.expected_valid&&rejected===manifest.expected_invalid&&alwaysAcceptKilled>0&&alwaysRejectKilled>0&&flatFamilies===17&&accumulatingFamilies===17&&strictReduction>0&&maxBefore>manifest.candidate_error_count_bound,"non-vacuity / allErrors restoration mutant");
 console.log(JSON.stringify({node:process.version,fixture_sha256:sha(rowsBytes),cases:rows.length,accepted,rejected,validators:validators.size,precommittedBound:manifest.candidate_error_count_bound,maxBefore,maxAfter,strictReduction,flatFamilies,accumulatingFamilies,alwaysAcceptKilled,alwaysRejectKilled,per,limits:"Finite synthetic validation and diagnostic-count resource proof, not unbounded memory/time or total availability."},null,2));
}finally{rmSync(tmp,{recursive:true,force:true});}
