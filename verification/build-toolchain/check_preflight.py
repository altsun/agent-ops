"""Exercise the actual pre-sync command on disposable TOML mutations."""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]

def require(value, reason):
    if not value:
        raise RuntimeError(reason)

def main():
    original_project = (ROOT / "pyproject.toml").read_text()
    original_lock = (ROOT / "uv.lock").read_text()
    require(original_project.count("require-build-hashes = true") == 1, "hash flag fixture")
    project_missing = "\n".join(x for x in original_project.splitlines() if "editables==0.6" not in x) + "\n"
    lock_missing = "\n".join(x for x in original_lock.splitlines() if not ('name = "editables"' in x and 'specifier = "==0.6"' in x)) + "\n"
    require(project_missing != original_project and lock_missing != original_lock, "non-vacuity")
    cases = [
        ("valid", original_project, original_lock, None),
        ("hash flag", original_project.replace("require-build-hashes = true", "require-build-hashes = false"), original_lock, "build hashes required"),
        ("dynamic pin", project_missing, original_lock, "build closure"),
        ("lock pin", original_project, lock_missing, "lock constraints"),
    ]
    with tempfile.TemporaryDirectory(prefix="agentops-build-preflight-") as tmp:
        for i,(name,project,lock,reason) in enumerate(cases):
            root=pathlib.Path(tmp)/str(i)
            sub=root/"verification/build-toolchain";sub.mkdir(parents=True)
            shutil.copyfile(ROOT/"verification/build-toolchain/check.py",sub/"check.py")
            (root/"pyproject.toml").write_text(project)
            (root/"uv.lock").write_text(lock)
            options=["-O"] if sys.flags.optimize else ["-B"]
            result=subprocess.run([sys.executable,*options,str(sub/"check.py"),"--uv-binary"],cwd=root,
                env={"PATH":os.environ.get("PATH",""),"SystemRoot":os.environ.get("SystemRoot",""),"WINDIR":os.environ.get("WINDIR","")},
                capture_output=True,text=True,timeout=30)
            if reason is None:
                require(result.returncode==0 and "Build manifest and lock pins verified before sync." in result.stdout,name)
            else:
                require(result.returncode!=0 and f"ValueError: {reason}" in result.stderr and "executable digest verified" not in result.stdout,name)
    print("Actual pre-sync CLI: 1 positive, 3 reason-specific negatives before binary or build execution.")
if __name__=="__main__":
    main()

