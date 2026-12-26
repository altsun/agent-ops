import pathlib,tarfile,io,hashlib,subprocess,tomllib,json,re
p=pathlib.Path('/input');tmp=pathlib.Path('/tmp/editable-test')
def req(v,m):
 if not v:raise ValueError(m)
def H(b):return hashlib.sha256(b).hexdigest()
src=(p/'agentops-build-src.tar').read_bytes();req(H(src)=='ac4fe73fc13824fc6a62e93c0ea77a28e7816add65db6c70f9dae0a4c4fbe2c7','source')
cfg=(p/'candidate-build-pyproject-v2.toml').read_bytes();req(H(cfg)=='2f6aa586a0d7db44dcc99b00acaaa13b8dcf409bb1e7dec6695cf077e5db341b','config')
lock=(p/'toolchain-output/uv-v2.lock').read_bytes();req(H(lock)=='82cd7c9c325ba831eda0911360a819ac80154c69caf3ee970a110aa84bdffe1c','lock')
tmp.mkdir()
def run(mode,candidate):
 base=tmp/mode;base.mkdir()
 with tarfile.open(fileobj=io.BytesIO(src),mode='r:') as t:
  for m in t:
   if m.isdir():continue
   q=pathlib.PurePosixPath(m.name);req(m.isfile() and not q.is_absolute() and '..' not in q.parts,'source path')
   dst=base/m.name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(candidate if m.name=='pyproject.toml' else lock if m.name=='uv.lock' else t.extractfile(m).read())
 env={'PATH':'/usr/local/bin:/usr/bin:/bin','HOME':str(base/'home'),'UV_CACHE_DIR':str(base/'cache'),'UV_PYTHON_DOWNLOADS':'never','UV_NO_PROGRESS':'1','TZ':'UTC','SOURCE_DATE_EPOCH':'315532800'}
 q=subprocess.run(['/uv','venv','--offline','--python','/usr/local/bin/python',str(base/'.venv')],cwd=base,env=env,capture_output=True,text=True,timeout=60);req(q.returncode==0,'venv create failed')
 cmd=['/uv','pip','install','--python',str(base/'.venv/bin/python'),'--offline','--no-index','--find-links','/input/build-tool-wheels','--no-cache','--no-deps','--require-build-hashes','--editable','.']
 q=subprocess.run(cmd,cwd=base,env=env,capture_output=True,text=True,timeout=90)
 print(mode,q.returncode,q.stderr[-1400:],flush=True)
 return base,q
b,q=run('valid',cfg);req(q.returncode==0,'editable positive')
site=b/'.venv/lib/python3.12/site-packages'
pth=list(site.glob('*agentops*.pth'));req(len(pth)==1,'mapping count')
lines=pth[0].read_text().splitlines();req(lines==[str(b/'src')],'editable path mismatch')
dist=list(site.glob('agentops-*.dist-info'));req(len(dist)==1,'dist info')
meta=dist[0]/'METADATA';req('Name: agentops\n' in meta.read_text() and 'Version: 0.1.0\n' in meta.read_text(),'metadata')
badcfg=cfg.replace(b'415290b84f464d2884303fca8974d38e7b85579069fab02a15db0828fbb1446d',b'0'*64)
_,bad=run('wrong-hash',badcfg);req(bad.returncode!=0 and 'Hash mismatch' in bad.stderr,'hash failure')
removed=b'\n'.join(l for l in cfg.splitlines() if b'trove-classifiers==' not in l)+b'\n'
_,missing=run('missing-pin',removed);req(missing.returncode!=0 and 'no trusted hash' in missing.stderr.lower(),'missing pin failure')
unbound=b'\n'.join(l for l in cfg.splitlines() if b'editables==' not in l)+b'\n'
_,dynamic=run('missing-dynamic-pin',unbound)
req(dynamic.returncode!=0 and 'no trusted hash' in dynamic.stderr.lower() and 'editables' in dynamic.stderr,'missing dynamic build pin failure')
print('RECEIPT_JSON '+json.dumps(dict(head='db1bcba1cf0794a03d5490b7b473c0b172ee2550',candidate_sha256=H(cfg),lock_sha256=H(lock),status='EDITABLE_MAPPING_VERIFIED',controls={'positive':True,'changed_hash_rejected':True,'missing_transitive_pin_rejected':True,'missing_dynamic_pin_rejected':True},limits='Offline uv pip editable install without runtime deps, exact locked project check separate; no claim full uv sync or historical hosted inputs.'),sort_keys=True))

