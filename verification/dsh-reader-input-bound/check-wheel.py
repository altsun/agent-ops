import hashlib,json,pathlib,subprocess,sys,tomllib,zipfile
repo=pathlib.Path('/repo');w=pathlib.Path('/build-wheels')
def require(ok,m):
 if not ok:raise SystemExit(m)
def sha(b):return hashlib.sha256(b).hexdigest()
doc=tomllib.loads((repo/'pyproject.toml').read_text())
require(doc['build-system']=={'requires':['hatchling>=1.27,<2'],'build-backend':'hatchling.build'},'base build contract')
pin_doc=pathlib.Path('/pins.toml')
require(sha(pin_doc.read_bytes())=='88a7acad9f8a8fa87dddcb583040d55a0bb2c9b0b287731e356b22e8358b2ed6','integrated pinned builder reference')
pins=tomllib.loads(pin_doc.read_text())['tool']['uv']['build-constraint-dependencies']
require(len(pins)==7,'build pin denominator')
req=[]
for row in pins:
 name,version=row['requirement'].split('==')
 candidates=list(w.glob(name.replace('-','_')+'-'+version+'-*.whl'))
 require(len(candidates)==1,'wheel selection '+name)
 p=candidates[0];expected=row['hashes']
 require(expected==['sha256:'+sha(p.read_bytes())],'wheel digest '+name)
 req.append(str(p)+' --hash='+expected[0])
path=pathlib.Path('/tmp/pinned-build-requirements.txt');path.write_text('\n'.join(req)+'\n')
subprocess.run([sys.executable,'-m','pip','install','--no-index','--no-deps','--require-hashes','--no-compile','--target','/tmp/build-deps','-r',str(path)],check=True,stdout=subprocess.DEVNULL)
env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':'/tmp','PYTHONPATH':'/tmp/build-deps','PYTHONDONTWRITEBYTECODE':'1','PIP_NO_INDEX':'1'}
out=pathlib.Path('/tmp/dist');out.mkdir()
subprocess.run([sys.executable,'-m','hatchling','build','-t','wheel','-d',str(out)],check=True,cwd=repo,env=env)
wheels=list(out.glob('*.whl'));require(len(wheels)==1,'build result')
wheel=wheels[0];project=pathlib.Path('/tmp/reader');project.mkdir()
members=[]
with zipfile.ZipFile(wheel) as z:
 names=z.namelist();require(len(names)==len(set(names)),'duplicate wheel member')
 for name in ('dsh_session_reader.mjs','dsh_reader_input.mjs'):
  b=z.read('agentops/'+name);require(b==(repo/'src/agentops'/name).read_bytes(),'wheel source drift')
  (project/name).write_bytes(b);members.append({'name':name,'sha256':sha(b)})
session=project/'session.jsonl'
session.write_text('{"type":"session","version":4,"id":"synthetic-build","cwd":"synthetic","isSeeded":false}\n')
result=subprocess.run(['/node/bin/node',str(project/'dsh_session_reader.mjs'),str(session)],capture_output=True,check=False,timeout=10,env={'HOME':'/tmp','PATH':'/usr/bin:/bin'})
require((result.returncode,result.stdout,result.stderr)==(0,b'',b''),'wheel reader synthetic empty session result')
print(json.dumps({'wheel_sha256':sha(wheel.read_bytes()),'members':members,'build_pins':len(req),'reader_exit':result.returncode,'empty_output':True,'scope':'Cached builder pinned by integrated reference within baseline hatchling range, not a baseline build lock; exact new files in wheel, synthetic packaged reader only'},sort_keys=True))
