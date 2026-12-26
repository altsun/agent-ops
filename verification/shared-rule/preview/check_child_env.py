import argparse,ast,copy,difflib,hashlib,json,pathlib,types,itertools
parser=argparse.ArgumentParser(description='Verify exact baseline-to-candidate projection with synthetic fixtures')
parser.add_argument('--baseline',type=pathlib.Path,required=True)
parser.add_argument('--candidate',type=pathlib.Path,required=True)
args=parser.parse_args()
REL='verification/shared-rule/preview/test_preview.py'
raw=args.baseline.read_bytes()
def req(ok,msg):
 if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
req(sha(raw)=='fd0ce065d3443e4a4d4e5e7eb438729476cdc59dd0b6d71db8ff10c9906f6cb7','base')
s=raw.decode()
helper="""
_CHILD_ENV = None


def child_environment(parent, data, temp):
    # PATH and platform runtime values are trusted prerequisites, not credentials.
    keep=('PATH','SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATHEXT',
          'OS','PROCESSOR_ARCHITECTURE','LANG','LC_ALL','LC_CTYPE')
    env={name:parent[name] for name in keep if name in parent}
    # Runtime caches must not enter the fixture journal. Only the two
    # storage locator variables point to the synthetic data directory.
    env.update(LOCALAPPDATA=str(data),XDG_DATA_HOME=str(data))
    env.update({name:str(temp) for name in (
        'HOME','USERPROFILE','APPDATA','XDG_CONFIG_HOME','XDG_CACHE_HOME',
        'XDG_STATE_HOME','TEMP','TMP','TMPDIR')})
    # Explicitly preserve the preview helper's offline Git policy.
    env.update(GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,
               GIT_ATTR_NOSYSTEM='1',GIT_ALLOW_PROTOCOL='',GIT_NO_LAZY_FETCH='1',
               GIT_TERMINAL_PROMPT='0',GIT_OPTIONAL_LOCKS='0',GIT_CONFIG_COUNT='2',
               GIT_CONFIG_KEY_0='core.fsmonitor',GIT_CONFIG_VALUE_0='false',
               GIT_CONFIG_KEY_1='core.untrackedCache',GIT_CONFIG_VALUE_1='false')
    env.update(POWERSHELL_TELEMETRY_OPTOUT='1',POWERSHELL_UPDATECHECK='Off')
    return env


def child_run(*args, **kwargs):
    if _CHILD_ENV is None or 'env' in kwargs:
        raise RuntimeError('child_environment_required')
    return subprocess.run(*args, env=dict(_CHILD_ENV), **kwargs)


def child_check_output(*args, **kwargs):
    if _CHILD_ENV is None or 'env' in kwargs:
        raise RuntimeError('child_environment_required')
    return subprocess.check_output(*args, env=dict(_CHILD_ENV), **kwargs)

"""
req(s.count('subprocess.run(')==9 and s.count('subprocess.check_output(')==2,'baseline process inventory')
# Redirect existing calls before adding the two wrappers.
candidate=s.replace('subprocess.run(','child_run(').replace('subprocess.check_output(','child_check_output(')
req(candidate.count('\ndef put(')==1,'insert')
candidate=candidate.replace('\ndef put(', '\n'+helper+'\ndef put(',1)
req(candidate.count('def main():\n')==1,'main')
candidate=candidate.replace('def main():\n','def main():\n    global _CHILD_ENV\n    if not __debug__:\n        raise RuntimeError("verification requires assertions enabled")\n',1)
marker='        os.environ["LOCALAPPDATA"] = str(data)\n'
req(candidate.count(marker)==1,'initialization')
candidate=candidate.replace(marker,marker+'        temp = base / "child-temp"\n        temp.mkdir()\n        _CHILD_ENV = child_environment(os.environ, data, temp)\n',1)
actual=args.candidate.read_bytes()
req(actual==candidate.encode('utf-8') and sha(actual)=='6e73d493c562d4f24533d25b1e1eecc832ddc765dfbd02aaba1f670d680569cf','candidate file mismatch')
ct=ast.parse(actual);bt=ast.parse(s)
# Every previously inherited launch is reached via one of the wrappers.
direct=[n for n in ast.walk(ct) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='subprocess' and n.func.attr in ('run','check_output')]
req(len(direct)==2 and all(any(k.arg=='env' for k in n.keywords) for n in direct),'unwrapped launch')
wrapped=[n for n in ast.walk(ct) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ('child_run','child_check_output')]
req(len(wrapped)==11,'wrapped invocation count')
# Exact call arguments/keywords preserved via projection of the AST (ignores function selector).
before=[n for n in ast.walk(bt) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name) and n.func.value.id=='subprocess' and n.func.attr in ('run','check_output')]
def sig(n):return (tuple(ast.dump(x,include_attributes=False) for x in n.args),tuple(ast.dump(x,include_attributes=False) for x in n.keywords))
req(sorted(map(sig,before))==sorted(map(sig,wrapped)),'argument projection')
# Run only pure policy/wrapper functions, no actual user environment/child.
defs=[n for n in ct.body if isinstance(n,ast.FunctionDef) and n.name in ('child_environment','child_run','child_check_output')]
def ns_for(platform, defs):
 calls=[]
 def fake(*args,**kwargs):calls.append((args,kwargs));return 'synthetic_receipt'
 ns={'os':types.SimpleNamespace(devnull='NUL' if platform=='nt' else '/dev/null'),'subprocess':types.SimpleNamespace(run=fake,check_output=fake),'_CHILD_ENV':None}
 exec(compile(ast.fix_missing_locations(ast.Module(body=copy.deepcopy(defs),type_ignores=[])),'child-fixture','exec'),ns)
 return ns,calls
