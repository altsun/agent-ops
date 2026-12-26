"""Source-path admission for native role mutation oracle.
Run python -I -B verification/codex-plugin-otel/check_role_source_identity.py
and repeat with -O. Synthetic copies only; no production or user data.
"""
import ast
import hashlib
import itertools
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
REL = pathlib.Path("verification/codex-plugin-otel/check_native_role_path.py")
MAPPING = REL.with_name("check_native_mapping.py")
SOURCE = pathlib.Path("src/agentops/otlp_preview.py")
INIT = SOURCE.with_name("__init__.py")
CANDIDATE = "52d3db25daadba4f936027659aee6fe858b6846328b298a3681b9f07aa68f8dd"
BASELINE = "7f304a56c642fecee719517f986d3fa8c75c5a37f051bc90a6dc0d25096790f3"
IDENTITY_ERROR = "native role-path verification source identity mismatch"
MODE_ERROR = "native role-path verification requires assertions enabled"
PASS = "PASS 288 bounded cases;"

def require(condition, reason):
    if not condition:
        raise RuntimeError(reason)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def bytes_lf(path):
    return path.read_bytes().replace(b"\r\n", b"\n")

candidate = bytes_lf(ROOT / REL)
require(sha(candidate) == CANDIDATE, "exact candidate source")
# Remove only the new admission guard and restore the prior path assignment.
text = candidate.decode("utf-8")
tree = ast.parse(text)
main = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main")
idx = next(i for i, n in enumerate(main.body) if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]) == "path")
require(isinstance(main.body[idx + 1], ast.Try) and isinstance(main.body[idx + 2], ast.If), "guard shape")
lines = text.splitlines(keepends=True)
first, end = main.body[idx].lineno - 1, main.body[idx + 2].end_lineno
pathline = lines[first]
del lines[first:end]
marker = '    source = path.read_text(encoding="utf-8")\n'
mutant = "".join(lines)
require(mutant.count(marker) == 1, "single mutation target")
mutant = mutant.replace(marker, pathline + marker, 1).encode()
require(sha(mutant) == BASELINE, "prior source mutation identity")

def run_case(root, source_root, optimize):
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR")
           if os.name == "nt" and k in os.environ}
    env["PYTHONPATH"] = str(source_root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-B", *(["-O"] if optimize else []), str(root / REL)],
        cwd=root, env=env, capture_output=True, text=True, encoding="utf-8", timeout=45,
        check=False,
    )

def label(result):
    if result.returncode == 0 and any(line.startswith(PASS) for line in result.stdout.splitlines()) and not result.stderr.strip():
        return "accept"
    if result.returncode != 0 and not result.stdout.strip() and result.stderr.strip() == IDENTITY_ERROR:
        return "identity-refusal"
    if result.returncode != 0 and not result.stdout.strip() and result.stderr.strip() == MODE_ERROR:
        return "mode-refusal"
    raise RuntimeError("unexpected verifier outcome: " + str(result.returncode) + " " + result.stderr[:200])

with tempfile.TemporaryDirectory(prefix="role-identity-fixture-") as tmp:
    base = pathlib.Path(tmp)
    own = base / "own"
    other = base / "alternate"
    for root in (own, other):
        for rel in (SOURCE, INIT):
            dest = root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(bytes_lf(ROOT / rel))
    (own / REL).parent.mkdir(parents=True)
    (own / MAPPING).write_bytes(bytes_lf(ROOT / MAPPING))
    records = []
    for variant, same, opt in itertools.product(("candidate", "baseline-mutant"), (False, True), (False, True)):
        (own / REL).write_bytes(candidate if variant == "candidate" else mutant)
        result = label(run_case(own, own if same else other, opt))
        expected = "mode-refusal" if opt else "identity-refusal" if variant == "candidate" and not same else "accept"
        require(result == expected, (variant, same, opt, result, expected))
        records.append({"variant": variant, "same_source": same, "optimized_child": opt, "outcome": result})
    require(len(records) == 8, "nonvacuity")
    symlink = "not-run-windows"
    if os.name != "nt":
        (own / REL).write_bytes(candidate)
        (own / SOURCE).unlink()
        (own / SOURCE).symlink_to(other / SOURCE)
        require(label(run_case(own, own, False)) == "identity-refusal", "symlink containment")
        symlink = "refused"
print(json.dumps({"cases": records, "baseline_mutant_removed_guard": True,
                  "symlink": symlink, "platform": os.name, "python": sys.version.split()[0],
                  "limits": "Exact local source path binding before oracle/mutation; not immutable source bytes after import, interpreter provenance, or untrusted module execution sandbox."}, sort_keys=True))
