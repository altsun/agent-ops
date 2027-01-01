// Actual base and integrated page handlers, all HTTP requests inert.
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import { ROOT,env,clock,pageFixture,valid,empty,invalid } from "./fixtures.mjs";
const base=process.argv[2];if(!base)throw Error("exact reviewed base checkout required");
const {createWebHandler}=await import(pathToFileURL(resolve(base,"services/dashboard/snapshot-site/vercel.mjs")));
globalThis.fetch=()=>{throw Error("ambient network forbidden");};
const scenarios={before:createWebHandler({env,clock,transport:pageFixture({history:false}).transport}),afterDisabled:pageFixture({history:false}).handle,afterFull:pageFixture({prior:valid}).handle,afterZero:pageFixture({prior:empty}).handle,afterCorrupt:pageFixture({prior:invalid}).handle};
const routes=["/","/?month=2027-01","/?month=2026-12","/?month=2026-11","/api/dashboard?month=2026-12"];
const result={};for(const [name,handler] of Object.entries(scenarios)){result[name]={};for(const route of routes){const r=await handler(new Request(ROOT+route));result[name][route]={status:r.status,headers:Object.fromEntries(r.headers),body:await r.text()};}}
if(JSON.stringify(result.before)!==JSON.stringify(result.afterDisabled))throw Error("legacy base render/status/header byte parity drift");
console.log(JSON.stringify(result));
