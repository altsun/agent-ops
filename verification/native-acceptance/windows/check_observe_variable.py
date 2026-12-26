"""Exact lexical projection for the reviewed loop-variable rename.
No PowerShell, task scheduler, or event-log execution is performed.
"""
import pathlib, re, subprocess
ROOT=pathlib.Path(__file__).resolve().parents[3]
BASE="db1bcba1cf0794a03d5490b7b473c0b172ee2550"
FILE="verification/native-acceptance/windows/Observe-Windows.ps1"
OLD=re.compile(rb"\$event(?![A-Za-z0-9_])",re.I)
NEW=re.compile(rb"\$taskevent(?![A-Za-z0-9_])",re.I)
def require(q,m):
    if not q:raise RuntimeError(m)
def expected(before):
    require(not NEW.search(before),"new name collision")
    result,n=OLD.subn(b"$taskEvent",before)
    require(n==4,"unexpected lexical occurrence count")
    return result
before=subprocess.check_output(["git","-C",str(ROOT),"show",BASE+":"+FILE])
after=(ROOT/FILE).read_bytes()
projection=expected(before)
require(projection==after,"non-alpha edit")
require(not OLD.search(after) and len(NEW.findall(after))==4,"occurrence witness")
for mutant in (before,after.replace(b"$taskEvent",b"$event",1),after.replace(b"5000",b"5001",1)):
    require(mutant!=projection,"negative survived")
try:
    expected(before+b"\n$taskEvent = $null")
except RuntimeError as e:
    require(str(e)=="new name collision","wrong collision reason")
else:
    raise RuntimeError("collision survived")
print("Exact four lexical substitutions; four independent negative controls; no PowerShell execution")
