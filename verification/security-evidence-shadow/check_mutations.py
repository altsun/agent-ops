"""Mutation checks for the isolated synthetic model; no repository or network access."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory
import sys

source = Path(__file__).with_name("check.py").read_text()
cases = {
    "wrong_revision": ("and r.revision == head", "and True", "wrong_revision"),
    "stale": ("and r.fresh is True", "and True", "stale"),
    "unbound": ("and r.independently_bound is True", "and True", "unbound"),
    "incomplete": ("and r.complete is True", "and True", "incomplete"),
    "duplicate_scope": ("if any(len(g) != 1 for g in groups.values()):",
                        "if any(len(g) == 0 for g in groups.values()):", "duplicate_scope"),
    "duplicate_evidence": ("if len(set(identifiers)) != len(identifiers):",
                           "if False:", "duplicate_evidence_id"),
    "missing_digest": ("and isinstance(r.evidence_id, str) and HEX.fullmatch(r.evidence_id) is not None",
                       "and isinstance(r.evidence_id, str)", "missing_digest"),
    "missing_scope": ("if any(len(g) != 1 for g in groups.values()):",
                      "if False:", "State.MISSING"),
    "hide_findings": ("has_finding |= r.state == State.FINDING", "has_finding |= False", "State.FINDING"),
}
with TemporaryDirectory() as folder:
    for name, (old, new, signal) in cases.items():
        if source.count(old) != 1:
            raise RuntimeError(f"{name}: mutation source drift")
        path = Path(folder) / (name + ".py")
        path.write_text(source.replace(old, new))
        result = run([sys.executable, str(path)], capture_output=True, text=True, timeout=10)
        if result.returncode == 0 or "RuntimeError:" not in result.stderr or signal not in result.stderr:
            raise RuntimeError(f"{name}: survived or unrelated failure: {result.stderr[-500:]}")
        print(name, "REJECTED by intended counterexample")
print(f"{len(cases)}/{len(cases)} mutations rejected")
