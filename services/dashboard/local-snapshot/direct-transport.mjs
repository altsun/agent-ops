import http from 'node:http';
import https from 'node:https';
import {Readable} from 'node:stream';
// Explicit Node protocol/agent; never redirect, proxy, use cookies or load
// credentials from environment. HTTPS always verifies the configured host.
export function directTransport(url,options) {
  const target=new URL(url);
  if(target.protocol!=='http:'&&target.protocol!=='https:')throw Error('publisher_transport');
  const module=target.protocol==='https:'?https:http;
  return new Promise((fulfill,reject)=>{
    const request=module.request(target,{method:options.method,agent:false,
      rejectUnauthorized:true, signal:options.signal,headers:{...options.headers,
        Connection:'close',...(options.body?{'Content-Length':String(options.body.byteLength)}:{})}},incoming=>{
      const headers=new Headers();
      for(let i=0;i<incoming.rawHeaders.length;i+=2)
        headers.append(incoming.rawHeaders[i],incoming.rawHeaders[i+1]);
      const body=incoming.statusCode===204?null:Readable.toWeb(incoming);
      if(body===null)incoming.resume();
      fulfill({status:incoming.statusCode,url,redirected:false,headers,body});
    });
    request.once('error',()=>reject(Error('publisher_transport')));
    request.end(options.body);
  });
}
