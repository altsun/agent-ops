import "./admission-check.mjs";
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
  assert.equal(calls.length,allowedRead?2:0,"non-admitted and synthetic flows must not read reports");
  if(allowedRead) {
    const actual=calls.map(({url,options})=>[new URL(url).origin,new URL(url).pathname,options.method,options.redirect]);
    for(const [,p,m,red] of actual) {
      assert.ok(["/v1/dashboard/usage","/v1/dashboard/costs"].includes(p));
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
const workerURL=new URL("../../services/dashboard/worker.mjs",import.meta.url);
const viewURL=new URL("./site/view.mjs",workerURL);
const viewSource=readFileSync(viewURL,"utf8").replace(
  '"./window.mjs"',JSON.stringify(new URL("./window.mjs",viewURL).href));
const clientURL=new URL("./report-client.mjs",workerURL);
const clientSource=readFileSync(clientURL,"utf8").replace('"./report-policy.mjs"',
  JSON.stringify(new URL("./report-policy.mjs",clientURL).href));
const source=readFileSync(workerURL,"utf8").replace(
  '"./report-client.mjs"',JSON.stringify(clientURL.href)).replace(
  '"./site/view.mjs"',JSON.stringify(viewURL.href)).replaceAll(
  '"./report-policy.mjs"', JSON.stringify(new URL("./report-policy.mjs",workerURL).href))
  .replaceAll('"../api/src/validation/dashboard-response.cjs"',
    JSON.stringify(new URL("../api/src/validation/dashboard-response.cjs",workerURL).href));
const base={mode:"live",aud:AUD,identity:"owner",path:"/",method:"GET",config:configs[0]};
for(const [old,bad,model] of [
  ['if (!allowed) return fail(403);','if (false) return fail(403);',{...base,identity:"other"}],
  ['if (request.method !== "GET") return fail(405);','if (false) return fail(405);',{...base,method:"POST"}],
  ['redirect:"error"','redirect:"follow"',base],
  ['data = mode === "live" ? await reports','data = true ? await reports',{...base,mode:"synthetic"}],
  ['url.pathname !== "/"','false',{...base,path:"/v1/usage"}],
  ['private, no-store','public, max-age=3600',base],
]) {
  const dataURL = code => "data:text/javascript;base64,"+Buffer.from(code).toString("base64");
  const mutant = old.startsWith("private,") ?
    source.replace(JSON.stringify(viewURL.href),JSON.stringify(dataURL(viewSource.replace(old,bad)))) :
    old.startsWith("redirect:") ?
      source.replace(JSON.stringify(clientURL.href),JSON.stringify(dataURL(clientSource.replace(old,bad)))) :
      source.replace(old,bad);
  if (old.startsWith("private,")) assert.ok(viewSource.includes(old));
  if (old.startsWith("redirect:")) assert.ok(clientSource.includes(old));
  assert.notEqual(mutant,source);
  const {createHandler:badHandler}=await import("data:text/javascript;base64,"+Buffer.from(mutant).toString("base64"));
  await assert.rejects(check(badHandler,model),assert.AssertionError);
}
console.log(`Private dashboard: ${checked} bounded request states and 6 rejected negative controls.`);

const metadata = JSON.parse(readFileSync(new URL("./fixture-metadata.json",import.meta.url),"utf8"));
for(const path of ["browser.mjs","check.mjs","fixture-router.mjs","fixtures.mjs","regression.mjs"]) {
  assert.equal(metadata.fixtures[`verification/private-dashboard/${path}`]?.synthetic,true);
}

const fixtureModule = new URL("./fixture-router.mjs",import.meta.url);
const {createFixtureRouter} = await import(fixtureModule);
async function checkFixture(make) {
  const expectedOrigin = "http://dashboard-fixture.test";
  const rendered=[];
  const select = await make(async (req, settings) => {
    assert.equal(settings.DASHBOARD_MODE,"synthetic");
    const url = new URL(req.url);
    assert.equal(url.origin,expectedOrigin);
    const target=url.pathname+url.search;
    rendered.push(target);
    return new Response("Prepared document: "+target);
  });
  const valid = ["/",...["model","project","day"].flatMap(group =>
    ["2027-01","2026-12","2026-11"].flatMap(month=>{
      const base=`/?group=${group}&month=${month}`;
      return group==="day"?[base]:[base,base+"&usage_page=2",base+"&cost_page=2",base+"&usage_page=2&cost_page=2"];
    }))];
  assert.deepEqual(new Set(rendered),new Set(valid));
  assert.equal(rendered.length,valid.length);
  const invalid = ["/missing","/?group=project","/?group=project&month=2026-12&month=2026-11",
    "/?group=project&month=2026-12&extra=unrecognized","/?month=2026-12&group=project",
    "http://fixture.invalid/","/?group=unknown&month=2026-12","/?group=model&month=2026-10",
    "/?group=model&month=2026-12#ignored","/?group=model&month=%32%30%32%36-12",
    "/?group=model&month=2026-12&"].map(target=>expectedOrigin+target)
    .concat(["https://dashboard-fixture.test/","http://dashboard-fixture.test:80/",
      "http://dashboard-fixture.test.invalid/","http://dashboard-fixture.test@unrelated.test/",
      "http://unrelated.test/","/","",undefined]);
  const validUrls=valid.map(target=>expectedOrigin+target);
  let states = 0;
  for(const method of ["GET","POST","HEAD","OPTIONS",undefined]) for(const target of [...validUrls,...invalid]) {
    const expected = method==="GET"&&validUrls.includes(target);
    const chosen = select(method,target);
    assert.equal(chosen.status,expected?200:404);
    if(expected) assert.equal(chosen.body,"Prepared document: "+target.slice(expectedOrigin.length));
    else {
      assert.equal(chosen.body,"Not a dashboard fixture.");
      assert.match(chosen.headers["Content-Type"],/^text\/plain/);
    }
    assert.equal(rendered.length,valid.length,"No network input can cause rendering");
    states++;
  }
  return states;
}
const fixtureStates=await checkFixture(createFixtureRouter);
const fixtureSource = readFileSync(fixtureModule,"utf8")
  .replace('"../../services/dashboard/worker.mjs"',JSON.stringify(new URL("../../services/dashboard/worker.mjs",import.meta.url).href))
  .replace('"./fixtures.mjs"',JSON.stringify(new URL("./fixtures.mjs",import.meta.url).href));
for(const [original,changed] of [
  ['method==="GET"','true'],
  ['pages.get(url)??notFound','pages.get(url)??pages.get(FIXTURE_ORIGIN+"/")'],
]) {
  const mutant=fixtureSource.replace(original,changed);
  assert.notEqual(mutant,fixtureSource);
  const {createFixtureRouter:make}=await import("data:text/javascript;base64,"+Buffer.from(mutant).toString("base64"));
  await assert.rejects(checkFixture(make),assert.AssertionError);
}
console.log(`Fixture router: ${fixtureStates} bounded method/target states and 2 rejected negative controls; synthetic metadata present.`);
