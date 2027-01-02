"""Local synthetic timing only; never records argv, paths, process output or credentials."""
import importlib
import json
import subprocess
import sys
from pathlib import Path
from time import perf_counter


def main():
    name = sys.argv[1]
    if len(sys.argv) != 2 or name not in ("check", "check_guarded", "check_durable"):
        raise SystemExit(2)
    # CWD is the independently verified clean source checkout; target is fixed.
    proof = Path.cwd() / "verification" / "git-cleanup"
    sys.path.insert(0, str(proof))
    sys.argv = [name + ".py"]
    import check
    real_run = subprocess.run
    real_fixture = check.fixture
    inside = 0
    fixture_count = 0
    fixture_seconds = 0.0
    totals = {"fixture_git": [0, 0.0], "other_git": [0, 0.0], "other_child": [0, 0.0]}

    def run(*args, **kwargs):
        command = args[0] if args else kwargs.get("args")
        is_git = isinstance(command, (list, tuple)) and bool(command) and command[0] == "git"
        key = ("fixture_git" if inside else "other_git") if is_git else "other_child"
        started = perf_counter()
        try:
            return real_run(*args, **kwargs)
        finally:
            totals[key][0] += 1
            totals[key][1] += perf_counter() - started

    def fixture(*args, **kwargs):
        nonlocal inside, fixture_count, fixture_seconds
        outer = inside == 0
        inside += 1
        started = perf_counter()
        try:
            return real_fixture(*args, **kwargs)
        finally:
            inside -= 1
            if outer:
                fixture_count += 1
                fixture_seconds += perf_counter() - started

    subprocess.run = run
    check.fixture = fixture
    start = perf_counter()
    try:
        target = check if name == "check" else importlib.import_module(name)
        target.main()
    finally:
        subprocess.run = real_run
        check.fixture = real_fixture
        print("TIMING " + json.dumps({
            "label": name, "wall_seconds": round(perf_counter() - start, 3),
            "fixture_count": fixture_count, "fixture_seconds": round(fixture_seconds, 3),
            "process_aggregates": {k: {"count": v[0], "seconds": round(v[1], 3)} for k,v in totals.items()},
        }, sort_keys=True))

if __name__ == "__main__":
    main()