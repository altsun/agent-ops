"""Exact-source finite child-environment and Git selection verification."""
import hashlib
import inspect
import itertools
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "scripts" / "build_deepseek_review_benchmark.py"
SHA = "8acf41578fa6ae211124de44dcad90bcbb5772a24abfe913221caa85d8f94c72"
def need(x, msg):
    if not x:
        raise AssertionError(msg)
def bind(path, digest):
    need(path.resolve(strict=True) == SOURCE.resolve(strict=True), "source path")
    need(hashlib.sha256(path.read_bytes()).hexdigest() == digest, "source bytes")
bind(SOURCE, SHA)
sys.path.insert(0, str(ROOT / "scripts"))
import build_deepseek_review_benchmark as b
bind(Path(b.__file__), SHA)

FIXED = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_ATTR_NOSYSTEM": "1",
         "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "", "GIT_TERMINAL_PROMPT": "0"}
VALUES = {"SYSTEMROOT": r"C:\Windows", "WINDIR": r"C:\untrusted-windir",
          "PATH": "sentinel-path", "GIT_CONFIG_GLOBAL": "sentinel-config",
          "GIT_OBJECT_DIRECTORY": "sentinel-objects", "GIT_ALLOW_PROTOCOL": "sentinel-protocol",
          "MANA_SYNTHETIC_SECRET": "synthetic-only", "HOME": "sentinel-home",
          "HTTP_PROXY": "sentinel-proxy", "PYTHONPATH": "sentinel-python"}

def env_worlds(candidate):
    keys = tuple(VALUES)
    accepted = refused = 0
    for windows, bits, explicit in itertools.product(
            (False, True), itertools.product((False, True), repeat=len(keys)), (False, True)):
        source = {k: VALUES[k] for k, present in zip(keys, bits, strict=True) if present}
        exe = r"C:\Git\cmd\git.exe" if windows else "/opt/git/bin/git"
        objects = (r"C:\object-dir" if windows else "/object-dir") if explicit else None
        expected = bool("SYSTEMROOT" in source or not windows)
        try:
            env = candidate(source, exe, windows, objects)
        except b.PilotError:
            need(not expected, "valid bootstrap refused")
            refused += 1
        else:
            need(expected, "missing Windows system root admitted")
            oracle = {**FIXED, "GIT_CONFIG_GLOBAL": "NUL" if windows else "/dev/null"}
            if windows:
                oracle.update(SYSTEMROOT=r"C:\Windows", WINDIR=r"C:\Windows",
                              PATH=r"C:\Git\cmd;C:\Windows\System32")
            else:
                oracle["PATH"] = "/opt/git/bin:/usr/bin:/bin"
            if explicit:
                oracle["GIT_OBJECT_DIRECTORY"] = objects
            need(env == oracle, "environment differs")
            accepted += 1
    need((accepted, refused) == (3072, 1024), "nonvacuity")
    return {"accepted": accepted, "refused": refused}

def invalid_controls(candidate):
    items = [
        ({}, "git", False, None),
        ({"SYSTEMROOT": "relative"}, r"C:\Git\git.exe", True, None),
        ({"SYSTEMROOT": r"\\server\Windows"}, r"C:\Git\git.exe", True, None),
        ({}, "/usr/bin/git", False, "relative"),
        ({"SYSTEMROOT": r"C:\Windows"}, r"C:\Git\git.exe", True, "relative"),
        ({"SYSTEMROOT": r"C:\Windows"}, r"\\server\Git\git.exe", True, None),
        ({"SYSTEMROOT": r"C:\Windows"}, r"C:\Git\git.exe", True, r"\\server\objects"),
        ({}, "/tmp/synthetic:relative/git", False, None),
        ({"SYSTEMROOT": r"C:\Windows"}, r"C:\Git;relative\git.exe", True, None),
        ({"SYSTEMROOT": r"C:\Windows;relative"}, r"C:\Git\git.exe", True, None),
    ]
    for source, exe, windows, objects in items:
        try:
            candidate(source, exe, windows, objects)
        except b.PilotError:
            continue
        raise AssertionError("invalid environment accepted")
    return len(items)

