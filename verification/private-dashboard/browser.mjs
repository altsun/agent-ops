import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {mkdtemp,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as wait} from "node:timers/promises";
import {createFixtureRouter,FIXTURE_ORIGIN} from "./fixture-router.mjs";

const selectFixture=await createFixtureRouter();
const profile=await mkdtemp(join(tmpdir(),"aoweb-"));
const chrome=spawn(process.env.CHROME_BIN||"chromium",[
  "--headless","--disable-dev-shm-usage","--disable-background-networking",
  "--no-proxy-server","--host-resolver-rules=MAP * ~NOTFOUND",
  ...(process.env.CHROME_NO_SANDBOX==="1"?["--no-sandbox"]:[]),
  `--user-data-dir=${profile}`,"--remote-debugging-pipe","about:blank",
],{stdio:["ignore","ignore","ignore","pipe","pipe"]});
let next=0, buffer="", closed, onRequestPaused;
const requests=new Map();
function stop(error) {
  closed??=error;
  for (const p of requests.values()) p.fail(closed);
}
chrome.on("error",stop);
chrome.on("exit",()=>stop(Error("Chromium exited")));
chrome.stdio[3].on("error",stop);
chrome.stdio[4].on("error",stop);
chrome.stdio[4].setEncoding("utf8");
chrome.stdio[4].on("data",chunk=>{
  buffer+=chunk;
  for(let end;(end=buffer.indexOf("\0"))!==-1;) {
    const line=buffer.slice(0,end);buffer=buffer.slice(end+1);
    try {
      const {id,result,error,method,params,sessionId}=JSON.parse(line);
      if(method==="Fetch.requestPaused") onRequestPaused?.(params,sessionId).catch(stop);
      else if(error) requests.get(id)?.fail(Error(error.message));
      else requests.get(id)?.done(result);
    } catch(error){stop(error);}
  }
});
function cdp(method,params={},sessionId){
  if(closed) return Promise.reject(closed);
  const id=++next;
  return new Promise((resolve,reject)=>{
    const timeout=setTimeout(()=>finish(reject,Error(method+" timeout")),5000);
    function finish(fn,value){clearTimeout(timeout);requests.delete(id);fn(value);}
    requests.set(id,{done:value=>finish(resolve,value),fail:err=>finish(reject,err)});
    chrome.stdio[3].write(JSON.stringify({id,method,params,sessionId})+"\0");
  });
}
try {
  const {targetInfos}=await cdp("Target.getTargets");
  const {sessionId}=await cdp("Target.attachToTarget",{targetId:targetInfos.find(t=>t.type==="page").targetId,flatten:true});
  // Deliver only pre-rendered documents via Chromium's private debugging pipe.
  // Intercept all page HTTP(S) requests, including non-fixture destinations.
  onRequestPaused=async ({requestId,request},eventSessionId)=>{
    assert.equal(eventSessionId,sessionId);
    const {status,headers,body}=selectFixture(request.method,request.url);
    await cdp("Fetch.fulfillRequest",{
      requestId,responseCode:status,
      responseHeaders:Object.entries(headers).map(([name,value])=>({name,value})),
      body:Buffer.from(body,"utf8").toString("base64"),
    },sessionId);
  };
  await cdp("Fetch.enable",{patterns:[{urlPattern:"http://*/*"},{urlPattern:"https://*/*"}]},sessionId);
  const evalPage=async expression=>(await cdp("Runtime.evaluate",{expression,returnByValue:true},sessionId)).result.value;
  async function until(expr) {
    for(let i=0;i<60;i++){
      if(await evalPage(expr)) return;
      await wait(35);
    }
    throw Error("Page did not reach expected state");
  }
  for(const url of [`${FIXTURE_ORIGIN}/?other=fixture`,"https://unrelated-fixture.test/"]){
    await cdp("Page.navigate",{url},sessionId);
    await until(`location.href === ${JSON.stringify(url)} && document.body?.textContent.trim() === "Not a dashboard fixture."`);
  }
  for(const width of [390,1100]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height:960,deviceScaleFactor:1,mobile:false},sessionId);
    await cdp("Page.navigate",{url:`${FIXTURE_ORIGIN}/`},sessionId);
    await until('document.querySelector("h1") && document.querySelector("nav a[aria-current]").textContent === "Model"');
    assert.equal(await evalPage('document.body.scrollWidth <= window.innerWidth'),true);
    assert.equal(await evalPage('document.body.textContent.includes("Dữ liệu giả lập")'),true);
    await evalPage('document.querySelector(\'a[href*="group=project"]\').click()');
    await until('document.querySelector("nav a[aria-current]")?.textContent === "Dự án"');
    assert.equal(await evalPage('document.body.textContent.includes("demo-ui")'),true);
    const totals = await evalPage('document.querySelector(".cards").textContent');
    await evalPage(`document.querySelector('[aria-labelledby="usage"] a[rel="next"]').click()`);
    await until(`location.search.includes("usage_page=2") && document.querySelector('[aria-labelledby="usage"] .row h3')?.textContent === "Fixture 99"`);
    assert.equal(await evalPage('document.querySelector(".cards").textContent'),totals);
    await evalPage(`document.querySelector('[aria-labelledby="cost"] a[rel="next"]').click()`);
    await until(`location.search.includes("usage_page=2&cost_page=2") && document.querySelector('[aria-labelledby="cost"] .row h3')?.textContent === "Fixture 99"`);
    assert.equal(await evalPage('document.querySelector(".cards").textContent'),totals);
    await evalPage('document.querySelector("select").value = "2026-12"; document.querySelector("button").click()');
    await until('document.querySelector("header p")?.textContent.includes("2026-12")');
    assert.equal(await evalPage('document.body.textContent.includes("Chưa biết")'),true);
    assert.equal(await evalPage('document.body.scrollWidth <= window.innerWidth'),true);
    if(width===390 && process.env.DASHBOARD_SCREENSHOT) {
      const shot=await cdp("Page.captureScreenshot",{format:"png"},sessionId);
      await writeFile(process.env.DASHBOARD_SCREENSHOT,Buffer.from(shot.data,"base64"));
    }
  }
  console.log("Chromium 390px and 1100px: view, independent pagers, monthly totals, filters, unknowns, no horizontal overflow, and no off-fixture access.");
} finally {
  chrome.kill();
  await wait(150);
  await rm(profile,{recursive:true,force:true,maxRetries:3});
}
