import {readFileSync} from 'node:fs';
import {stripTypeScriptTypes} from 'node:module';
import {runInNewContext} from 'node:vm';
import {createHash} from 'node:crypto';
const require=(ok,m)=>{if(!ok)throw Error(m)};
const path='services/dashboard/local-snapshot/listen.ts';
const after=readFileSync(new URL('../../'+path,import.meta.url),'utf8');
const before=after.replace('        url.hostname.length>253 ||\n','');
const receipt={patch_old_sha256:'4ef51ab854fa441ca7b41f557c7b21dc44bb4aedcd54678e461ec789560297c9',patch_new_sha256:'6a2056f41e4f4a24f8d4ae4372a78efb04ba314a15739aaa1c1a7a32f98b6879',head:'db1bcba1cf0794a03d5490b7b473c0b172ee2550'};
const sha=s=>createHash('sha256').update(s).digest('hex');
require(sha(before)===receipt.patch_old_sha256&&sha(after)===receipt.patch_new_sha256,'identity');
const anchor='        url.hostname.length>253 ||\n';
require(after.replace(anchor,'')===before&&after.split(anchor).length===2,'inverse exactly one line');
function load(s){
 const from=s.indexOf('export function productionReadPoolConfig('),to=s.indexOf('export async function verifyReadOnly(',from);
 require(from>=0&&to>from,'source projection');
 const fn=s.slice(from,to).replace('export function','function');
 const js=stripTypeScriptTypes(fn,{mode:'strip'});
 return runInNewContext(js+'\nproductionReadPoolConfig',{URL,decodeURIComponent});
}
const base=load(before),candidate=load(after);
const oracle=host=>{
 const labels=host.split('.');
 if(labels.length<3||labels.slice(-2).join('.').toLowerCase()!=='neon.tech')return false;
 const n=1+labels.reduce((a,b)=>a+1+b.length,0);
 return n<=255&&labels.every(x=>x.length>=1&&x.length<=63&&/[a-z0-9]/i.test(x[0])&&/[a-z0-9]/i.test(x.at(-1))&&[...x].every(c=>'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-'.includes(c)));
};
const evaluate=(fn,host)=>{try{
 const r=fn({ENVIRONMENT:'production',DATABASE_URL:'postgresql://fixture_user:fixture_value@'+host+'/fixture_db?sslmode=verify-full'});
 require(r.host.toLowerCase()===host.toLowerCase()&&r.ssl.rejectUnauthorized===true&&r.port===5432&&r.max===1&&r.query_timeout===5500,'configuration invariants');
 return true;
}catch(e){if(e.message!=='production_neon_verify_full_required')throw e;return false;}};
const hosts=[];
for(const a of [1,2,60,61,62,63,64])for(const b of [1,2,62,63,64])for(const c of [1,2,62,63,64])for(const q of [1,49,50,51,52,53,63,64])hosts.push([a,b,c,q].map(n=>'a'.repeat(n)).join('.')+'.neon.tech');
hosts.push('fixture.neon.tech','fixture-test.neon.tech','A.neon.tech','a-.neon.tech','-a.neon.tech','fixture.example.invalid');
let matches=0,allowed=0,denied=0,baselineOver=0,otherMismatch=0;
for(const h of hosts){const expect=oracle(h),actual=evaluate(candidate,h),prior=evaluate(base,h);require(actual===expect,'candidate oracle mismatch length '+h.length);matches++;if(expect)allowed++;else denied++;if(prior!==expect){if(h.length>253&&prior&&!expect)baselineOver++;else otherMismatch++}}
const edge253=[63,63,63,51].map(n=>'a'.repeat(n)).join('.')+'.neon.tech';
const edge254=[63,63,63,52].map(n=>'a'.repeat(n)).join('.')+'.neon.tech';
require(edge253.length===253&&edge254.length===254,'boundary lengths');
require(evaluate(candidate,edge253)&&!evaluate(candidate,edge254)&&evaluate(base,edge254),'nonvacuity and removed-guard mutant');
require(baselineOver>0&&otherMismatch===0,'specific baseline excess and no other oracle discrepancy');
console.log(JSON.stringify({cases:matches,accepted:allowed,rejected:denied,baseline_overlimit_only:baselineOver,other_mismatch:otherMismatch,boundary_253:true,boundary_254_rejected:true,removed_guard_mutant:true,scope:'synthetic URL parsing and explicit host byte bound only, no connection or production environment',head:receipt.head})); 
