import {execFile} from 'node:child_process';
import {userInfo} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {publishOnce,publisherArgs} from '../services/dashboard/local-snapshot/publish.mjs';
import {directTransport} from '../services/dashboard/local-snapshot/direct-transport.mjs';
import {acquireFileGate} from '../services/dashboard/local-snapshot/file-gate.mjs';
const root=fileURLToPath(new URL('../',import.meta.url));
const python=join(root,'.venv','Scripts','python.exe');
const pyCode=[
  'import sys',
  'from keyring.backends.Windows import WinVaultKeyring',
  "if sys.platform != 'win32' or len(sys.argv)!=2 or sys.argv[1] not in ('dashboard:snapshot-publisher','snapshot-store:writer'): sys.exit(1)",
  "record=WinVaultKeyring().get_credential('agentops',sys.argv[1])",
  'if record is None or record.username!=sys.argv[1] or not record.password: sys.exit(1)',
  'sys.stdout.write(record.password)',
].join('\n');
// Secrets travel over a single private child pipe to memory, never argv,
// environment, shell, stdout of this CLI or another backend.
const vault=entry=>new Promise((resolve,reject)=>{
  execFile(python,['-I','-c',pyCode,entry],{cwd:root,windowsHide:true,timeout:3000,maxBuffer:512},
    (error,stdout)=>error?reject(Error('publisher_vault')):resolve(stdout));
});
const acquire=()=>acquireFileGate(join(userInfo().homedir,'.agentops-dashboard-snapshot-publisher.lock'));
const args=publisherArgs(process.argv.slice(2));
const result=!args||process.platform!=='win32'?{status:'configuration_unavailable'}:
  await publishOnce({...args,acquire,vault,transport:directTransport});
console.log(result.status);
if(!['published','source_validated_no_write'].includes(result.status))process.exitCode=1;
