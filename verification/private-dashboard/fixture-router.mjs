import {createHandler,monthOptions} from "../../services/dashboard/worker.mjs";
import {context,env,NOW} from "./fixtures.mjs";

// Render the finite fixtures before navigation. Incoming request
// values can only select one document; they never become renderer inputs.
export const FIXTURE_ORIGIN = "http://dashboard-fixture.test";

export async function createFixtureRouter(handler=createHandler({
  clock:()=>NOW,transport(){throw Error("no external requests");},
})) {
  const routes=["/"];
  for(const group of ["model","project","day"]){
    for(const {key} of monthOptions(NOW)) {
      const base=`/?group=${group}&month=${key}`;
      routes.push(base);
      if(group!=="day") routes.push(base+"&usage_page=2",base+"&cost_page=2",base+"&usage_page=2&cost_page=2");
    }
  }
  const pages=new Map();
  for(const path of routes){
    const url=FIXTURE_ORIGIN+path;
    const response=await handler(new Request(url),
      {...env,DASHBOARD_MODE:"synthetic"},context);
    if(response.status!==200) throw Error("Fixture dashboard render failed");
    pages.set(url,{status:response.status,headers:Object.fromEntries(response.headers),body:await response.text()});
  }
  const notFound={status:404,headers:{"Content-Type":"text/plain; charset=utf-8","X-Content-Type-Options":"nosniff"},body:"Not a dashboard fixture."};
  return (method,url)=>method==="GET"?(pages.get(url)??notFound):notFound;
}
