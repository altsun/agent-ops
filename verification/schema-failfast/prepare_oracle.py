"""Freeze bounded synthetic schema cases before evaluating candidate validators."""
import copy,hashlib,json,pathlib,sys
from jsonschema import Draft7Validator,FormatChecker
from importlib.metadata import version
P=pathlib.Path(__file__).resolve().parent
ROOT=P.parents[1]
if len(sys.argv)!=2:raise SystemExit('Usage: prepare_oracle.py <new-output.json>')
def need(x,m):
 if not x:raise RuntimeError(m)
prior=json.loads((P/'fixtures.json').read_text(encoding='utf-8'))
inputs=json.loads((P/'manifest.json').read_text(encoding='utf-8'))
need(hashlib.sha256((P/'fixtures.json').read_bytes()).hexdigest()==inputs['prior_fixtures_sha256'],'old corpus changed')
validators={}
for name in sorted({x['name'] for x in prior}):
 rel='schemas/'+name+'.v1.schema.json';p=ROOT/rel
 need(hashlib.sha256(p.read_bytes()).hexdigest()==inputs['schemas'][rel],'schema digest '+name)
 schema=json.loads(p.read_text(encoding='utf-8'));Draft7Validator.check_schema(schema)
 validators[name]=Draft7Validator(schema,format_checker=FormatChecker())
for row in prior:need(validators[row['name']].is_valid(row['value'])==row['expected'],'prior label mismatch')
rows=list(prior)
def arrays(value,path=()):
 if isinstance(value,list):
  yield path,value
  for i,x in enumerate(value):
   if i==0:yield from arrays(x,path+(i,))
 elif isinstance(value,dict):
  for k,x in value.items():yield from arrays(x,path+(k,))
def replace(root,path,value):
 parent=root
 for k in path[:-1]:parent=parent[k]
 parent[path[-1]]=value
def add(seed,name,kind,n,value,path=None):
 # independent JSON Schema oracle sets label; no candidate code consulted.
 expected=validators[seed['name']].is_valid(value)
 rows.append({'name':seed['name'],'case_id':name,'value':value,'expected':expected,'resource_family':kind,'repeat':n,'path':path or []})
for seed in prior:
 if not seed['expected']:continue
 for n in (1,2,4,8,16,32,64):
  x=copy.deepcopy(seed['value'])
  if isinstance(x,dict):
   x.update({'synthetic_extra_'+str(j):None for j in range(n)})
   add(seed,seed['case_id']+'-extra-'+str(n),seed['name']+':'+seed['case_id']+':extra',n,x)
  for path,items in arrays(seed['value']):
   if not path:continue
   x=copy.deepcopy(seed['value']);replace(x,path,[None]*n)
   key='.'.join(map(str,path));add(seed,seed['case_id']+'-array-'+key+'-'+str(n),seed['name']+':'+seed['case_id']+':array:'+key,n,x,list(path))
   if items:
    x=copy.deepcopy(seed['value']);replace(x,path,[copy.deepcopy(items[0]) for _ in range(n)])
    add(seed,seed['case_id']+'-repeat-valid-'+key+'-'+str(n),seed['name']+':'+seed['case_id']+':valid-array:'+key,n,x,list(path))
need(len({(r['name'],r['case_id']) for r in rows})==len(rows),'duplicate corpus identity')
need(all(len(json.dumps(x['value'],ensure_ascii=False,separators=(',',':')).encode())<=131072 for x in rows if x.get('resource_family')),'synthetic cap')
out=pathlib.Path(sys.argv[1])
need(not out.exists(),'output already exists')
out.write_text(json.dumps(rows,ensure_ascii=True,separators=(',',':'),sort_keys=True),encoding='utf-8')
need(len(rows)==inputs['expanded_case_count'] and hashlib.sha256(out.read_bytes()).hexdigest()==inputs['expanded_fixtures_sha256'],'expanded corpus identity')
print(json.dumps({'old_cases':len(prior),'new_cases':len(rows)-len(prior),'valid':sum(r['expected'] for r in rows),'invalid':sum(not r['expected'] for r in rows),'sha256':hashlib.sha256(out.read_bytes()).hexdigest(),'jsonschema':version('jsonschema'),'python':sys.version.split()[0],'precommitted_candidate_error_count_bound':128},sort_keys=True))
