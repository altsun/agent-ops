import json,subprocess,time,socket,uuid,pathlib
from pathlib import Path
image='sha256:41bd62b1c39c6fc5d2d7d29f684f5a0039f7ffecd215e31a92a807494c201b09'
prefix='mana-pgport-'+uuid.uuid4().hex[:10]
names=[];network=None
def d(*args,check=True):
 p=subprocess.run(['wsl','-e','docker',*args],capture_output=True,text=True,timeout=90)
 if check and p.returncode:raise RuntimeError('docker '+args[0]+' failed: '+p.stderr[-450:])
 return p
def need(x,m):
 if not x:raise ValueError(m)
try:
 network=d('network','create',prefix).stdout.strip()
 need(json.loads(d('network','inspect',network).stdout)[0]['Name']==prefix,'dedicated fixture network')
 def create(name,port=None,check=True):
  created=d('create','--pull','never','--name',name,'--network',network,
             '--publish',f'127.0.0.1:{port or ""}:5432','--tmpfs','/var/lib/postgresql/data:rw,nosuid,size=128m',
             '--tmpfs','/var/run/postgresql:rw,nosuid,size=16m','-e','POSTGRES_USER=agentops',
             '-e','POSTGRES_PASSWORD=local-test-only','-e','POSTGRES_DB=agentops_test',image)
  cid=created.stdout.strip();need(len(cid)==64,'created container identity');names.append(cid)
  return d('start',cid,check=check)
 def mapped(name):
  o=json.loads(d('inspect',name).stdout)[0]
  need(o['Image']==image and o['State']['Running'],'exact running image')
  ports=o['NetworkSettings']['Ports']['5432/tcp']
  need(len(ports)==1 and ports[0]['HostIp']=='127.0.0.1','loopback mapping')
  return int(ports[0]['HostPort'])
 a=prefix+'-a';b=prefix+'-b';create(a);create(b)
 pa,pb=mapped(a),mapped(b);need(pa!=pb and 1<=pa<=65535 and 1<=pb<=65535,'dynamic ports not distinct')
 rows=[]
 for n,port in ((a,pa),(b,pb)):
  for _ in range(30):
   if d('exec',n,'pg_isready','-U','agentops','-d','agentops_test',check=False).returncode==0:break
   time.sleep(0.3)
  else:raise ValueError('database readiness')
  version=d('exec',n,'psql','-U','agentops','-d','agentops_test','-Atc',"select current_database()||'|'||current_setting('server_version')").stdout.strip()
  need(version.startswith('agentops_test|17.12'),'actual database identity')
  try:
   with socket.create_connection(('127.0.0.1',port),timeout=3):pass
   host_socket=True
  except OSError:host_socket=False
  need(host_socket,'loopback TCP unreachable')
  rows.append({'host_port':port,'database':version,'windows_loopback_tcp':host_socket})
 result={'image':image,'dedicated_local_bridge':True,'fixed_collision':'HOSTED_RUN_RECEIPT_ONLY','two_distinct_loopback_ports':True,'rows':rows,'scope':'Disposable local Docker test only; dedicated bridge, loopback host bindings, no external calls, production or real data. Not network-none. TCP socket reachability distinct from authenticated SQL via mapped port.'}
finally:
 cleanup=[]
 for name in reversed(names):
  if d('rm','-f','-v',name,check=False).returncode:cleanup.append('container')
 if network and d('network','rm',network,check=False).returncode:cleanup.append('network')
 need(not cleanup,'disposable cleanup failed')
print(json.dumps(result,sort_keys=True))
