import argparse, ast, collections, hashlib, itertools, json, os, pathlib, re, shutil, subprocess, tempfile, types
from collections.abc import Mapping
from typing import Any
BASELINE='81cf6ed798d221b5b65da8874e867df603e8f5c907a2a5789664a060ecb62122'
CANDIDATE='73aedbef179a5bea433c3eb22a442b5df80c4f4bf5ac7119bc8d39655e918724'
READER='c89efb6aea628da77ffd108b75540764f34639cb1295b2e68e1b739fc1327550'
SECRETS=('OPENAI_API_KEY','DEEPSEEK_API_KEY','AGENTOPS_TOKEN','NODE_OPTIONS','NODE_PATH','LD_PRELOAD','PYTHONPATH','PATH')
def need(ok,r):
 if not ok:raise ValueError(r)
def h(b):return hashlib.sha256(b).hexdigest()
def load_defs(raw,names,ns,mutate=None):
 t=ast.parse(raw)
 ff=[n for n in t.body if isinstance(n,ast.FunctionDef) and n.name in names]
 need({n.name for n in ff}==set(names) and len(ff)==len(names),'function_scope')
 if mutate:mutate(ff)
 m=ast.fix_missing_locations(ast.Module(body=ff,type_ignores=[]))
 exec(compile(m,'<exact-functions>','exec'),ns)
 return ns
def get_env(src,platform,data,mutation=None):
 p=pathlib.PureWindowsPath if platform=='nt' else pathlib.PurePosixPath
 def mod(ff):
  f=ff[0]
  if mutation=='forward-all':f.body=[ast.parse('return dict(source)').body[0]]
  if mutation=='bad-path':f.body.insert(0,ast.parse("return {'PATH': source['PATH']}").body[0])
  if mutation=='accept-relative': 
   for n in ast.walk(f):
    if isinstance(n,ast.If) and 'is_absolute' in ast.unparse(n.test):n.test=ast.Constant(False)
 ns={'Mapping':Mapping,'os':types.SimpleNamespace(name=platform,defpath='/bin:/usr/bin'),'Path':p}
 f=load_defs(src,{'_reader_environment'},ns,mod if mutation else None)['_reader_environment']
 return f(data)
def expected_env(platform,root):
 if platform=='posix':return {'PATH':'/bin:/usr/bin'}
 if root!='C:/Windows':return None
 return {'SYSTEMROOT':'C:/Windows','WINDIR':'C:/Windows','PATH':'C:\\Windows\\System32'}
def test_env(src):
 counts=collections.Counter()
 for platform,root,include in itertools.product(('posix','nt'),(None,'relative','C:/Windows'),itertools.product((False,True),repeat=len(SECRETS))):
  data={k:'synthetic_'+k for k,v in zip(SECRETS,include) if v}
  if root is not None:data['SYSTEMROOT']=root
  data['WINDIR']='synthetic_wrong_windir'
  exp=expected_env(platform,root)
  try:out=get_env(src,platform,data)
  except ValueError as e:need(exp is None and str(e)=='node_reader_system_root_required','unexpected_env_refusal');counts['refused']+=1
  else:need(exp is not None and out==exp,'environment_contract');counts['accepted']+=1
 need(counts=={'accepted':1024,'refused':512},'nonvacuity')
 for name,platform,root in [('forward-all','posix',None),('bad-path','posix',None),('accept-relative','nt','relative')]:
  data={'PATH':'synthetic_untrusted','OPENAI_API_KEY':'synthetic_secret'}
  if root is not None:data['SYSTEMROOT']=root
  try:out=get_env(src,platform,data,name)
  except ValueError as e:raise ValueError('unexpected_mutant_error') from e
  need(out!=expected_env(platform,root),'surviving_env_mutant')
 return dict(counts),3
