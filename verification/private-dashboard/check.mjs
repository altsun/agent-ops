// Bounded oracle over request/auth/route classes; calls the real Worker handler.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHandler} from "../../services/dashboard/worker.mjs";
import {AUD,EMAIL,NOW,env,fakeReport} from "./fixtures.mjs";

const modes = ["synthetic","live",undefined];
const audiences = [AUD,"b".repeat(64),undefined];
const identities = ["owner","case","other","missing","exception","no-context"];
const paths = ["/","/?group=project","/?group=day","/?group=device","/?group=model&group=day","/?month=2026-09","/?url=other","/v1/usage","/index.html"];
const methods = ["GET","POST","HEAD","OPTIONS"];
const configs = [{...env},{...env,DASHBOARD_OWNER_EMAIL:"invalid"},{...env,DASHBOARD_ACCESS_AUD:undefined}];
async function check(make, {mode,aud,identity,path,method,config}) {
  const calls=[];
  const handler = make({clock:()=>NOW,transport:(url,options)=>{calls.push({url,options});return fakeReport(url);}});
  const emails={owner:EMAIL,case:EMAIL.toUpperCase(),other:"outside@example.test",missing:undefined};
  const access=identity==="no-context"?undefined:{aud,async getIdentity(){
    if(identity==="exception") throw Error("fixture identity failure");
    return {email:emails[identity]};
  }};
  const request=new Request("https://dashboard.example.test"+path,{method,
    headers:{"cf-access-authenticated-user-email":EMAIL,"cf-access-jwt-assertion":"purported-token"}});
  const response=await handler(request,{...config,DASHBOARD_MODE:mode},{access});
  const authenticated=config===configs[0]&&aud===AUD&&["owner","case"].includes(identity);
  let expected;
  if (!authenticated) expected=403;
  else if (method!=="GET") expected=405;
  else if (["/v1/usage","/index.html"].includes(path)) expected=404;
  else if (!["/","/?group=project","/?group=day"].includes(path)) expected=400;
  else expected=mode===undefined?503:200;
  assert.equal(response.status,expected);
  const allowedRead=expected===200&&mode==="live";
  assert.equal(calls.length,allowedRead?(path==="/?group=project"?3:2):0,"non-admitted and synthetic flows must not read reports");
  if(allowedRead) {
    const actual=calls.map(({url,options})=>[new URL(url).origin,new URL(url).pathname,options.method,options.redirect]);
    for(const [,p,m,red] of actual) {
      assert.ok(["/v1/usage","/v1/costs","/v1/projects"].includes(p));
      assert.deepEqual([m,red],["GET","error"]);
    }
    assert.ok(actual.every(([origin])=>origin===env.DASHBOARD_REPORT_ORIGIN));
  }
  assert.match(response.headers.get("cache-control"),/no-store/);
  assert.doesNotMatch(await response.text(),/fixture-only-never-a-real-secret|purported-token/);
}
let checked=0;
for(const mode of modes) for(const aud of audiences) for(const identity of identities)
for(const path of paths) for(const method of methods) for(const config of configs) {
  await check(createHandler,{mode,aud,identity,path,method,config});
  checked++;
}
const source=readFileSync(new URL("../../services/dashboard/worker.mjs",import.meta.url),"utf8");
const base={mode:"live",aud:AUD,identity:"owner",path:"/",method:"GET",config:configs[0]};
for(const [old,bad,model] of [
  ['if (!allowed) return fail(403);','if (false) return fail(403);',{...base,identity:"other"}],
  ['if (request.method !== "GET") return fail(405);','if (false) return fail(405);',{...base,method:"POST"}],
  ['redirect:"error"','redirect:"follow"',base],
  ['data = mode === "live" ? await reports','data = true ? await reports',{...base,mode:"synthetic"}],
  ['url.pathname !== "/"','false',{...base,path:"/v1/usage"}],
  ['private, no-store','public, max-age=3600',base],
]) {
  const mutant=source.replace(old,bad);
  assert.notEqual(mutant,source);
  const {createHandler:badHandler}=await import("data:text/javascript;base64,"+Buffer.from(mutant).toString("base64"));
  await assert.rejects(check(badHandler,model),assert.AssertionError);
}
console.log(`Private dashboard: ${checked} bounded request states and 6 rejected negative controls.`);
