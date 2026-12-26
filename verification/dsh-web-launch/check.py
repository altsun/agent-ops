import ast, collections, hashlib, itertools, json, os, pathlib, subprocess, tempfile, types
HERE=pathlib.Path(__file__).resolve().parent
HEAD='db1bcba1cf0794a03d5490b7b473c0b172ee2550'
BASE='e409170b71debe62b2316a8a1e0410c37a27c1084a3041c3918791beb8e544e8'
CAND='b260f1653d77d89f0428192ea6f03af257d5ba7d0c6a560dcb0914637b189d89'
def need(ok,r):
 if not ok:raise ValueError(r)
def sha(b):return hashlib.sha256(b).hexdigest()
class Error(ValueError):pass
class Launch(tuple):
 def __new__(cls,argv,env_overrides=(),tree_kill=False):return tuple.__new__(cls,(tuple(argv),tuple(env_overrides),tree_kill))
def launch(argv,env_overrides=(),tree_kill=False):return Launch(argv,env_overrides,tree_kill)
def funcs(raw,platform,mutation=None):
 t=ast.parse(raw);nodes=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name in ('_desktop_launch','build_launch')]
 need(len(nodes)==2,'function_scope')
 if mutation=='reject_desktop_first':
  n=next(x for x in nodes if x.name=='build_launch')
  n.body.insert(1,ast.parse("if os.name == 'nt' and dsh_command.suffix.lower() in ('.cmd','.bat'): raise DshConnectError('Unsupported DSH shell wrapper.')").body[0])
 if mutation=='drop_no_open':
  for n in ast.walk(nodes[1]):
   if isinstance(n,ast.List) and any(isinstance(x,ast.Constant) and x.value=='--no-open' for x in n.elts):n.elts=[x for x in n.elts if not isinstance(x,ast.Constant) or x.value!='--no-open']
 ns={'Path':pathlib.Path,'LaunchCommand':Launch,'DshConnectError':Error,'os':types.SimpleNamespace(name=platform,environ={'COMSPEC':'synthetic-cmd.exe'}),'subprocess':types.SimpleNamespace(list2cmdline=subprocess.list2cmdline)}
 exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),'<exact-function>','exec'),ns)
 return ns['build_launch']
def run(f,dsh,host,port,patch):
 try:return f(dsh,host,port,patch=patch)
 except Error as e:need(str(e).startswith('Unsupported DSH shell wrapper.'),'unexpected_error');return None
def expected(platform,suffix,layout,dsh,app,host,port,patch):
 web=['--profile','web']+(['--patch',str(patch.resolve())] if patch else [])+['--host',host,'--port',str(port),'--no-open']
 if platform=='nt':
  if suffix.lower()=='.cmd' and layout=='desktop-complete':
   js=app/'resources'/'app.asar'/'dsh'/'node_modules'/'@deepseek-ai'/'dsh-desktop-host'/'lib'/'cli.js'
   return launch((str(app/'DeepSeek Harness.exe'),'--expose-internals',str(js),*web),(('ELECTRON_RUN_AS_NODE','1'),))
  if suffix.lower() in ('.cmd','.bat'):return None
 return launch((str(dsh),*web))
def main():
 cand=(HERE/'dsh_connect.py').read_bytes();base=(HERE/'baseline.py').read_bytes()
 need(sha(cand)==CAND and sha(base)==BASE,'source_identity')
 results=collections.Counter();mutants=collections.Counter()
 with tempfile.TemporaryDirectory(prefix='dsh-wrapper-fixture-') as temp:
  root=pathlib.Path(temp);patch=root/'synthetic phone patch.json';patch.touch()
  for platform,suffix,layout,host,port,use_patch in itertools.product(('posix','nt'),('.exe','.cmd','.bat','.CMD',''),('generic','desktop-complete','desktop-missing-exe','desktop-missing-archive'),('192.0.2.1','2001:db8::1'),(0,65535),(False,True)):
   # Each layout distinct; never invoke dummy files or actual app.
   app=root/layout;binpath=app/'resources'/'runtime'/'cli'/'bin';binpath.mkdir(parents=True,exist_ok=True)
   dsh=binpath/('dsh'+suffix)
   dsh.touch()
   if layout in ('desktop-complete','desktop-missing-archive'):(app/'DeepSeek Harness.exe').touch()
   if layout in ('desktop-complete','desktop-missing-exe'):(app/'resources'/'app.asar').touch()
   x=patch if use_patch else None
   exp=expected(platform,suffix,layout,dsh,app,host,port,x)
   for variant,raw in [('candidate',cand),('baseline',base)]:
    got=run(funcs(raw,platform),dsh,host,port,x)
    if variant=='candidate':need(got==exp,'candidate_oracle');results['refused' if got is None else 'accepted']+=1
    elif exp is None:
     need(got and got[0][:4]==('synthetic-cmd.exe','/d','/s','/c'),'baseline_shell_witness');results['baseline_generic_shell']+=1
    else:need(got==exp,'unrelated_behavior_change')
   for mutation in ('reject_desktop_first','drop_no_open'):
    got=run(funcs(cand,platform,mutation),dsh,host,port,x)
    if got!=exp:mutants[mutation]+=1
 need(results['accepted']>0 and results['refused']>0 and results['baseline_generic_shell']==results['refused'],'nonvacuity')
 need(set(mutants)=={'reject_desktop_first','drop_no_open'} and all(v>0 for v in mutants.values()),'mutation_survived')
 print(json.dumps({'head':HEAD,'candidate_sha256':CAND,'scope':'Exact launch-construction behavior only; fake benign executable and patch files, no DSH child or network; rejects unfamiliar Windows cmd/bat wrappers and preserves supported Desktop direct route. Authenticity/trust of actual DSH executable, env and app.asar remains unverified.','counts':dict(results),'mutations':dict(mutants),'positive_and_negative_controls':'Two targeted mutants plus baseline generic-shell behavior witness'},sort_keys=True))
if __name__=='__main__':main()

