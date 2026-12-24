"""Mutation checks for the isolated synthetic model; no repository or network access."""
from itertools import product
import json
import os
from pathlib import Path
from subprocess import DEVNULL, run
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
def child_environment(platform, parent):
    # The child needs no inherited application or user environment. Windows
    # needs its system directory for executable/side-by-side assembly loading.
    if platform == "nt":
        root = parent.get("SYSTEMROOT")
        if not isinstance(root, str) or not root:
            raise RuntimeError("Windows SYSTEMROOT is unavailable")
        return {"SYSTEMROOT": root}
    return {}


def isolated_run(path, folder, parent=None):
    if parent is None:
        parent = os.environ
    return run(
        [sys.executable, "-I", "-S", "-B", str(path)],
        cwd=folder,
        env=child_environment(os.name, parent),
        stdin=DEVNULL,
        shell=False,
        capture_output=True,
        text=True,
        timeout=10,
    )


def verify_isolation(folder):
    # Exhaustive environment-projection oracle, independent of child_environment:
    # POSIX has an empty intersection; Windows retains only its required key.
    symbols = ("SYSTEMROOT", "SYNTHETIC_USER_SETTING", "PYTHONPATH", "SYNTHETIC_TOKEN")
    cases = 0
    for platform, bits in product(("posix", "nt"), product((0, 1), repeat=len(symbols))):
        parent = {key: "fixture-value" for key, include in zip(symbols, bits) if include}
        expected_keys = set(parent) & ({"SYSTEMROOT"} if platform == "nt" else set())
        try:
            actual = child_environment(platform, parent)
        except RuntimeError:
            if platform != "nt" or "SYSTEMROOT" in parent:
                raise
        else:
            if platform == "nt" and "SYSTEMROOT" not in parent:
                raise RuntimeError("accepted missing SYSTEMROOT")
            if set(actual) != expected_keys or any(actual[k] != parent[k] for k in expected_keys):
                raise RuntimeError("environment projection mismatch")
        cases += 1

    probe = Path(folder) / "isolation_probe.py"
    probe.write_text(
        "import json, os, sys\n"
        "print(json.dumps([bool(sys.flags.isolated), bool(sys.flags.no_site), "
        "bool(sys.dont_write_bytecode), 'SYNTHETIC_TOKEN' in os.environ, "
        "bool(sys.stdin.read()), os.path.realpath(os.getcwd()) == "
        "os.path.realpath(os.path.dirname(__file__))]))\n",
        encoding="utf-8",
    )
    environment = {**child_environment(os.name, os.environ), "SYNTHETIC_TOKEN": "fixture-value"}
    expected = [True, True, True, False, False, True]
    result = isolated_run(probe, folder, environment)
    if result.returncode != 0 or json.loads(result.stdout) != expected:
        raise RuntimeError("native isolation probe did not satisfy the contract")

    # One harmless negative witness per material guard. The probe never reads
    # or prints a real secret; the only injected environment value is synthetic.
    projected = child_environment(os.name, environment)
    negatives = (
        (["-S", "-B"], projected, folder, "", 0),
        (["-I", "-B"], projected, folder, "", 1),
        (["-I", "-S"], projected, folder, "", 2),
        (["-I", "-S", "-B"], {**projected, "SYNTHETIC_TOKEN": "fixture-value"}, folder, "", 3),
        (["-I", "-S", "-B"], projected, folder, "fixture", 4),
        (["-I", "-S", "-B"], projected, str(Path(folder).parent), "", 5),
    )
    for flags, env, cwd, payload, index in negatives:
        # Only execute the known-answer, inert probe with synthetic input.
        negative = run(
            [sys.executable, *flags, str(probe)],
            cwd=cwd, env=env, input=payload, shell=False,
            capture_output=True, text=True, timeout=10,
        )
        if negative.returncode != 0:
            raise RuntimeError("negative isolation control crashed")
        observed = json.loads(negative.stdout)
        if observed[index] == expected[index]:
            raise RuntimeError(f"negative guard {index} was not detected")
    print(f"{cases} environment projection states, 1 native isolation witness, 6 negative controls")


with TemporaryDirectory() as folder:
    verify_isolation(folder)
    for name, (old, new, signal) in cases.items():
        if source.count(old) != 1:
            raise RuntimeError(f"{name}: mutation source drift")
        path = Path(folder) / (name + ".py")
        path.write_text(source.replace(old, new), encoding="utf-8")
        result = isolated_run(path, folder)
        if result.returncode == 0 or "RuntimeError:" not in result.stderr or signal not in result.stderr:
            raise RuntimeError(f"{name}: survived or unrelated failure")
        print(name, "REJECTED by intended counterexample")
print(f"{len(cases)}/{len(cases)} mutations rejected")
