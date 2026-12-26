"""Reconstruct exact reviewed baseline/guarded projections and rerun offline models."""
import hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
base=Path(__file__).resolve().parent
root=base.parents[1]
HEAD='db1bcba1cf0794a03d5490b7b473c0b172ee2550'
TARGETS=(
 'verification/reviewer-guard/check.py',
 'verification/reviewer-pilot/check.py',
 'verification/security-review/check.py',
)
DEPS={
 'scripts/guard_deepseek_review_pilot.py',
 'scripts/deepseek_review_pilot.py',
 'scripts/deepseek_security_review.py',
 'tests/fixtures/security-review/pack.json',
 'tests/fixtures/security-review/responses.json',
}
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def scope_rows(rows,expected):
 require(type(rows) is list and len(rows)==len(expected),'scope row count')
 require(all(type(x) is dict and type(x.get('path')) is str for x in rows),'scope row shape')
 out={x['path']:x for x in rows}
 require(len(out)==len(rows) and set(out)==set(expected),'scope row identity')
 return out
def projections(scope,manifest):
 require(scope['head']==manifest['head']==HEAD,'scope HEAD mismatch')
 t=scope_rows(manifest['files'],TARGETS)
 require(scope_rows(scope['targets'],TARGETS)==t,'scope target mismatch')
 dep=scope_rows(scope['unchanged_dependencies'],DEPS)
 old,new={},{}
 for p,r in t.items():
  raw=(root/p).read_bytes();require(sha(raw)==r['candidate_sha256'],'candidate source hash')
  i,j=r['offset'],r['insert_size']
  require(type(i) is int and type(j) is int and 0<i<len(raw) and 0<j<=len(raw)-i,'bad byte range')
  prior=raw[:i]+raw[i+j:]
  require(sha(prior)==r['baseline_sha256'],'baseline inverse hash')
  old[p],new[p]=prior,raw
 for p,r in dep.items():
  raw=(root/p).read_bytes();require(sha(raw)==r['sha256'],'dependency source hash')
  if p.endswith('.json'):
   require(json.loads(raw)['synthetic'] is True,'non-synthetic fixture')
  old[p]=new[p]=raw
 return old,new
def write_projection(root,items):
 for p,b in items.items():
  f=root/p;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
def invoke(root,p,home):
 env={'HOME':str(home),'TMPDIR':str(home),'PATH':os.defpath,'PYTHONDONTWRITEBYTECODE':'1'}
 return subprocess.run([sys.executable,'-B',str(root/p)],cwd=root,env=env,
                       capture_output=True,timeout=45)
scope=json.loads((base/'scope.json').read_text())
manifest=json.loads((base/'manifest.json').read_text())
old,new=projections(scope,manifest)
rows=[]
with tempfile.TemporaryDirectory(prefix='reviewer-guard-regression-') as d:
 tmp=Path(d);paths=[tmp/'before',tmp/'after'];home=tmp/'home';home.mkdir()
 for path,items in zip(paths,(old,new),strict=True):write_projection(path,items)
 for p in TARGETS:
  a,b=(invoke(path,p,home) for path in paths)
  require(a.returncode==b.returncode==0 and a.stdout==b.stdout and a.stderr==b.stderr,
          'regression mismatch '+p)
  rows.append({'path':p,'baseline_exit':a.returncode,'candidate_exit':b.returncode,
               'exact_output_parity':True,'stdout':a.stdout.decode(),
               'stdout_sha256':sha(a.stdout),'stderr_sha256':sha(a.stderr)})
print(json.dumps({'head':HEAD,'python':sys.version.split()[0],
                  'scope':'local synthetic verifiers; no live provider/native calls',
                  'rows':rows,'result':'PASS_SCOPED'},sort_keys=True))
