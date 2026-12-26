"""Isolated mutation controls for the new action pin verifier."""
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
FILES = ("package.json", "package-lock.json", ".github/dependabot.yml",
         ".github/workflows/ci.yml", "verification/node-types/check.mjs")
NODE = pathlib.Path(sys.argv[1]).resolve(strict=True)
def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def run(variant=None):
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        for name in FILES:
            p = root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, p)
        script = root / FILES[-1]
        if variant:
            old, new = variant
            content = script.read_text()
            require(content.count(old) == 1, "mutation not uniquely targeted")
            script.write_text(content.replace(old, new))
        env = {}
        if sys.platform == "win32":
            import os
            env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        return subprocess.run([str(NODE), str(script)], cwd=root, env=env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=65, check=False)

baseline = run()
require(baseline.returncode == 0 and b"18 other-action pin cases accepted and 3984 rejected" in baseline.stdout,
        "baseline failed")
mutants = [
    ("count", "assert.equal(lines.length, count, action + ' step count');", "void count;"),
    ("syntax", "assert.match(line.slice(prefix.length), /^[a-f0-9]{40} # v7\\.(?:0|[1-9]\\d*)\\.(?:0|[1-9]\\d*)$/, action + ' requires full stable release pin');",
     "void line;"),
    ("agreement", "assert.equal(line, lines[0], action + ' pins and release labels must agree');", "void line;"),
]
for name, old, new in mutants:
    result = run((old, new))
    require(result.returncode != 0 and b"otherActionPinModel" in result.stderr
            and b"Missing expected exception" in result.stderr,
            "mutant survived or failed for unrelated reason: " + name)
print("3/3 action pin verifier mutations rejected by intended model counterexample")
