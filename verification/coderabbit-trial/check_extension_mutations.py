"""Run synthetic negative controls against isolated copies of the scorer."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
MUTATIONS = (
    ("double-count-cross-head", "len(root_sets[r])",
     "a['valid_root_occurrences']", "test_cross_head_model"),
    ("ignore-stale-head", "if any(row[r]['head']!=head for r in agg):",
     "if False:", "test_cross_head_model"),
    ("count-risk-as-valid", "if f['verdict']=='valid':",
     "if f['verdict'] in {'valid','risk'}:", "test_residual_risk_and_aggregate_privacy"),
    ("ignore-unpaired-cap", "require(len(prs)<=10,'maximum 10 PRs including unpaired')",
     "require(True,'maximum 10 PRs including unpaired')", "test_pr_cap_includes_unpaired"),
    ("infer-same-scope", "p['scope_comparison']=='verified_same'",
     "p['scope_comparison'] in {'verified_same','incremental'}", "test_cross_head_model"),
)


def main():
    source = (ROOT / "score.py").read_text(encoding="utf-8")
    for name, old, new, test in MUTATIONS:
        if source.count(old) != 1:
            raise RuntimeError("mutation target changed: " + name)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for file in ("test_score.py", "test_extension.py"):
                shutil.copyfile(ROOT / file, folder / file)
            (folder / "score.py").write_text(source.replace(old, new), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "test_extension.ExtensionTests." + test],
                cwd=folder, capture_output=True, text=True, check=False,
            )
            output = result.stdout + result.stderr
            # A failed oracle assertion, not syntax/import errors or crashes.
            if (result.returncode != 1 or "AssertionError" not in output
                    or "FAILED (" not in output or "ERROR:" in output):
                raise RuntimeError("mutant survived or failed unexpectedly: " + name)
            print("REJECTED", name)
    print(f"PASS {len(MUTATIONS)}/{len(MUTATIONS)} negative-control mutants")


if __name__ == "__main__":
    main()
