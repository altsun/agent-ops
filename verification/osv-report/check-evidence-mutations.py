"""Each mutation must fail at its own control, never on setup."""
import subprocess
import sys
import tempfile
from pathlib import Path

here = Path(__file__).resolve().parent
source = (here / "pypi_evidence.py").read_text()
cases = [
    ("key.verify(signature, pae, ec.ECDSA(hashes.SHA256()))", "pass", "assert run(bad)"),
    ("cert.fingerprint(hashes.SHA256()).hex() == review.certificate_sha256", "True",
     "assert run(good, certificate_sha256="),
    ("sha256(raw).hexdigest() == review.bundle_sha256", "True", "assert run(good, raw="),
    ("<= 86400", "<= 86401", "assert run(good, age=86401)"),
    ("or explicit or", "or False or", "assert run(changed) == (True, True)"),
    ("require(len(revisions) == 1)", "require(len(revisions) >= 1)", "assert run(changed) == unknown"),
]
for old, new, target in cases:
    if source.count(old) != 1:
        sys.exit("Mutation anchor mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "pypi_evidence.py").write_text(source.replace(old, new))
        cmd = "import sys,runpy;sys.path[:0]=sys.argv[1:3];runpy.run_path(sys.argv[3])"
        run = subprocess.run(
            [sys.executable, "-I", "-B", "-c", cmd, tmp, str(here), str(here / "check-pypi-evidence.py")],
            capture_output=True, text=True, timeout=30,
        )
        if (run.returncode != 1 or target not in run.stderr
                or not run.stderr.rstrip().endswith("AssertionError")):
            sys.exit("Survivor or unrelated failure: " + old + run.stderr[-400:])
        print("Rejected", old)
