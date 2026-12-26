"""Bounded offline witness for the Stage 4B private short temp path."""
import argparse
import ast
import hashlib
import json
import os
import runpy
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BASE_SHA = "467ae4ab5884aa43f5e1e817951e68173ff1f7c9d379153a4c659ac92976a8f4"
APP = Path(__file__).resolve().parents[2] / "scripts/stage4b_load_probe.py"
TEMP_KEYS = ("TMPDIR", "TMP", "TEMP")
HEAD = "d" * 40
CHILD = """
import json, os, tempfile
from pathlib import Path
with tempfile.TemporaryDirectory(prefix='ds-stage4b-') as tmp:
    sockdir = Path(tmp) / 'sock'
    sockdir.mkdir(mode=0o700)
    path = sockdir / '.s.PGSQL.54321'
    # Inspect the real generated fixture path; no socket or database is opened.
    print(json.dumps({'bytes': len(os.fsencode(path))}))
"""


def require(ok, why):
    if not ok:
        raise ValueError(why)


def oracle(env, repo, out, temp):
    require(all(env[k] == str(temp) for k in TEMP_KEYS), "temp projection")
    require(env["HOME"] == str(out / "probe-home"), "home projection")
    require(env["STAGE4B_PROBE_OUTPUT"] == str(out), "output projection")
    require(env["PYTHONPATH"] == os.pathsep.join((str(repo / "tests"), str(repo / "src"))),
            "python path")
    require("UNRELATED_SYNTHETIC" not in env, "ambient marker")
    require(temp.parent == Path("/tmp") and out not in temp.parents, "temp scope")


def deny(env, repo, out, temp):
    try:
        oracle(env, repo, out, temp)
    except (ValueError, KeyError):
        return
    raise RuntimeError("negative accepted")


def observe(env, repo):
    result = subprocess.run([sys.executable, "-I", "-B", "-c", CHILD], env=env,
                            cwd=repo, check=False, capture_output=True, text=True, timeout=10)
    require(result.returncode == 0, f"synthetic child failed: {result.stderr}")
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path, required=True)
    args = parser.parse_args()
    require(os.name == "posix", "POSIX only")
    raw = args.baseline.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == BASE_SHA, "baseline source")
    old_text, new_text = raw.decode(), APP.read_text(encoding="utf-8")
    old_ast, new_ast = ast.parse(old_text), ast.parse(new_text)
    old_defs = {n.name: n for n in old_ast.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    new_defs = {n.name: n for n in new_ast.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    require(old_defs.keys() == new_defs.keys(), "definition inventory")
    changed = {name for name in old_defs
               if ast.get_source_segment(old_text, old_defs[name])
               != ast.get_source_segment(new_text, new_defs[name])}
    require(changed == {"build_probe_env", "main"}, "unexpected definition delta")
    old = runpy.run_path(str(args.baseline), run_name="<run_path>")
    new = runpy.run_path(str(APP), run_name="<run_path>")
    source = {"PATH": os.defpath, "TMPDIR": "/ambient/not-used",
              "UNRELATED_SYNTHETIC": "unrelated"}
    worlds, controls = 0, 0
    for length in range(1, 257):
        out = Path("/synthetic") / ("x" * length)
        repo = Path("/synthetic/repo")
        temp = Path("/tmp/ao4b-fixture")
        env = new["build_probe_env"](source, repo, out, temp, 10001, 2)
        oracle(env, repo, out, temp)
        worlds += 1
        for key in TEMP_KEYS:
            deny({**env, key: str(out / "probe-tmp")}, repo, out, temp)
            controls += 1
        deny({**env, "UNRELATED_SYNTHETIC": "fixture"}, repo, out, temp)
        controls += 1

    with tempfile.TemporaryDirectory(prefix="ao4b-check-", dir="/tmp") as scratch:
        root = Path(scratch)
        repo = root / "repo"
        repo.mkdir()
        old_out = root / ("out-old-" + "x" * 120)
        old_out.mkdir()
        (old_out / "probe-tmp").mkdir()
        (old_out / "probe-home").mkdir()
        old_env = old["build_probe_env"](source, repo, old_out, 10001, 2)
        baseline = observe(old_env, repo)
        require(baseline["bytes"] > 108,
                "baseline negative not observed")
        good = []
        seen = []
        for fail in (False, True):
            out = root / ("out-new-" + str(fail) + "-" + "x" * 120)

            def launch(command, **kw):
                temp = Path(kw["env"]["TMPDIR"])
                oracle(kw["env"], repo, out, temp)
                require(stat.S_IMODE(temp.stat().st_mode) == 0o700, "private mode")
                seen.append(temp)
                if fail:
                    raise OSError("synthetic spawn failure")
                got = observe(kw["env"], repo)
                require(got["bytes"] < 104, "short socket")
                good.append(got)
                (out / "junit.xml").write_text(
                    "<testsuite tests='1' failures='0' errors='0' skipped='0'><testcase name='test_stage4b_probe' time='0'/></testsuite>"
                )
                (out / "metrics.json").write_text('{"complete":true}')
                return SimpleNamespace(stdout=iter(["synthetic\n"]), wait=lambda: 0)

            fn = new["main"]
            with patch.dict(fn.__globals__, {
                "preflight": lambda *_: HEAD,
                "subprocess": SimpleNamespace(Popen=launch, PIPE=-1, STDOUT=-2),
                "platform": SimpleNamespace(platform=lambda: "synthetic"),
            }):
                with patch.dict(os.environ, source, clear=True), patch.object(
                    sys, "argv", ["probe", "--repo", str(repo), "--expected-head", HEAD,
                                  "--output", str(out), "--events", "10001", "--samples",
                                  "2", "--probe-only"]
                ):
                    if fail:
                        try:
                            fn()
                        except OSError as exc:
                            require(str(exc) == "synthetic spawn failure", "unexpected failure")
                        else:
                            raise RuntimeError("failure ignored")
                    else:
                        require(fn() == 0, "main success")
                        receipt = json.loads((out / "run.json").read_text())
                        require(receipt["verified"] is True and receipt["junit_error"] is None,
                                "main receipt")
            require(not seen[-1].exists(), "temp left behind")
        require(len(seen) == 2 and seen[0] != seen[1] and len(good) == 1, "non-vacuity")

    require(worlds == 256 and controls == 1024, "model denominator")
    print(json.dumps({"worlds": worlds, "negative_controls": controls,
                      "baseline_path_bytes": baseline["bytes"], "candidate_path_bytes": good[0]["bytes"],
                      "normal_cleanup": True, "failed_spawn_cleanup": True}, sort_keys=True))


if __name__ == "__main__":
    main()
