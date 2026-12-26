"""Known-source mutation checks only. No external input, network, or gate."""
import os
from pathlib import Path
from subprocess import DEVNULL, run
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parent
source = (root / "ghsa_sidecar.py").read_text()
cases = {
    "stale": ("or not 0 <= now - binding.retrieved_at <= MAX_AGE", "or False", "bounded oracle"),
    "raw_digest": ("or sha256(raw).hexdigest() != binding.raw_sha256", "or False", "bounded oracle"),
    "lock_identity": ("or binding.lock_sha256 != lock_digest", "or False", "bounded oracle"),
    "archive_identity": ("or binding.archive_sha256 != archive_digest", "or False", "bounded oracle"),
    "wrong_advisory": ('d.get("ghsa_id") != binding.ghsa', "False", "bounded oracle"),
    "withdrawn": ('or "withdrawn_at" not in d or d["withdrawn_at"] is not None', "or False", "bounded oracle"),
    "erase_finding": ("match, prior_finding, original_provenance_gap)", "match, False, original_provenance_gap)", "bounded oracle"),
    "erase_gap": ("match, prior_finding, original_provenance_gap)", "match, prior_finding, False)", "bounded oracle"),
}
env = {"SYSTEMROOT": os.environ["SYSTEMROOT"]} if os.name == "nt" else {}
with TemporaryDirectory() as folder:
    tmp = Path(folder)
    (tmp / "check.py").write_bytes((root / "check.py").read_bytes())
    for name, (old, new, signal) in cases.items():
        if source.count(old) != 1:
            raise RuntimeError(f"{name}: mutation drift")
        (tmp / "ghsa_sidecar.py").write_text(source.replace(old, new), encoding="utf-8")
        r = run([sys.executable, "-I", "-B", str(tmp / "check.py")],
                cwd=folder, env=env, stdin=DEVNULL, shell=False,
                capture_output=True, text=True, timeout=15)
        if r.returncode == 0 or "RuntimeError:" not in r.stderr or signal not in r.stderr:
            raise RuntimeError(f"{name}: mutation survived or unrelated failure")
        print(name, "REJECTED")
print(f"{len(cases)}/{len(cases)} mutants rejected")
