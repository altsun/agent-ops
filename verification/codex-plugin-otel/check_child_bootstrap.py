"""Offline child bootstrap isolation oracle. Run python -I -B verification/codex-plugin-otel/check_child_bootstrap.py and repeat with -O. Mutant forwards all synthetic parent keys; actual child outcome must remain valid and marker must be detected. This is not executable provenance, OS bootstrap trust, or general security clearance. No real credentials, push, network, or external services. Previous PR HEAD 25c010887b1b9e7db14c284ec55686cf45f6c89b."""
import ast,hashlib,itertools,json,os,pathlib,runpy,subprocess,sys,types
from unittest.mock import patch

ROOT=pathlib.Path(__file__).resolve().parents[2]
PATHS=["verification/codex-plugin-otel/check_native_role_execution.py","tests/test_native_role_execution.py"]
ENTRIES=["main","test_native_role_execution_modes"]
SHA256=["f1d785712aa019d1d22d234b158ae76a729f10ecc3496104bddaa40726658fc0","17e322073c8b831a2985a52f65ac14d33b8cc7fd4407d71f019954c369f5afd8"]
def need(x,m):
 if not x:raise RuntimeError(m)
keys=('SYSTEMROOT','WINDIR','PATH','PYTHONPATH','PYTHONOPTIMIZE','PYTHONUSERBASE','LD_PRELOAD','MANA_SYNTHETIC_SECRET')
def make_helper(file,mutant=False):
 tree=ast.parse(file.read_bytes().replace(b'\r\n',b'\n'))
 func=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='child_bootstrap')
 if mutant:func.body[-1]=ast.parse('return dict(os.environ)').body[0]
 ns={}
 exec(compile(ast.fix_missing_locations(ast.Module(body=[func],type_ignores=[])),str(file),'exec'),ns)
 return ns
for file,expected in zip(PATHS,SHA256):
    actual=hashlib.sha256((ROOT/file).read_bytes().replace(b'\r\n',b'\n')).hexdigest()
    need(actual==expected,'candidate source identity: '+file)
count=0;kills=0
for f in PATHS:
 good=make_helper(ROOT/f);bad=make_helper(ROOT/f,True);bad_count=0
 for platform,bits in itertools.product(('posix','nt'),itertools.product((0,1),repeat=len(keys))):
  parent={k:'fixture-'+k for k,b in zip(keys,bits) if b}
  oracle=dict(filter(lambda kv: platform=='nt' and kv[0] in keys[:2],parent.items()))
  for ns in (good,bad):ns['os']=types.SimpleNamespace(name=platform,environ=parent)
  need(good['child_bootstrap']()==oracle,'oracle '+f)
  if bad['child_bootstrap']()!=oracle:bad_count+=1
  count+=1
 need(bad_count>0,'mutation survived '+f);kills+=1
need(count==1024 and kills==2,'nonvacuity')

root_env={key:os.environ[key] for key in ('SYSTEMROOT','WINDIR') if os.name=='nt' and key in os.environ}
parent={**root_env,'MANA_SYNTHETIC_SECRET':'fixture-only','PYTHONUSERBASE':str(ROOT/'synthetic-userbase')}
records=[]
real=subprocess.run
for mutant in (False, True):
 for f,entry in zip(PATHS,ENTRIES):
  calls=[]
  def capture(*a,**kw):
   actual=kw.get('env')
   effective=dict(os.environ) if actual is None else actual
   calls.append({'marker':'MANA_SYNTHETIC_SECRET' in effective,'keys':sorted(effective),'absolute_python':pathlib.Path(a[0][0]).is_absolute(),'shell':kw.get('shell',False)})
   if f.startswith('verification/'):
    source_root=pathlib.Path(a[0][-1]).resolve(strict=True).parents[2]
    need(pathlib.Path(effective.get('PYTHONPATH',''))==source_root/'src' and pathlib.Path(kw['cwd'])==source_root,'child fixture source binding')
    calls[-1]['fixture_root']=str(source_root)
   return real(*a,**kw)
  with patch.dict(os.environ,parent,clear=True):
   with patch.object(subprocess,'run',capture):
    ns=runpy.run_path(str(ROOT/f),run_name='isolated_fixture')
    fn=ns[entry]
    if mutant:fn.__globals__['child_bootstrap']=lambda:dict(os.environ)
    fn()
  expected_calls=12 if f.startswith('verification/') else 1
  need(len(calls)==expected_calls and all(x['absolute_python'] and not x['shell'] for x in calls),'actual call shape '+f)
  if f.startswith('verification/'):
   roots=[x['fixture_root'] for x in calls]
   need(len(set(roots))==2 and roots.count(str(ROOT))==10,'fixture substitution nonvacuity')
  need(all(x['marker']==mutant for x in calls),'marker outcome '+f)
  if not mutant:
   allowed=set(root_env)|({'PYTHONPATH','PYTHONDONTWRITEBYTECODE','PYTHONOPTIMIZE'} if 'check_native_role_execution' in f else {'PYTHONOPTIMIZE'} if f.endswith('check-runtime.py') else set())
   need(all(set(x['keys'])<=allowed for x in calls),'unexpected env '+f)
  records.append({'path':f,'mutant':mutant,'actual_calls':len(calls),'marker_forwarded':sum(x['marker'] for x in calls)})
print(json.dumps({'worlds':count,'mutants':kills,'runtime':sys.version.split()[0],'platform':os.name,'records':records,'limits':'Scoped synthetic environment admission only'},sort_keys=True))
