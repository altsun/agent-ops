"""Actual private Python3/Bash identity, negative and mutation controls."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from v15_shell_fixture import PortableV15Shell,need


def witness(shell):
    command='python3 -I -B -S -c "import sys,json; print(json.dumps([sys.executable,list(sys.version_info[:3]),sys.flags.isolated,sys.flags.no_site,sys.dont_write_bytecode]))"'
    result=subprocess.run([shell.bash,"--noprofile","--norc","-c",command],
                          env=shell.child_env({}),capture_output=True,timeout=15)
    need(result.returncode==0 and not result.stderr,"actual private interpreter")
    row=json.loads(result.stdout)
    need(Path(row[0]).resolve(strict=True)==Path(sys.executable).resolve(strict=True)
         and row[1]==list(sys.version_info[:3]) and row[2:]==[1,1,True],"exact current no-site Python")


def denied(fn,label):
    try:fn()
    except (ValueError,FileNotFoundError):return
    raise ValueError("negative not rejected: "+label)


def main():
    old=(HERE/"check-expiring-integration.py").read_bytes().replace(b"\r\n",b"\n")
    need(hashlib.sha256(old).hexdigest()=="4a708f970a1beaac0cd107afe507e67f36c92948557dc8a9345f4780b5c248cc",
         "historical workstation alias guard unchanged")
    positives=negatives=mutants=0;symlink=hardlink="NOT_RUN"
    with tempfile.TemporaryDirectory() as td:
        root=Path(td);fresh=root/"fixture-private"
        need(not fresh.exists(),"clean fixture, no pre-existing alias")
        shell=PortableV15Shell(fresh);witness(shell);positives+=1
        denied(lambda:PortableV15Shell(fresh),"preexisting root");negatives+=1
        original=shell.shim.read_bytes()
        # Wrong but harmless equivalent interpreter alias must be refused on
        # exact bytes, not because the shell would crash.
        shell.shim.write_bytes(original+b"# synthetic different alias\n")
        denied(lambda:witness(shell),"different shim");negatives+=1
        shell.shim.write_bytes(original);witness(shell);positives+=1
        for key in ("PATH","BASH_ENV","ENV","PYTHONPATH","PYTHONHOME"):
            denied(lambda key=key:shell.child_env({key:"synthetic-decoy"}),"hijack "+key);negatives+=1
        need("GITHUB_TOKEN" not in shell.child_env({"GITHUB_TOKEN":"synthetic-token"}),"no token inheritance");positives+=1
        original_path=shell.env["PATH"];shell.env["PATH"]=str(root)+os.pathsep+original_path
        denied(lambda:witness(shell),"fixture PATH tamper");negatives+=1
        shell.env["PATH"]=original_path
        backup=root/"exact-shim-backup";shell.shim.replace(backup)
        try:
            shell.shim.symlink_to(backup)
        except OSError:
            # Windows may deny unprivileged symlinks. No escalation or
            # alternate path; Linux lane must exercise actual symlink.
            symlink="UNAVAILABLE"
        else:
            denied(lambda:witness(shell),"actual symlink");negatives+=1;symlink="PASS"
            shell.shim.unlink()
        backup.replace(shell.shim)
        backup=root/"linked-shim";shell.shim.replace(backup)
        try:
            os.link(backup,shell.shim)
        except OSError:
            hardlink="UNAVAILABLE"
        else:
            denied(lambda:witness(shell),"actual hardlink");negatives+=1;hardlink="PASS"
            shell.shim.unlink()
        backup.replace(shell.shim)
        witness(shell);positives+=1
        # Real omission of exact-byte guard: harmless modified alias would
        # actually execute exact interpreter, so the negative is nonvacuous.
        source=(HERE/"v15_shell_fixture.py").read_text(encoding="utf-8")
        anchor='need(self.shim.read_bytes() == self.expected_shim, "exact private python3 shim bytes")'
        need(source.count(anchor)==1,"mutation anchor")
        ns={"__name__":"portable_shell_mutant","__file__":str(HERE/"v15_shell_fixture.py")}
        exec(compile(source.replace(anchor,"pass",1),"portable_shell_mutant","exec"),ns)
        other=ns["PortableV15Shell"](root/"mutant-private")
        other.shim.write_bytes(other.shim.read_bytes()+b"# synthetic different alias\n")
        witness(other);mutants+=1
    need(os.name=="nt" or symlink=="PASS","Linux actual symlink negative required")
    need(hardlink=="PASS","actual hardlink negative required")
    print(f"V15 PORTABLE SHELL PASS positives={positives} negatives={negatives} mutants={mutants} symlink={symlink} hardlink={hardlink}")
if __name__=="__main__":main()
