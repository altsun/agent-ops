import argparse,ast,copy,difflib,hashlib,json,os,pathlib,stat,tempfile,xml.etree.ElementTree as ET,math
from xml.dom import minidom
parser=argparse.ArgumentParser(description='Verify exact #125 baseline and synthetic JUnit parser')
parser.add_argument('--baseline',type=pathlib.Path,required=True)
parser.add_argument('--candidate',type=pathlib.Path,required=True)
args=parser.parse_args()
raw=args.baseline.read_bytes()
def req(ok,m):
 if not ok:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
req(sha(raw)=='5e9849b9572f7afb3aae20783ef335e7cfeb54b871d70fe9dc5446cd1cf44f1e','base')
s=raw.decode()
helper="""
JUNIT_MAX_BYTES = 2 * 1024 * 1024


class _JUnitTreeBuilder(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise ValueError('junit_doctype')


def read_junit_cases(path, expected_names):
    # Pytest writes an isolated UTF-8 report. Accept exactly the selected
    # test identities, not merely a matching count of passing cases.
    expected = tuple(expected_names)
    if not 1 <= len(expected) <= 2 or len(set(expected)) != len(expected):
        raise ValueError('junit_expected_identity')
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise ValueError('junit_invalid_file')
            raw = stream.read(JUNIT_MAX_BYTES + 1)
    except OSError as exc:
        raise ValueError('junit_invalid_file') from exc
    if len(raw) > JUNIT_MAX_BYTES:
        raise ValueError('junit_size')
    try:
        text = raw.decode('utf-8', 'strict')
        root = ET.fromstring(text, parser=ET.XMLParser(target=_JUnitTreeBuilder()))
    except (UnicodeError, ET.ParseError) as exc:
        raise ValueError('junit_invalid_xml') from exc
    if root.tag == 'testsuite':
        suites = [root]
    elif root.tag == 'testsuites':
        suites = root.findall('testsuite')
        if not suites or len(suites) != len(root):
            raise ValueError('junit_schema')
    else:
        raise ValueError('junit_schema')
    nodes = [node for suite in suites for node in suite.findall('testcase')]
    if len(nodes) != sum(1 for _ in root.iter('testcase')):
        raise ValueError('junit_schema')
    names = [node.get('name') for node in nodes]
    if len(names) != len(expected) or len(set(names)) != len(names) or set(names) != set(expected):
        raise ValueError('junit_case_identity')
    result = []
    for node in nodes:
        states = [child.tag for child in node if child.tag in ('failure', 'error', 'skipped')]
        descendants = [child.tag for child in node.iter() if child is not node and child.tag in ('failure', 'error', 'skipped')]
        if len(states) != len(descendants) or len(states) > 1:
            raise ValueError('junit_case_state')
        seconds = node.get('time')
        try:
            if seconds is None or not math.isfinite(float(seconds)) or float(seconds) < 0:
                raise ValueError('junit_case_time')
        except (TypeError, ValueError) as exc:
            raise ValueError('junit_case_time') from exc
        result.append({'name': node.get('name'), 'result': states[0] if states else 'passed',
                       'seconds': seconds})
    return result

"""
oldblock="""    cases = []
    if (out / 'junit.xml').is_file():
        root = ET.parse(out / 'junit.xml').getroot()
        for case in root.iter('testcase'):
            result = next((k for k in ('failure', 'error', 'skipped')
                           if case.find(k) is not None), 'passed')
            cases.append({'name': case.get('name'), 'result': result, 'seconds': case.get('time')})
"""
newblock="""    junit_error = None
    try:
        cases = read_junit_cases(out / 'junit.xml', [target.rsplit('::', 1)[-1] for target in targets])
    except ValueError as exc:
        cases = []
        junit_error = str(exc)
"""
req(s.count('import shutil\n')==1 and s.count('\ndef main():')==1 and s.count(oldblock)==1,'change sites')
candidate=s.replace('import shutil\n','import shutil\nimport stat\n',1).replace('\ndef main():','\n'+helper+'\ndef main():',1).replace(oldblock,newblock,1)
candidate=candidate.replace('meta.update(pytest_exit_code=code, cases=cases, verified=ok,','meta.update(pytest_exit_code=code, cases=cases, verified=ok, junit_error=junit_error,',1)
actual=args.candidate.read_bytes()
req(actual==candidate.encode('utf-8') and sha(actual)=='853227b2c8e8947a3f3d25126d97b111e1bb7a3ec52908140862807c5f7cb0fd','candidate identity')
bt=ast.parse(s);ct=ast.parse(actual)
bf={n.name:n for n in bt.body if isinstance(n,ast.FunctionDef)};cf={n.name:n for n in ct.body if isinstance(n,ast.FunctionDef)}
req(set(cf)-set(bf)=={'read_junit_cases'},'new helper')
req({k for k in bf if ast.dump(bf[k],include_attributes=False)!=ast.dump(cf[k],include_attributes=False)}=={'main'},'unexpected source change')
req(sum(isinstance(n,ast.Call) and ast.unparse(n.func)=='read_junit_cases' for n in ast.walk(ct))==1,'main binding')
# Compile only the exact isolated parser and truth predicate; no DB, subprocess, or execution of main.
selected=[n for n in ct.body if (isinstance(n,ast.FunctionDef) and n.name in ('read_junit_cases','verification_passed')) or (isinstance(n,ast.ClassDef) and n.name=='_JUnitTreeBuilder') or (isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='JUNIT_MAX_BYTES' for x in n.targets))]
env={'os':os,'ET':ET,'stat':stat,'math':math}
exec(compile(ast.fix_missing_locations(ast.Module(body=selected,type_ignores=[])),'isolated-junit','exec'),env)
parse=env['read_junit_cases']; gate=env['verification_passed']
names=('test_stage4b_probe','test_postgresql_revoke_over_legacy_cap')
def doc(cases,root='testsuites'):
 q=ET.Element('testsuite'); 
 for name,status,t in cases:
  c=ET.SubElement(q,'testcase',{'name':name,'time':t})
  if status!='passed':ET.SubElement(c,status)
 if root=='testsuite':return ET.tostring(q,encoding='utf-8')
 r=ET.Element(root);r.append(q);return ET.tostring(r,encoding='utf-8')
