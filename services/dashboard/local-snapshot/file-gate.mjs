import {open,unlink} from 'node:fs/promises';
// Same-user cross-process lease. A crash leaves the empty lock; never steal
// or auto-expire it. An operator must establish the original runner is down.
export async function acquireFileGate(path) {
  let file;
  try {file=await open(path,'wx',0o600);}
  catch(error){if(error?.code==='EEXIST')return null;throw error;}
  return async()=>{await file.close();await unlink(path);};
}
