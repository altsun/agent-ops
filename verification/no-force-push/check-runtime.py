"""Check verifier admission without running hook, push or installation fixtures."""

import os
import subprocess
import sys
from pathlib import Path

DIRECTORY = Path(__file__).resolve().parent
ERROR = "verification requires Python assertions enabled"
ADMITTED = "synthetic verifier entrypoint admitted"

# The probe loads definitions only. It never runs the verifier action bodies.
PROBE = (
    "import runpy, sys; from pathlib import Path; "
    "path = Path(sys.argv[1]); sys.path.insert(0, str(path.parent)); "
    "runpy.run_path(str(path), run_name='synthetic_admission_probe'); "
    f"print({ADMITTED!r})"
)

# Independent known-answer table: only a runtime with assertions enabled
# may execute these assertion-based verifiers. All rejected entries must
# terminate with the intended diagnostic rather than an arbitrary error.
MODES = (
    ("normal", (), None, True),
    ("explicit-zero", (), "0", True),
    ("optimized", ("-O",), None, False),
    ("double-optimized", ("-OO",), None, False),
    ("optimized-env", (), "1", False),
    ("double-optimized-env", (), "2", False),
)
ENTRYPOINTS = ("check.py", "lab.py")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def model():
    """Bounded admission model with known-answer table and non-vacuity."""
    expected = {name: admitted for name, _, _, admitted in MODES}
    observed = {}
    killed = set()
    for name, flags, env, _ in MODES:
        level = len(flags[0]) - 1 if flags else int(env or "0")
        admitted = level == 0
        require(admitted == expected[name], ("admission model", name))
        observed[name] = admitted
        for mutant, result in (
            ("always-admit", True),
            ("always-reject", False),
            ("reject-level-two-only", level < 2),
        ):
            if result != expected[name]:
                killed.add(mutant)
    require(len(observed) == 6 and set(observed.values()) == {False, True},
            "unreachable admission or refusal")
    require(len(killed) == 3, ("surviving mutants", killed))
    return len(observed), len(killed)


def child_bootstrap():
    # The subprocess is an absolute Python executable and uses local fixtures.
    return {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR")
            if os.name == "nt" and key in os.environ}


def verify_entrypoints():
    count = 0
    accepted = 0
    rejected = 0
    for entrypoint in ENTRYPOINTS:
        for name, flags, optimize, admitted in MODES:
            # Avoid inherited interpreter environment affecting fixture results.
            env = child_bootstrap()
            if optimize is not None:
                env["PYTHONOPTIMIZE"] = optimize
            result = subprocess.run(
                [sys.executable, "-B", "-S", *flags, "-c", PROBE,
                 str(DIRECTORY / entrypoint)],
                env=env, capture_output=True, text=True, encoding="utf-8",
                check=False, timeout=15,
            )
            context = (entrypoint, name, result.returncode, result.stdout, result.stderr)
            if admitted:
                require(result.returncode == 0 and result.stdout.strip() == ADMITTED
                        and not result.stderr.strip(), context)
                accepted += 1
            else:
                require(result.returncode == 1 and result.stderr.strip() == ERROR
                        and not result.stdout.strip(), context)
                rejected += 1
            count += 1
    require((count, accepted, rejected) == (12, 4, 8), "incomplete runtime controls")
    return count, accepted, rejected


if __name__ == "__main__":
    states, mutants = model()
    cases, accepted, rejected = verify_entrypoints()
    print(f"PASS: {states} admission states, {mutants} rejected model mutants, "
          f"{cases} entrypoint controls ({accepted} accepted, {rejected} rejected)")