pos=0;neg=[];gate_rejects=0
with tempfile.TemporaryDirectory(prefix='mana-junit-fixture-') as td:
 p=pathlib.Path(td)/'junit.xml'
 def valid(cases,expected,root='testsuites'):
  global pos,gate_rejects
  payload=doc(cases,root);p.write_bytes(payload)
  actual=parse(p,expected)
  dom=minidom.parseString(payload)
  oracle=[]
  for n in dom.getElementsByTagName('testcase'):
   status=next((child.tagName for child in n.childNodes if child.nodeType==child.ELEMENT_NODE and child.tagName in ('failure','error','skipped')),'passed')
   oracle.append({'name':n.getAttribute('name'),'result':status,'seconds':n.getAttribute('time')})
  req(actual==oracle,'DOM oracle')
  expected_pass=all(c[1]=='passed' for c in cases)
  req(gate(0,actual,len(expected),True)==expected_pass,'report gate')
  req(not gate(1,actual,len(expected),True) and not gate(0,actual,len(expected),False),'nonpassing controls')
  pos+=1;gate_rejects+=not expected_pass
 for root in ('testsuite','testsuites'):
  for expected in ((names[0],),names):
   for statuses in __import__('itertools').product(('passed','failure','error','skipped'),repeat=len(expected)):
    valid([(n,st,'0.125') for n,st in zip(expected,statuses)],expected,root)
 def reject(label,payload,reason,expected=(names[0],)):
  p.write_bytes(payload)
  try:parse(p,expected)
  except ValueError as e:req(str(e)==reason,label+' reason '+str(e));neg.append(label)
  else:raise ValueError(label+' admitted')
 good=doc([(names[0],'passed','0')])
 # 2 MiB boundary includes only harmless trailing whitespace.
 p.write_bytes(good+b' '*(env['JUNIT_MAX_BYTES']-len(good))); req(len(parse(p,(names[0],)))==1,'size boundary');pos+=1
 reject('oversize',good+b' '*(env['JUNIT_MAX_BYTES']+1-len(good)),'junit_size')
 reject('malformed',b'<testsuite>','junit_invalid_xml')
 reject('invalid UTF8',b'\xff','junit_invalid_xml')
 reject('wrong root',b'<report/>','junit_schema')
 reject('benign doctype',b'<!DOCTYPE testsuite><testsuite/>','junit_doctype')
 reject('wrong case same count',doc([('other','passed','0')]),'junit_case_identity')
 reject('duplicate case',doc([(names[0],'passed','0'),(names[0],'passed','0')]),'junit_case_identity',names)
 reject('missing case',good,'junit_case_identity',names)
 reject('invalid time',doc([(names[0],'passed','NaN')]),'junit_case_time')
 reject('negative time',doc([(names[0],'passed','-1')]),'junit_case_time')
 reject('multiple status tags',b'<testsuite><testcase name="test_stage4b_probe" time="0"><failure/><skipped/></testcase></testsuite>','junit_case_state')
 reject('nested status',b'<testsuite><testcase name="test_stage4b_probe" time="0"><wrapper><failure/></wrapper></testcase></testsuite>','junit_case_state')
 reject('nested testcase',b'<testsuite><wrapper><testcase name="test_stage4b_probe" time="0"/></wrapper></testsuite>','junit_schema')
 reject('invalid expected duplicate',good,'junit_expected_identity',(names[0],names[0]))
 p.unlink()
 try:parse(p,(names[0],))
 except ValueError as e:req(str(e)=='junit_invalid_file','missing file reason');neg.append('missing file')
 else:raise ValueError('missing admitted')
 target=pathlib.Path(td)/'healthy.xml';target.write_bytes(good);p.symlink_to(target)
 try:parse(p,(names[0],))
 except ValueError as e:req(str(e)=='junit_invalid_file','symlink reason');neg.append('symlink')
 else:raise ValueError('symlink admitted')
 p.unlink();os.mkfifo(p)
 try:parse(p,(names[0],))
 except ValueError as e:req(str(e)=='junit_invalid_file','FIFO reason');neg.append('FIFO')
 else:raise ValueError('FIFO admitted')
 # Exhaust actual parse + gate over finite identity/status worlds.
 import collections,itertools
 worlds=0; admitted=0; gate_worlds=0; gate_pass=0
 options=list(itertools.product((*names,'other'),('passed','failure','error','skipped')))
 for expected in ((names[0],),names):
  for n in range(4):
   for items in itertools.product(options,repeat=n):
    cases=[(name,status,'0.1') for name,status in items]
    p.unlink(missing_ok=True);p.write_bytes(doc(cases))
    expected_valid=collections.Counter(name for name,status in items)==collections.Counter(expected)
    try:
     actual=parse(p,expected)
    except ValueError as e:
     req(not expected_valid and str(e)=='junit_case_identity','identity oracle wrong rejection')
    else:
     req(expected_valid,'identity oracle false acceptance');admitted+=1
     for code,complete in itertools.product((0,1),(False,True)):
      want=code==0 and complete is True and sum(status=='passed' for name,status in items)==n
      actual_pass=gate(code,actual,len(expected),complete)
      req(actual_pass==want,'gate oracle mismatch')
      gate_worlds+=1;gate_pass+=actual_pass
    worlds+=1
 req(worlds==3770 and admitted==36 and gate_worlds==144 and gate_pass==3,'bounded nonvacuity')
req(pos==41 and gate_rejects==36 and len(neg)==17,'nonvacuity')
patch=''.join(difflib.unified_diff(s.splitlines(True),candidate.splitlines(True),fromfile='a/scripts/stage4b_load_probe.py',tofile='b/scripts/stage4b_load_probe.py'))

print(json.dumps({'base_head':'ed5849a91b61445ed9a32f4f416f676292f58641','base_sha256':sha(raw),'candidate_sha256':sha(candidate.encode()),'patch_sha256':sha(patch.encode()),'actual_parser_cases':pos,'identity_worlds':worlds,'identity_admitted':admitted,'gate_worlds':gate_worlds,'gate_pass':gate_pass,'nonpassing_status_gate_cases':gate_rejects,'negative_controls':neg,'scope':'synthetic exact parser and gate predicate, DOM oracle; no DB/actual probe or real inputs run by checker; bounded read, no claim of arbitrary filesystem race immunity.'},sort_keys=True,separators=(',',':')))