runtime=('PATH','SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATHEXT','OS','PROCESSOR_ARCHITECTURE','LANG','LC_ALL','LC_CTYPE')
home=('LOCALAPPDATA','XDG_DATA_HOME')
tmp=('HOME','USERPROFILE','APPDATA','XDG_CONFIG_HOME','XDG_CACHE_HOME','XDG_STATE_HOME','TEMP','TMP','TMPDIR')
def oracle(parent,platform):
 c=dict([(k,parent[k]) for k in runtime if k in parent]+[(k,'fixture-data') for k in home]+[(k,'fixture-temp') for k in tmp])
 c.update({'GIT_CONFIG_NOSYSTEM':'1','GIT_CONFIG_GLOBAL':'NUL' if platform=='nt' else '/dev/null','GIT_ATTR_NOSYSTEM':'1','GIT_ALLOW_PROTOCOL':'','GIT_NO_LAZY_FETCH':'1','GIT_TERMINAL_PROMPT':'0','GIT_OPTIONAL_LOCKS':'0','GIT_CONFIG_COUNT':'2','GIT_CONFIG_KEY_0':'core.fsmonitor','GIT_CONFIG_VALUE_0':'false','GIT_CONFIG_KEY_1':'core.untrackedCache','GIT_CONFIG_VALUE_1':'false'})
 c.update({'POWERSHELL_TELEMETRY_OPTOUT':'1','POWERSHELL_UPDATECHECK':'Off'})
 return c
count=0;neg=[]
for platform in ('nt','posix'):
 ns,calls=ns_for(platform,defs)
 for mask in range(1<<len(runtime)):
  p={k:'fixture-'+k for j,k in enumerate(runtime) if mask&(1<<j)}
  for extra in (0,1):
   parent=dict(p)
   if extra:parent.update({'SYNTHETIC_UNRELATED':'sentinel','GIT_CONFIG_COUNT':'999','HOME':'old-home','TMP':'old-temp','PYTHONPATH':'old-path','HTTP_PROXY':'old-proxy','POWERSHELL_TELEMETRY_OPTOUT':'0','POWERSHELL_UPDATECHECK':'Default'})
   out=ns['child_environment'](parent,'fixture-data','fixture-temp')
   req(out==oracle(parent,platform),'oracle disagreement')
   count+=1
 for fn in ('child_run','child_check_output'):
  try:ns[fn](['fixture'])
  except RuntimeError as e:req(str(e)=='child_environment_required','uninitialized reason');neg.append(platform+' '+fn+' no env')
  else:raise ValueError('uninitialized admitted')
 ns['_CHILD_ENV']=ns['child_environment']({},'fixture-data','fixture-temp')
 for fn in ('child_run','child_check_output'):
  req(ns[fn](['fixture'],timeout=1)=='synthetic_receipt','call result')
  req(calls[-1][1]['env']==oracle({},platform),'wrapper env projection')
  req(calls[-1][1]['env'] is not ns['_CHILD_ENV'],'wrapper copies')
  try:ns[fn](['fixture'],env={})
  except RuntimeError as e:req(str(e)=='child_environment_required','override reason');neg.append(platform+' '+fn+' override')
  else:raise ValueError('override admitted')
 # Removed allowlist mutant: inherit parent keys, then fixed fixture settings (invalid).
 m=copy.deepcopy(defs)
 f=next(n for n in m if n.name=='child_environment')
 assign=next(n for n in f.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id=='env')
 assign.value=ast.parse('dict(parent)',mode='eval').body
 mutated,_=ns_for(platform,m)
 p={'SYNTHETIC_UNRELATED':'sentinel'}
 req(mutated['child_environment'](p,'fixture-data','fixture-temp')!=oracle(p,platform),'allowlist mutant survived')
 neg.append(platform+' removed allowlist')
req(count==8192 and len(neg)==10,'nonvacuity')
# Inspect exact guard semantics in candidate without calling main.
m=next(n for n in ct.body if isinstance(n,ast.FunctionDef) and n.name=='main')
guard=m.body[1]
req(isinstance(guard,ast.If) and ast.unparse(guard.test)=='not __debug__','optimization guard')
patch=''.join(difflib.unified_diff(s.splitlines(True),candidate.splitlines(True),fromfile='a/'+REL,tofile='b/'+REL))

print(json.dumps({'base_sha256':sha(raw),'candidate_sha256':sha(candidate.encode()),'patch_sha256':sha(patch.encode()),'original_launches':11,'wrapped_launches':len(wrapped),'scope_cases':count,'negative_controls':neg,'limits':'Mock policy and wrappers only; full historical integration and native PowerShell not run; retained PATH/runtime values require caller trust. No real child, home or credentials.'},sort_keys=True,separators=(',',':')))

