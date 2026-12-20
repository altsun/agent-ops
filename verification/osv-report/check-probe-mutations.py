"""Reject only at the targeted assertion, never on infrastructure errors."""
import subprocess, sys, tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
source = (here/"git_probe.py").read_text()
cases = [
    ("fix not in lineage","True","assert actual is expected"),
    ("other_gap or git_result is None","git_result is None","assert (not gap)"),
    ("existing_hit or git_result is True","git_result is True","assert (not h or hit)"),
    ("if sha256(rebuilt).hexdigest() != digest:", "if False:", "wrong-source"),
    ("if len(commits) != 1", "if False", "twin) is None"),
]
for old,new,target in cases:
    if source.count(old)!=1:
        sys.exit("mutation anchor error")
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp,"git_probe.py").write_text(source.replace(old,new))
        cmd = "import sys,runpy;sys.path[:0]=sys.argv[1:3];runpy.run_path(sys.argv[3])"
        r=subprocess.run([sys.executable,"-I","-B","-c",cmd,tmp,str(here),str(here/"check-git-probe.py")],
                         capture_output=True,text=True)
        if r.returncode!=1 or target not in r.stderr or not r.stderr.rstrip().endswith("AssertionError"):
            sys.exit("survivor or unrelated error "+old+" "+r.stderr[-400:])
        print("Rejected",old)