def selection_controls(candidate):
    # File candidates are synthetic inert bytes, never executed.
    name = "git.exe" if os.name == "nt" else "git"
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        here = root / "cwd"; here.mkdir()
        first = root / "first"; first.mkdir()
        second = root / "second"; second.mkdir()
        for directory in (here, first, second):
            f = directory / name; f.write_bytes(b"synthetic-inert"); f.chmod(0o755)
        prev = Path.cwd(); os.chdir(here)
        try:
            need(candidate({"PATH": os.pathsep.join((".", str(second), str(first)))})
                 == (second / name).resolve(), "explicit PATH order/cwd")
            for field in ("", ".", os.pathsep.join((".", "relative"))):
                try:
                    candidate({"PATH": field})
                except b.PilotError:
                    continue
                raise AssertionError("implicit current/relative PATH admitted")
            need(candidate({"PATH": str(first)}) == (first / name).resolve(), "explicit path refused")
            # Model a symlink/junction resolution into an actual legal
            # delimiter-containing directory without executing the inert file.
            delimiter_dir = root / ("linked" + os.pathsep + "relative")
            delimiter_dir.mkdir()
            target = delimiter_dir / name
            target.write_bytes(b"synthetic-inert")
            target.chmod(0o755)
            target = target.resolve()
            original_resolve = Path.resolve
            def resolve(self, *args, **kw):
                return target if self == first / name else original_resolve(self, *args, **kw)
            with patch.object(Path, "resolve", resolve):
                try:
                    candidate({"PATH": str(first)})
                except b.PilotError:
                    pass
                else:
                    raise AssertionError("resolved delimiter path admitted")
        finally:
            os.chdir(prev)
    return 6

def actual_boundary(candidate):
    calls = []
    with tempfile.TemporaryDirectory() as td:
        root = Path(td).resolve()
        exe = root / ("git.exe" if os.name == "nt" else "git")
        env = {"MANA_SYNTHETIC_SECRET": "synthetic-only", "GIT_ALLOW_PROTOCOL": "bad",
               "PATH": "synthetic-only"}
        if os.name == "nt":
            env["SYSTEMROOT"] = r"C:\Windows"
        def capture(argv, child_env, cap):
            calls.append((argv, child_env, cap))
            return b"synthetic"
        with patch.dict(os.environ, env, clear=True), patch.dict(candidate.__globals__,
                {"git_executable": lambda src: exe, "bounded_command": capture}):
            need(candidate(root, "cat-file", "-t", "0"*40, max_bytes=20, object_directory=root)
                 == b"synthetic", "result passthrough")
        need(len(calls)==1, "launch denominator")
        argv, child_env, cap = calls[0]
        need(argv == [str(exe),"--no-replace-objects","--literal-pathspecs","-c",
                      f"core.attributesFile={os.devnull}","-C",str(root),"cat-file","-t","0"*40],
             "absolute selection or Git constraints changed")
        need("MANA_SYNTHETIC_SECRET" not in child_env and child_env["GIT_ALLOW_PROTOCOL"]==""
             and child_env["GIT_OBJECT_DIRECTORY"]==str(root) and cap==20,"child boundary")
    return 1

def mutant(function, old, new):
    source=inspect.getsource(function);need(source.count(old)==1,"mutation anchor")
    scope=dict(b.__dict__);exec(compile(source.replace(old,new),"<synthetic mutation>","exec"),scope)
    return scope[function.__name__]

def mutations():
    cases=[
        (b.git_environment,'return env','return {**env, **source}',env_worlds),
        (b.git_environment,'GIT_NO_LAZY_FETCH="1"','GIT_NO_LAZY_FETCH="0"',env_worlds),
        (b.git_environment,'env["GIT_OBJECT_DIRECTORY"] = str(objects)','env["GIT_OBJECT_DIRECTORY"] = source.get("GIT_OBJECT_DIRECTORY", "")',env_worlds),
        (b.git_environment,'require(system_root.is_absolute() and not system_root.anchor.startswith("\\\\\\\\"),','require(True,',invalid_controls),
        (b.git_executable,'if not directory.is_absolute() or (windows and directory.anchor.startswith("\\\\\\\\")):','if False:',selection_controls),
        (b.git_environment, 'require(separator not in str(path.parent), "Git executable parent contains PATH separator")', "pass", invalid_controls),
        (b.git_environment, 'require(separator not in str(system_root), "Windows system root contains PATH separator")', "pass", invalid_controls),
        (b.git_executable, "and os.pathsep not in str(candidate.parent)", "and True", selection_controls),
        (b.git,'[str(executable), "--no-replace-objects"','["git", "--no-replace-objects"',actual_boundary),
    ]
    rejected=0
    for f,old,new,check in cases:
        modified=mutant(f,old,new)
        try:
            check(modified)
        except AssertionError:
            rejected+=1
        else:
            raise AssertionError("mutation survived")
    need(rejected==len(cases),"mutation denominator")
    return rejected

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as td:
        wrong=Path(td)/SOURCE.name;wrong.write_bytes(SOURCE.read_bytes())
        for path,digest in ((wrong,SHA),(SOURCE,"0"*64)):
            try:bind(path,digest)
            except AssertionError:continue
            raise SystemExit("source negative survived")
    print("env worlds",env_worlds(b.git_environment))
    print("invalid controls",invalid_controls(b.git_environment))
    print("selection controls",selection_controls(b.git_executable))
    print("boundary controls",actual_boundary(b.git))
    print("mutants rejected",mutations())