def resolver(src,platform,override,envnode,found,regular,resolves,suffix,mutation=False):
 seen=[]
 class MockPath:
  def __init__(self,s):self.s=s;self.suffix=suffix
  def resolve(self,strict=False):
   need(strict is True,'resolve_not_strict')
   if not resolves:raise OSError('synthetic_missing')
   return self
  def is_file(self):return regular
  def __str__(self):return 'resolved:'+self.s
 def which(candidate):
  seen.append(candidate)
  return 'synthetic_candidate'+suffix if found else None
 def mutate(ff):
  for n in ast.walk(ff[0]):
   if isinstance(n,ast.If) and '.suffix' in ast.unparse(n.test):n.test=ast.UnaryOp(op=ast.Not(),operand=ast.Call(func=ast.Attribute(value=ast.Name(id='executable',ctx=ast.Load()),attr='is_file',ctx=ast.Load()),args=[],keywords=[]))
 f=load_defs(src,{'_node_executable'},{'os':types.SimpleNamespace(name=platform,environ={'AGENTOPS_NODE':envnode} if envnode else {}),'shutil':types.SimpleNamespace(which=which),'Path':MockPath},mutate if mutation else None)['_node_executable']
 try:out=f(override)
 except ValueError as e:need(str(e)=='node_unavailable','unexpected_resolver_error');out=None
 need(seen==[override or envnode or 'node'],'selection_precedence')
 return out
def test_resolver(src):
 counts=collections.Counter()
 for platform,override,envnode,found,regular,resolves,suffix in itertools.product(('posix','nt'),(None,'explicit'),(None,'configured'),(False,True),(False,True),(False,True),('.exe','.cmd','')):
  out=resolver(src,platform,override,envnode,found,regular,resolves,suffix)
  exp='resolved:synthetic_candidate'+suffix if found and regular and resolves and (platform=='posix' or suffix=='.exe') else None
  need(out==exp,'resolver_contract');counts['accepted' if out else 'refused']+=1
 need(counts['accepted']>0 and counts['refused']>0,'resolver_nonvacuity')
 need(resolver(src,'nt','explicit',None,True,True,True,'.cmd',True) is not None,'extension_mutation_not_reached')
 return dict(counts),1
def wrapper_capture(src,nodepath,actual,source,reader_path):
 names={'_node_executable','_reader_environment','_reader_script','_reader_error_code','read_session_metadata'}
 captured=[]
 class FakeProcess:
  DEVNULL=subprocess.DEVNULL;TimeoutExpired=subprocess.TimeoutExpired
  @staticmethod
  def run(argv,**kw):
   captured.append((list(argv),kw))
   if actual:return subprocess.run(argv,**kw)
   return subprocess.CompletedProcess(argv,0,stdout=b'',stderr=b'')
 faux=types.SimpleNamespace(name=os.name,defpath=os.defpath,environ=source)
 ns={'os':faux,'Path':pathlib.Path,'Mapping':Mapping,'Any':Any,'shutil':shutil,'subprocess':FakeProcess,'json':json,'re':re,'__file__':str(reader_path.with_name('dsh_import.py')),'READER_TIMEOUT_SECONDS':120}
 load_defs(src,names,ns)
 return ns['read_session_metadata'],captured
