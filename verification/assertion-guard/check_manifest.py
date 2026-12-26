"""Actual CLI known-answer controls for the manifest evidence admission."""
import copy,json,os,subprocess,sys,tempfile
from pathlib import Path
base=Path(__file__).resolve().parent
candidate=base.parents[1]
checker=(base/'check.py').read_bytes()
known=json.loads((base/'manifest.json').read_text())
# Independently enumerated required scope from the four reviewed guard patches.
expected_paths={
 'verification/osv-report/check.py',
 'verification/windows-private-exports/model.py',
 'verification/lifecycle-guard/verify.py',
 'verification/lifecycle-guard/v2/verify_model_dossier.py',
}
expected_head='db1bcba1cf0794a03d5490b7b473c0b172ee2550'
def require(ok,msg):
 if not ok:raise RuntimeError(msg)
def pair(change):
 v=copy.deepcopy(known)
 change(v)
 return v
cases=[
 ('empty',pair(lambda x:x.update(files=[])),'manifest file count mismatch'),
 ('omitted',pair(lambda x:x['files'].pop()),'manifest file count mismatch'),
 ('duplicate',pair(lambda x:x['files'].__setitem__(3,x['files'][0])),'manifest duplicate target'),
 ('wrong_head',pair(lambda x:x.update(head='0'*40)),'manifest head mismatch'),
 ('substituted',pair(lambda x:x['files'][0].update(path='verification/fixture.py')),'manifest target set mismatch'),
]
def invoke(tmp,src,document,mode):
 p=tmp/'check.py';p.write_bytes(src)
 (tmp/'manifest.json').write_text(json.dumps(document))
 env={'HOME':str(tmp),'TMPDIR':str(tmp),'PATH':os.defpath,'PYTHONDONTWRITEBYTECODE':'1'}
 return subprocess.run([sys.executable,*mode,'-B',str(p),str(candidate)],cwd=tmp,env=env,capture_output=True,text=True,timeout=45)
rows=[]
for mode_name,mode in [('normal',[]),('optimized',['-O'])]:
 with tempfile.TemporaryDirectory(prefix='manifest-control-') as d:
  tmp=Path(d)
  valid=invoke(tmp,checker,known,mode)
  require(valid.returncode==0 and not valid.stderr,'known exact manifest rejected')
  receipt=json.loads(valid.stdout)
  require(receipt['result']=='PASS_SCOPED' and receipt['manifest_head']==expected_head and receipt['manifest_target_count']==4 and
          len(receipt['files'])==4 and {r['path'] for r in receipt['files']}==expected_paths and
          receipt['actual_optimized_refusals']==20,'known exact manifest was vacuous')
  for name,document,reason in cases:
   p=invoke(tmp,checker,document,mode)
   require(p.returncode==1 and not p.stdout and p.stderr.rstrip().endswith('RuntimeError: '+reason),
           name+' not rejected for intended reason')
  # Intentionally weaken only the admission callsite. With an empty manifest the
  # mutant produces apparent PASS_SCOPED, but its count/files are empty; the
  # independent expected refusal/4-target positive oracle detects this fault.
  anchor=b'records=manifest_files(manifest)'
  require(checker.count(anchor)==1,'mutation anchor mismatch')
  mutant=checker.replace(anchor,b"records=manifest['files']",1)
  bad=invoke(tmp,mutant,cases[0][1],mode)
  require(bad.returncode==0 and not bad.stderr,'guard-bypass mutant not executable')
  witness=json.loads(bad.stdout)
  require(witness['result']=='PASS_SCOPED' and witness['manifest_target_count']==0 and witness['files']==[],
          'expected vacuous false-pass witness absent')
  rows.append({'mode':mode_name,'exact_manifest_positive':True,
               'negative_controls':[n for n,_,_ in cases],
               'mutant':'admission call bypass','mutant_false_pass_target_count':0,
               'mutant_killed':True})
print(json.dumps({'mode_rows':rows,'positive_controls':len(rows),
                  'negative_controls':len(cases)*len(rows),'mutant_rejections':len(rows),
                  'result':'PASS_SCOPED'},sort_keys=True))
