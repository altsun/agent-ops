"""Isolated refinement check for assertion-bearing offline entrypoints."""
import ast,difflib,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
base=Path(__file__).resolve().parent
manifest=json.loads((base/'manifest.json').read_text())
candidate=Path(sys.argv[1]) if len(sys.argv)==2 else base.parents[1]
def require(p,m):
 if not p: raise RuntimeError(m)
EXPECTED_HEAD='db1bcba1cf0794a03d5490b7b473c0b172ee2550'
EXPECTED_TARGETS=frozenset({
 'verification/lifecycle-guard/verify.py',
 'verification/lifecycle-guard/v2/verify_model_dossier.py',
 'verification/windows-private-exports/model.py',
 'verification/osv-report/check.py',
})
def manifest_files(document):
 require(type(document) is dict and document.get('head')==EXPECTED_HEAD,'manifest head mismatch')
 files=document.get('files')
 require(type(files) is list and len(files)==len(EXPECTED_TARGETS),'manifest file count mismatch')
 require(all(type(row) is dict and type(row.get('path')) is str for row in files),'manifest record shape mismatch')
 paths=[row['path'] for row in files]
 require(len(set(paths))==len(paths),'manifest duplicate target')
 require(set(paths)==EXPECTED_TARGETS,'manifest target set mismatch')
 return files
records=manifest_files(manifest)
def sha(b):return hashlib.sha256(b).hexdigest()
def prefix_count(t):
 n=1 if ast.get_docstring(t) is not None else 0
 while n<len(t.body) and isinstance(t.body[n],ast.ImportFrom) and t.body[n].module=='__future__':n+=1
 return n
def structure(raw,record):
 require(sha(raw)==record['candidate_sha256'],'candidate digest')
 i,j=record['offset'],record['insert_size']
 old=raw[:i]+raw[i+j:]
 require(sha(old)==record['baseline_sha256'],'baseline digest')
 t=ast.parse(raw);b=ast.parse(old);n=prefix_count(t)
 require(n==prefix_count(b),'preamble changed')
 require(len(t.body)==len(b.body)+1,'AST extra nodes')
 guard=t.body[n]
 require(isinstance(guard,ast.If),'no first executable guard')
 require(not any(isinstance(z,(ast.Import,ast.ImportFrom)) for z in ast.walk(guard)),'guard imports')
 del t.body[n]
 require(ast.dump(t,include_attributes=False)==ast.dump(b,include_attributes=False),'non-guard AST changed')
 require(sum(isinstance(z,ast.Assert) for z in ast.walk(b))>0,'vacuous assertion scope')
 return raw[:i+j],raw[:i],old
# Independent expectation table: Python CLI -O/-OO strips assertions; an isolated
# interpreter ignores PYTHONOPTIMIZE. Known-answer rows set flags explicitly.
modes=[
 ('normal',['-B'],None,False),('isolated-env',['-I','-B'],'1',False),
 ('flag-O',['-O','-B'],None,True),('flag-OO',['-OO','-B'],None,True),
 ('env-1',['-B'],'1',True),('env-2',['-B'],'2',True),
 ('isolated-flag',['-I','-O','-B'],'2',True)]
expected_msg='Verification requires assertions; rerun without Python optimization.'
def invoke(path,flags,opt,cwd):
 env={'PATH':os.defpath,'PYTHONDONTWRITEBYTECODE':'1','HOME':str(cwd),'TMPDIR':str(cwd)}
 if opt is not None:env['PYTHONOPTIMIZE']=opt
 p=subprocess.run([sys.executable,*flags,str(path)],cwd=cwd,env=env,capture_output=True,text=True,timeout=20)
 return (p.returncode,p.stdout,p.stderr)
def is_refusal(r):return r[0]==1 and r[1]=='' and r[2].strip()==expected_msg
def script(tmp,name,data):
 p=tmp/name;p.write_bytes(data);return p
result=[]
for record in records:
 raw=(candidate/record['path']).read_bytes()
 guarded,plain,baseline=structure(raw,record)
 # Execute exact preamble plus independent failing-or-successful synthetic tail,
 # never the unguarded original body under optimization.
 with tempfile.TemporaryDirectory(prefix='guard-check-') as d:
  tmp=Path(d)
  good=script(tmp,'good.py',guarded+b'\nassert True\nprint("VALID_CONTROL")\n')
  bad=script(tmp,'bad.py',guarded+b'\nassert False, "INVALID_CONTROL"\nprint("FALSE_PASS_CONTROL")\n')
  mutant=script(tmp,'mutant.py',plain+b'\nassert False, "INVALID_CONTROL"\nprint("FALSE_PASS_CONTROL")\n')
  late=script(tmp,'late.py',plain+b'\nprint("EARLY_EFFECT_CONTROL")\n'+guarded[len(plain):]+b'\nassert False\n')
  mode_rows=[]
  for name,flags,opt,optimized in modes:
   g=invoke(good,flags,opt,tmp);f=invoke(bad,flags,opt,tmp)
   if optimized:
    require(is_refusal(g) and is_refusal(f),record['path']+': optimized projection accepted')
    require(is_refusal(invoke((candidate/record['path']).resolve(),flags,opt,tmp)),record['path']+': actual optimized entrypoint not refused')
   else:
    require(g==(0,'VALID_CONTROL\n',''),'valid control rejected')
    require(f[0]!=0 and f[1]=='' and 'AssertionError: INVALID_CONTROL' in f[2],'invalid control accepted')
   mode_rows.append({'mode':name,'optimized':optimized})
  m=invoke(mutant,['-O','-B'],None,tmp)
  require(m==(0,'FALSE_PASS_CONTROL\n',''),'removed guard mutant not detected')
  l=invoke(late,['-O','-B'],None,tmp)
  require(l[0]==1 and l[1]=='EARLY_EFFECT_CONTROL\n','late guard mutant not detected')
  # Source tampering / non-guard changes must be rejected as identity mismatch.
  try:structure(raw+b'\n',record)
  except RuntimeError:pass
  else:raise RuntimeError('changed bytes accepted')
 result.append({'path':record['path'],'projection_modes':mode_rows,'actual_optimized_modes':5,'mutants_killed':['removed guard','late guard'],'changed_bytes_refused':True})
print(json.dumps({'manifest_head':EXPECTED_HEAD,'manifest_target_count':len(records),'files':result,'mode_evaluations':len(result)*len(modes),'synthetic_executions':len(result)*len(modes)*2,'actual_optimized_refusals':len(result)*5,'mutants_killed':len(result)*2,'identity_negative_controls':len(result),'result':'PASS_SCOPED'},sort_keys=True))