def test_actual(src,baseline,node,reader):
 data={'OPENAI_API_KEY':'synthetic_secret','DEEPSEEK_API_KEY':'synthetic_secret','NODE_OPTIONS':'synthetic_ignored','NODE_PATH':'synthetic_ignored','PATH':'synthetic_parent_path','LD_PRELOAD':'synthetic_ignored','PYTHONPATH':'synthetic_ignored'}
 if os.name=='nt':data['SYSTEMROOT']=os.environ['SYSTEMROOT']
 # Only the candidate is executed. Baseline behavior captured without native launch.
 base_defs={'_node_executable','_reader_script','_reader_error_code','read_session_metadata'};capt=[]
 class Fake:
  TimeoutExpired=subprocess.TimeoutExpired
  @staticmethod
  def run(argv,**kw):capt.append(kw['env']);return subprocess.CompletedProcess(argv,0,stdout=b'',stderr=b'')
 n={'os':types.SimpleNamespace(name=os.name,environ=data),'Path':pathlib.Path,'Any':Any,'shutil':shutil,'subprocess':Fake,'json':json,'re':re,'__file__':str(reader.with_name('dsh_import.py')),'READER_TIMEOUT_SECONDS':120}
 load_defs(baseline,base_defs,n)
 with tempfile.TemporaryDirectory(prefix='dsh-reader-synthetic-') as temp:
  p=pathlib.Path(temp)/'session.v4.jsonl'
  events=[{'type':'session','version':4,'id':'synthetic-fixture','cwd':'synthetic-fixture','isSeeded':False},
          {'type':'request/context','seq':0,'time':1,'data':{'provider':'deepseek-account','model':'deepseek-flash'}},
          {'type':'assistant/message','seq':1,'time':2,'data':{'turn':1,'step':1,'message':{'role':'assistant','content':[{'type':'text','text':'SYNTHETIC_PRIVATE_MARKER'}]},'usage':{'inputTokens':3,'outputTokens':2},'stream':[{'type':'chunk','chunk':{'type':'finish','reason':{'kind':'stop'}}}]}}]
  p.write_text('\n'.join(json.dumps(x) for x in events)+'\n',encoding='utf-8')
  n['read_session_metadata'](p,str(node))
  need(len(capt)==1 and capt[0].get('OPENAI_API_KEY')=='synthetic_secret','baseline_leak_witness')
  f, calls=wrapper_capture(src,node,True,data,reader)
  obs=f(p,str(node))
  expected=[{'record_type':'assistant/message','session_id':'synthetic-fixture','seq':1,'time_ms':2,'cwd':'synthetic-fixture','turn':1,'step':1,'provider':'deepseek-account','model':'deepseek-flash','observed_effort':None,'status':'completed','usage':{'inputTokens':3,'outputTokens':2}}]
  need(obs==expected and 'SYNTHETIC_PRIVATE_MARKER' not in json.dumps(obs),'reader_output')
  need(len(calls)==1 and set(calls[0][1]['env'])==({'SYSTEMROOT','WINDIR','PATH'} if os.name=='nt' else {'PATH'}),'actual_environment')
  need(calls[0][0]==[str(node.resolve()),str(reader),str(p)] and 'shell' not in calls[0][1],'actual_argv')
  bad=pathlib.Path(temp)/'bad.jsonl';bad.write_text('{',encoding='utf-8')
  try:f(bad,str(node))
  except ValueError as e:need(str(e)=='dsh_session_invalid_json','reader_invalid_reason')
  else:raise ValueError('invalid_reader_admitted')
 return {'valid':1,'invalid':1,'baseline_forwarding_reproduced_with_fake_process':True,'actual_node_output_matches_independent_fixture':True,'child_env_keys':sorted(calls[0][1]['env']),'native_node_sha256':h(node.read_bytes())}
def main():
 a=argparse.ArgumentParser();a.add_argument('--node',required=True,type=pathlib.Path);a.add_argument('--node-sha256',required=True);a.add_argument('--base',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parent);x=a.parse_args()
 src=(x.base/'dsh_import.py').read_bytes();base=(x.base/'baseline.py').read_bytes();reader=x.base/'dsh_session_reader.mjs'
 need(h(src)==CANDIDATE and h(base)==BASELINE and h(reader.read_bytes())==READER,'source_identity')
 node=x.node.resolve(strict=True);need(h(node.read_bytes())==x.node_sha256,'node_identity')
 e,em=test_env(src);r,rm=test_resolver(src);native=test_actual(src,base,node,reader)
 print(json.dumps({'head':'db1bcba1cf0794a03d5490b7b473c0b172ee2550','candidate_sha256':CANDIDATE,'env_worlds':e,'resolver_worlds':r,'semantic_mutants':em+rm,'actual_reader':native,'limit':'Operator PATH/executable selection trust, host OS bootstrap, arbitrary Node authenticity, and full app suite not established; synthetic local reader only.'},sort_keys=True))
if __name__=='__main__':main()

