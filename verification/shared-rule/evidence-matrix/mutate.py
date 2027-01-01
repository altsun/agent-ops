"""Require a particular assertion failure for each actual matrix source edit."""

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHANGES = [
    ("complete", 'self.reasons else "PASS"', 'self.reasons else "HOLD"'),
    ("expired", "r.valid_until < NOW:", "r.valid_until < NOW - 1:"),
    ("current-q", "elif value != P:", "elif False:"),
    ("lock-only", '"UNVERIFIABLE", {"policy:no-runtime"}', '"OBSERVED", set()'),
    ("survivor", "if ref not in fixed:", "if False:"),
    ("early", "value != TARGET.expected[i]:", "value not in TARGET.expected:"),
    ("not-run", '"UNVERIFIABLE", {"behavior:NOT RUN"}', '"SUPPORTED", set()'),
    ("old-review", "review.build != TARGET", "review.build.base != TARGET.base"),
    ("over-clear", "fixed.add(old.ref)", "fixed.update(failed)"),
]


def main():
    model = (HERE / "matrix.py").read_text(encoding="utf-8")
    flags = "-ISB" if __debug__ else "-ISBO"
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Path(tmp) / "example"
        sandbox.mkdir()
        for f in ("verify.py", "labels.json", "../contributor-hold-handoff/check.py"):
            target = sandbox / f
            target.parent.mkdir(exist_ok=True)
            target.write_bytes((HERE / f).read_bytes())
        for name, old, new in CHANGES:
            if model.count(old) != 1:
                raise ValueError(f"bad mutation site for {name}")
            (sandbox / "matrix.py").write_text(model.replace(old, new), encoding="utf-8")
            child = subprocess.run(
                [sys.executable, flags, "verify.py"],
                cwd=sandbox,
                check=False,
                capture_output=True,
                text=True,
                timeout=15,
            )
            detail = f"('fixture mismatch', ['{name}'])"
            counts = "FP 0/7 FN 1/1" if name == "complete" else "FP 1/7 FN 0/1"
            if name == "over-clear":
                detail = "((), ('failed:f-late',))"
                counts = "FP 0/7 FN 0/1"
            if (
                child.returncode != 1
                or counts not in child.stdout.splitlines()
                or child.stderr.splitlines()[-1:] != ["AssertionError: " + detail]
            ):
                raise AssertionError(f"{name} survived or failed for another reason")
            print("rejected", name, counts, detail)


if __name__ == "__main__":
    main()
