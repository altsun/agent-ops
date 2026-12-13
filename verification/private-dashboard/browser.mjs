import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {createServer} from "node:http";
import {mkdtemp,rm,writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as wait} from "node:timers/promises";
import {createHandler} from "../../services/dashboard/worker.mjs";
import {context,env,NOW} from "./fixtures.mjs";

const localEnv={...env,DASHBOARD_MODE:"synthetic"};
const handler=createHandler({clock:()=>NOW,transport(){throw Error("no external requests");}});
const server=createServer(async (req,res)=>{
  const origin=`http://127.0.0.1:${server.address().port}`;
  const url=new URL(req.url,origin);
  const response=await handler(new Request(url),localEnv,context);
  res.writeHead(response.status,Object.fromEntries(response.headers)).end(await response.text());
});
await new Promise(resolve=>server.listen(0,"127.0.0.1",resolve));
const profile=await mkdtemp(join(tmpdir(),"aoweb-"));
const chrome=spawn(process.env.CHROME_BIN||"chromium",[
  "--headless","--disable-dev-shm-usage","--disable-background-networking",
  ...(process.env.CHROME_NO_SANDBOX==="1"?["--no-sandbox"]:[]),
  `--user-data-dir=${profile}`,"--remote-debugging-pipe","about:blank",
],{stdio:["ignore","ignore","ignore","pipe","pipe"]});
let next=0, buffer="", closed;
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
      const {id,result,error}=JSON.parse(line);
      if(error) requests.get(id)?.fail(Error(error.message));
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
  const evalPage=async expression=>(await cdp("Runtime.evaluate",{expression,returnByValue:true},sessionId)).result.value;
  async function until(expr) {
    for(let i=0;i<60;i++){
      if(await evalPage(expr)) return;
      await wait(35);
    }
    throw Error("Page did not reach expected state");
  }
  for(const width of [390,1100]){
    await cdp("Emulation.setDeviceMetricsOverride",{width,height:960,deviceScaleFactor:1,mobile:false},sessionId);
    await cdp("Page.navigate",{url:`http://127.0.0.1:${server.address().port}/`},sessionId);
    await until('document.querySelector("h1") && document.querySelector("nav a[aria-current]").textContent === "Model"');
    assert.equal(await evalPage('document.body.scrollWidth <= window.innerWidth'),true);
    assert.equal(await evalPage('document.body.textContent.includes("Dữ liệu giả lập")'),true);
    await evalPage('document.querySelector(\'a[href*="group=project"]\').click()');
    await until('document.querySelector("nav a[aria-current]")?.textContent === "Dự án"');
    assert.equal(await evalPage('document.body.textContent.includes("demo-ui")'),true);
    await evalPage('document.querySelector("select").value = "2026-12"; document.querySelector("button").click()');
    await until('document.querySelector("header p")?.textContent.includes("2026-12")');
    assert.equal(await evalPage('document.body.textContent.includes("Chưa biết")'),true);
    assert.equal(await evalPage('document.body.scrollWidth <= window.innerWidth'),true);
    if(width===390 && process.env.DASHBOARD_SCREENSHOT) {
      const shot=await cdp("Page.captureScreenshot",{format:"png"},sessionId);
      await writeFile(process.env.DASHBOARD_SCREENSHOT,Buffer.from(shot.data,"base64"));
    }
  }
  console.log("Chromium 390px and 1100px: view, filters, unknowns, synthetic marker and no horizontal overflow.");
} finally {
  chrome.kill();
  server.closeAllConnections();
  await new Promise(resolve=>server.close(resolve));
  await wait(150);
  await rm(profile,{recursive:true,force:true,maxRetries:3});
}
