import pathlib,json,hashlib,tarfile,tomllib,io,subprocess,os,zipfile,re
from packaging.requirements import Requirement
from packaging.version import Version
from packaging.markers import default_environment
p=pathlib.Path('/input');tmp=pathlib.Path('/tmp/toolchain')
def req(v,m):
 if not v:raise ValueError(m)
def H(b):return hashlib.sha256(b).hexdigest()
def load(n,h):
 b=(p/n).read_bytes();req(H(b)==h,'input digest '+n);return b
src=load('agentops-build-src.tar','ac4fe73fc13824fc6a62e93c0ea77a28e7816add65db6c70f9dae0a4c4fbe2c7')
candidate=load('candidate-build-pyproject-v2.toml','2f6aa586a0d7db44dcc99b00acaaa13b8dcf409bb1e7dec6695cf077e5db341b').decode()
toolrows=json.loads(load('build-tool-wheels/receipt-v2.json','6b62bc5aa357a60bbbe469b67c88d1175220099988435385333a6aba862fd75d'))
cfg=tomllib.loads(candidate);uv=cfg['tool']['uv'];req(cfg['build-system']['requires']==['hatchling==1.33.0'] and uv['required-version']=='==0.14.0' and uv['require-build-hashes'] is True,'build config')
pins={r['name']:r for r in toolrows};req(len(pins)==7,'pin count')
req({x['requirement']:x['hashes'] for x in uv['build-constraint-dependencies']}=={r['name']+'=='+r['version']:['sha256:'+r['sha256']] for r in toolrows},'constraint closure')
import email.parser,email.policy
meta={}
for r in toolrows:
 b=(p/'build-tool-wheels'/r['filename']).read_bytes();req(H(b)==r['sha256'],'tool wheel digest')
 with zipfile.ZipFile(io.BytesIO(b)) as z:
  files=[n for n in z.namelist() if n.endswith('.dist-info/METADATA')];req(len(files)==1,'metadata')
  m=email.parser.BytesParser(policy=email.policy.default).parsebytes(z.read(files[0]));req(m['Name'].lower().replace('_','-')==r['name'] and m['Version']==r['version'],'wheel metadata')
  meta[r['name']]=m.get_all('Requires-Dist',[])
env=default_environment();seen=set();todo=['hatchling'];edges=[]
while todo:
 name=todo.pop()
 if name in seen:continue
 seen.add(name)
 for s in meta[name]:
  q=Requirement(s)
  if q.marker and not q.marker.evaluate(environment=env):continue
  n=q.name.lower().replace('_','-');req(n in pins and Version(pins[n]['version']) in q.specifier,'closure mismatch')
  edges.append([name,n]);todo.append(n)
req(seen==set(pins)-{'editables'} and meta['editables']==[],'wheel closure plus separate editable pin')
files={}
with tarfile.open(fileobj=io.BytesIO(src),mode='r:') as t:
 for i,m in enumerate(t):
  req(i<10000 and m.size<=8*1024*1024,'source bound')
  if m.isdir():continue
  q=pathlib.PurePosixPath(m.name);req(m.isfile() and not q.is_absolute() and '..' not in q.parts and m.name not in files,'source member')
  files[m.name]=t.extractfile(m).read()
req(H(files['uv.lock'])=='8e2ca37ab75d745cd7e1c9a774844dd54eaafa992095fe4aaae2f2084fcc7043','baseline uv lock')
tmp.mkdir()
def run_case(label,config):
 base=tmp/label;base.mkdir()
 for n,b in files.items():
  dest=base/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(config.encode() if n=='pyproject.toml' else b)
 env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(base/'home'),'UV_CACHE_DIR':str(base/'cache'),'UV_PYTHON_DOWNLOADS':'never','UV_NO_PROGRESS':'1','TZ':'UTC','SOURCE_DATE_EPOCH':'315532800'}
 command=['/uv','build','--wheel','--offline','--no-index','--find-links','/input/build-tool-wheels','--no-cache','--python','/usr/local/bin/python','--require-build-hashes']
 q=subprocess.run(command,cwd=base,env=env,capture_output=True,text=True,timeout=120)
 print(label,'exit',q.returncode,'stderr',q.stderr[-1800:],flush=True)
 return base,q
positive,q=run_case('positive',candidate)
req(q.returncode==0,'positive did not build')
wheels=list((positive/'dist').glob('*.whl'));req(len(wheels)==1,'wheel count')
b=wheels[0].read_bytes()
with zipfile.ZipFile(io.BytesIO(b)) as z:
 expected={}
 for n,v in files.items():
  if n.startswith('src/agentops/'):expected[n[4:]]=v
  elif n.startswith('schemas/'):expected['agentops/'+n]=v
 actual={x.filename:z.read(x) for x in z.infolist() if not x.is_dir() and x.filename.startswith('agentops/')}
 req(set(actual)==set(expected),'package source inventory mismatch')
 req(all(actual[k]==v for k,v in expected.items()),'package source member mismatch')
 meta_names=[n for n in z.namelist() if n.endswith('.dist-info/METADATA')];req(len(meta_names)==1,'wheel metadata')
 m=email.parser.BytesParser(policy=email.policy.default).parsebytes(z.read(meta_names[0]))
 expected_deps={str(Requirement(x)) for x in cfg['project']['dependencies']};actual_deps={str(Requirement(x)) for x in m.get_all('Requires-Dist',[])}
 req(expected_deps==actual_deps and m['Name']=='agentops' and m['Version']=='0.1.0','project metadata')
wrong_hash=candidate.replace(pins['hatchling']['sha256'],'0'*64)
_,bad=run_case('wrong-hash',wrong_hash)
req(bad.returncode!=0 and ('hash' in bad.stderr.lower()),'wrong hash not refused for intended reason')
removed=''.join(l+'\n' for l in candidate.splitlines() if 'trove-classifiers==' not in l)
_,missing=run_case('missing-pin',removed)
req(missing.returncode!=0 and ('hash' in missing.stderr.lower() or 'pinned' in missing.stderr.lower()),'missing transitive pin not refused for intended reason')
# Repeat actual build in separate clean cache and compare bytes.
repeat,again=run_case('repeat',candidate);req(again.returncode==0,'repeat build')
r=list((repeat/'dist').glob('*.whl'));req(len(r)==1 and r[0].read_bytes()==b,'repeat artifact mismatch')
receipt=dict(head='db1bcba1cf0794a03d5490b7b473c0b172ee2550',source_archive_sha256=H(src),candidate_sha256=H(candidate.encode()),toolchain='uv 0.14.0; Hatchling 1.33.0',build_requirements=edges,pin_count=len(pins),wheel=wheels[0].name,wheel_sha256=H(b),source_member_matches=len(actual),controls={'actual_positive':True,'wrong_hatchling_hash_refused':True,'missing_transitive_build_pin_refused':True,'fresh_cache_repeat_byte_identical':True},limits='Candidate manifest local only; no hosted CI, Windows build, editable install, original historical backend identity or release authorization inferred.')
print('RECEIPT_JSON '+json.dumps(receipt,sort_keys=True))

