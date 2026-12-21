// Execute: node verification/token-pass/check.mjs (Node 22+; stdlib only).
import { assess, subscription } from "./model.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

function validFixtureMetadata(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value) &&
    Object.keys(value).sort().join(",") === "fixture_id,synthetic" &&
    value.fixture_id === "token-pass-model" && value.synthetic === true;
}

function oracle(state, request) {
  // This deliberately uses discrete slot sets and explicit interval endpoints,
  // instead of the implementation's remaining-capacity subtraction.
  const { plan, from, until, allowance, spent, window } = state;
  const { at, debit, credential, servedBy } = request;
  const invalid = !state.cycleObserved || (plan === "base" && !state.windowObserved) ||
    !request.active || !request.featured || request.paidFallbackAuthorized !== false ||
    at < from || at >= until || !["scoped", "standard"].includes(credential);
  if (invalid) return {kind:"unknown", reasons:[], status:null, next:null};
  const slotSet = (size, consumed) => new Set(
    Array.from({length:size}, (_, i)=>i+1).filter(position => position > consumed));
  const expired = window === null || at >= window.start + 5*60;
  const start = expired ? at : window.start;
  const used = expired ? 0 : window.used;
  const required = Array.from({length:debit}, (_,i)=>i+1);
  const occupied = (size, consumed) => required
    .map(position => position + consumed)
    .some(position => !slotSet(size,consumed).has(position));
  const month = occupied(allowance,spent);
  const burst = plan === "base" && occupied(allowance * 0.2,used);
  const cases = [
    [month && burst, ["month","window"], null],
    [month, ["month"], spent === allowance ? 403 : null],
    [burst, ["window"], used === allowance * 0.2 ? 429 : null],
  ];
  const blocked = cases.find(row => row[0]);
  if (blocked) {
    const scoped = credential === "scoped";
    return {kind:scoped ? "blocked" : "metered-fallback-blocked", reasons:blocked[1], status:scoped ? blocked[2] : null, next:null};
  }
  if (servedBy !== "token-pass") return {kind:"unconfirmed",reasons:[],status:null,next:null};
  return {kind:"covered",reasons:[],status:null,next:{...state,spent:spent+debit,window:plan==="base"?{start,used:used+debit}:null}};
}
const state = {plan:"base",from:0,until:1000,allowance:20,spent:4,window:{start:0,used:4},cycleObserved:true,windowObserved:true};
const request = {at:299,debit:1,credential:"scoped",servedBy:"token-pass",active:true,featured:true,paidFallbackAuthorized:false};
const fixtureMetadata = JSON.parse(readFileSync(new URL("./fixtures.metadata.json", import.meta.url), "utf8"));
assert.equal(validFixtureMetadata(fixtureMetadata), true, "missing or invalid synthetic fixture metadata");
for (const invalid of [null, [], {}, {synthetic:true}, {fixture_id:"token-pass-model"},
  {fixture_id:"token-pass-model",synthetic:false},
  {fixture_id:"token-pass-model",synthetic:true,extra:true}]) {
  assert.equal(validFixtureMetadata(invalid), false, "invalid synthetic fixture metadata accepted");
}
assert.ok(!["fixture_id", "synthetic"].some(key => key in state || key in request),
  "fixture metadata must remain outside modeled inputs");
const frame = [];
const signatures = new Set();
function fixture(s,r) { frame.push([s,r,oracle(s,r)]); }
for (const plan of ["base","plus"])
  for (const allowance of [5,10,20])
    for (let spent=0;spent<=allowance;spent++)
      for (const window of [null,...(plan==="base"?Array.from({length:Math.min(spent,allowance/5)},(_,i)=>({start:0,used:i+1})):[])])
        for (const at of [0,1,299,300,301,999,1000])
          for (const debit of [1,2,4,5,20,21])
            for (const credential of ["scoped","standard"])
              for (const servedBy of ["token-pass","standard","unknown"])
                fixture({...state,plan,allowance,spent,window},{...request,at,debit,credential,servedBy});
for (const partial of [{active:null},{featured:null},{credential:null},{paidFallbackAuthorized:true},{}]) {
  fixture(state,{...request,...partial});
  fixture({...state,windowObserved:false},{...request,...partial});
  fixture({...state,cycleObserved:false},{...request,...partial});
}
for (const [s,r,expected] of frame) {
  const before=JSON.stringify(s);
  const actual=assess(s,r);
  assert.deepEqual(actual,expected);
  assert.equal(JSON.stringify(s),before);
  signatures.add([actual.kind,actual.reasons.join("+"),actual.status].join("|"));
}
for (const witness of ["covered||","unconfirmed||","unknown||","blocked|month|403",
                       "blocked|window|429","blocked|month+window|","metered-fallback-blocked|window|"]) {
  assert.ok(signatures.has(witness),"missing reachable outcome: "+witness);
}
assert.equal(subscription.base.monthlyTeamFeeCents,500);
assert.equal(subscription.plus.monthlyTeamFeeCents,2000);
assert.equal(subscription.base.windowMinutes,300);
assert.equal(subscription.plus.windowMinutes,null);

// Two passing models under one aggregate key: separate featured identities cannot create another allowance.
const a=assess({...state,spent:0,window:null},{...request,debit:4,model:"A"});
assert.equal(a.kind,"covered");
assert.equal(assess(a.next,{...request,model:"B"}).status,429);
const b=assess(a.next,{...request,at:599,debit:4,model:"B"});
assert.deepEqual([b.kind,b.next.spent,b.next.window.start],["covered",8,599]);

const raw=readFileSync(new URL("./model.mjs",import.meta.url),"utf8");
const faults=[
 ["skip-month","r.debit > monthLeft","false"],
 ["skip-window","r.debit > windowLeft","false"],
 ["endpoint-inclusive","r.at >= s.until","r.at > s.until"],
 ["sliding-window","{start: window.start, used: window.used + r.debit}","{start: r.at, used: window.used + r.debit}"],
 ["window-inclusive","prior.start < 300","prior.start <= 300"],
 ["allow-paid-fallback",'"metered-fallback-blocked"','"paid-fallback"'],
 ["count-unconfirmed",'r.servedBy !== "token-pass"','false'],
 ["skip-cycle-evidence","s.cycleObserved !== true","false"],
];
for (const [name,needle,replacement] of faults) {
  assert.ok(raw.includes(needle),name);
  const variant=raw.replace(needle,replacement);
  const {assess:mutant}=await import("data:text/javascript;base64,"+Buffer.from(variant).toString("base64"));
  assert.ok(frame.some(([s,r,expected])=> {
    try { assert.deepEqual(mutant(s,r),expected); return false; } catch { return true; }
  }),"surviving mutation: "+name);
}
console.log(`PASS ${frame.length} bounded cases; ${signatures.size} decision signatures; ${faults.length}/${faults.length} mutants rejected; 2 shared-window controls`);
