import argparse,ast,difflib,hashlib,json,os,pathlib,stat,tempfile,xml.etree.ElementTree as ET
from xml.dom import minidom
parser=argparse.ArgumentParser(description='Verify exact baseline-to-candidate projection with synthetic fixtures')
parser.add_argument('--baseline',type=pathlib.Path,required=True)
parser.add_argument('--candidate',type=pathlib.Path,required=True)
args=parser.parse_args()
REL='verification/native-acceptance/windows/collect.py'
old=args.baseline.read_bytes()
def req(x,m):
 if not x:raise ValueError(m)
def sha(x):return hashlib.sha256(x).hexdigest()
req(sha(old)=='0b49195088b7105b68e9f95db914fb2de92fa59827a1c91689bfc895819ab292','base bytes')
s=old.decode('utf-8')
marker='\ndef safe_env():'
helper="""
class _SchedulerTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise Invalid('scheduler_xml_doctype')


def read_scheduler_xml(path):
    # The isolated scheduler generator writes UTF-8 with no DTD. Bound bytes
    # after opening, rather than trusting just a pre-read stat.
    p=no_reparse(path)
    need(p.is_file(),'invalid_input_file')
    with p.open('rb') as stream:
        raw=stream.read(65537)
    need(len(raw)<=65536,'scheduler_xml_size')
    try:
        text=raw.decode('utf-8','strict')
        root=ET.fromstring(text, parser=ET.XMLParser(target=_SchedulerTreeBuilder()))
    except (UnicodeError, ET.ParseError) as exc:
        raise Invalid('scheduler_xml_invalid') from exc
    need(root.tag=='{http://schemas.microsoft.com/windows/2004/02/mit/task}Task',
         'scheduler_xml_root')
    return root

"""
req(s.count(marker)==1 and s.count('ET.fromstring(read_small(sp,65536))')==2,'exact change sites')
new=s.replace(marker,'\n'+helper+marker,1).replace('ET.fromstring(read_small(sp,65536))','read_scheduler_xml(sp)')
# Make the exact patch from immutable baseline; no real collector invocation.
actual=args.candidate.read_bytes()
req(actual==new.encode('utf-8') and sha(actual)=='a29777600d6f2efbaae8b15a338ba7fc5f2995d9f408b0a25e5c8eebd2ef6376','candidate file mismatch')
patch=''.join(difflib.unified_diff(s.splitlines(True),new.splitlines(True),fromfile='a/'+REL,tofile='b/'+REL))

# Compare source AST call inventory and unchanged non-target functions.
bt,ct=ast.parse(s),ast.parse(actual)
def functions(tree):return {n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
bf,cf=functions(bt),functions(ct)
req(set(cf)-set(bf)=={'read_scheduler_xml'},'new functions')
changed={k for k in bf if ast.dump(bf[k],include_attributes=False)!=ast.dump(cf[k],include_attributes=False)}
# Only the two containing functions may change. Derive actual exact names.
owners=set()
for name,n in bf.items():
 if any(isinstance(x,ast.Call) and ast.unparse(x.func)=='ET.fromstring' and x.args and ast.unparse(x.args[0])=='read_small(sp, 65536)' for x in ast.walk(n)):owners.add(name)
req(len(owners)==2 and changed==owners,'unexpected behavioral change')
req(sum(isinstance(n,ast.Call) and ast.unparse(n.func)=='read_scheduler_xml' for n in ast.walk(ct))==2,'call count')
# Exact functions and class executed in a disposable workspace, no collector module import.
class Invalid(Exception):pass
def need(ok,m):
 if not ok:raise Invalid(m)
def scope(tree):
 selected=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('no_reparse','read_scheduler_xml') or isinstance(n,ast.ClassDef) and n.name=='_SchedulerTreeBuilder']
 env={'ET':ET,'Invalid':Invalid,'need':need,'Path':pathlib.Path,'os':os,'stat':stat}
 exec(compile(ast.fix_missing_locations(ast.Module(body=selected,type_ignores=[])),'isolated-parser','exec'),env)
 return env['read_scheduler_xml']
parse=scope(ct)
NS='http://schemas.microsoft.com/windows/2004/02/mit/task'
def xml(text):
 # ordinary text generated with standard XML escaping
 e=ET.Element('{'+NS+'}Task');element=ET.SubElement(e,'Command');element.text=text
 return ET.tostring(e,encoding='utf-8',xml_declaration=True)
valid=0;controls=[]
with tempfile.TemporaryDirectory(prefix='mana-xml-bound-') as tmp:
 p=pathlib.Path(tmp)/'task.xml'
 for value in ('plain','with space','ampersand &', 'angle < >', 'quote "','', 'line\nline'):
  payload=xml(value);p.write_bytes(payload)
  obj=parse(p)
  dom=minidom.parseString(payload)
  node=dom.getElementsByTagName('Command')[0]
  expected=''.join(x.data for x in node.childNodes if x.nodeType==x.TEXT_NODE)
  req((obj.findtext('Command') or '')==expected,'DOM oracle mismatch');valid+=1
 # Exact boundary valid document, trailing ordinary space is legal.
 payload=xml('fixture');p.write_bytes(payload+b' '*(65536-len(payload)));req(parse(p).tag=='{'+NS+'}Task','size boundary');valid+=1
 def neg(label,payload,reason):
  p.write_bytes(payload)
  try:parse(p)
  except Invalid as e:req(str(e)==reason,'wrong reason '+label+': '+str(e));controls.append(label)
  else:raise ValueError(label+' admitted')
 neg('oversize',payload+b' '*(65537-len(payload)),'scheduler_xml_size')
 neg('malformed',b'<Task>','scheduler_xml_invalid')
 neg('wrong root',b'<Task/>','scheduler_xml_root')
 neg('invalid UTF8',b'\xff','scheduler_xml_invalid')
 # Harmless DTD declaration, no entities or external identifiers.
 neg('doctype',('<!DOCTYPE Task><Task xmlns="'+NS+'"/>').encode(),'scheduler_xml_doctype')
 p.unlink()
 try:parse(p)
 except Invalid as e:req(str(e)=='missing_isolated_path','missing wrong reason');controls.append('missing file')
 else:raise ValueError('missing accepted')
 # Bounded admission abstraction: pure boolean/size predicate; demonstrate usable success.
 states=0;admitted=0
 for size in range(65538):
  for utf in (False,True):
   for dtd in (False,True):
    for shape in (False,True):
     predicate=size<=65536 and utf and not dtd and shape
     reference=(size,utf,dtd,shape) in ((size,True,False,True),) and size<65537
     req(predicate==reference,'admission disagreement');states+=1;admitted+=predicate
 req(admitted==65537 and valid==8 and len(controls)==6,'nonvacuity')
print(json.dumps({'base_sha256':sha(old),'candidate_sha256':sha(new.encode()),'patch_sha256':sha(patch.encode()),'source_paths':1,'changed_functions':sorted(changed),'actual_positive':valid,'negative_controls':controls,'bounded_admission_states':states,'bounded_admitted':admitted,'limits':'Synthetic exact parser and read cap only; no race-proof filesystem open, actual Windows collector, external parser test, scheduler execution or real XML.'},sort_keys=True,separators=(',',':')))

