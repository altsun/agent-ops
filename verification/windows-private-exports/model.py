"""Bounded exhaustive policy and publication model. Not a Win32 execution."""
from __future__ import annotations

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")

import ast
import itertools
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from functools import partial
from pathlib import Path
from types import SimpleNamespace
from typing import BinaryIO

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from agentops.windows_private_export import (  # noqa: E402
    ADMIN,
    FULL,
    PROTECTED,
    SYSTEM,
    check_path,
    directory_policy,
    file_policy,
)

USER = 'S-1-5-21-100-200-300-1001'
OTHER = 'S-1-5-21-100-200-300-1002'
WORLD = 'S-1-1-0'
# Independent bit-by-bit reference, rather than importing implementation mask.
MUTATION_RIGHTS = {0x10, 0x40, 0x100, 0x10000, 0x40000, 0x80000,
                   0x10000000, 0x40000000, 0x02000000}
TRUSTED = {USER, ADMIN, SYSTEM,
           'S-1-5-80-956008885-3418522649-1831038044-1853292631-2271478464'}


def oracle(owner, entries, leaf):
    if owner not in TRUSTED:
        return False
    for kind, flags, mask, sid in entries:
        if kind not in [0, 1]:
            return False
        if kind != 0 or flags & 8 or sid in TRUSTED:
            continue
        if leaf and mask:
            return False
        if any(mask & right for right in MUTATION_RIGHTS):
            return False
    return True


def verify_directory(policy):
    cases = 0
    masks = [0, 1, 2, 4, 0x20, 0x80, 0x1200a9, FULL, *sorted(MUTATION_RIGHTS)]
    for owner, kind, flags, mask, sid, leaf in itertools.product(
        [USER, SYSTEM, OTHER], [0, 1, 5, 9], [0, 8, 16, 24], masks,
        [USER, SYSTEM, OTHER, WORLD], [False, True],
    ):
        entries = [(kind, flags, mask, sid)]
        assert policy(owner, entries, USER, leaf) == oracle(owner, entries, leaf)
        cases += 1
    return cases


def verify_file(policy):
    cases = 0
    good = (0, 0, FULL, USER)
    for owner, control, entries in itertools.product(
        [USER, ADMIN, OTHER], [0, PROTECTED, PROTECTED | 0x400],
        [[], [good], [good, (0, 0, 1, WORLD)], [(0, 16, FULL, USER)],
         [(1, 0, FULL, USER)], [(0, 0, FULL, OTHER)], [(0, 0, 1, USER)]],
    ):
        expected = owner == USER and bool(control & 0x1000) and entries == [good]
        assert policy(owner, control, entries, USER) == expected
        cases += 1
    return cases


def model(case, mutation=''):
    """A bounded abstract transition system, independent of filesystem execution."""
    directory, acl, reparse, links, flush, commit, collision, fault = case
    stage = directory and not reparse and (acl or mutation == 'late_acl')
    writes = stage and (acl or mutation == 'late_acl') and links == 1
    ready = writes and flush and (commit or mutation == 'eof_commit') and not fault
    publish = ready and (not collision or mutation == 'replace')
    if mutation == 'hardlink':
        writes = stage
        publish = writes and flush and commit and not fault and not collision
    return writes, publish


def verify_model(mutation=''):
    cases = 0
    for case in itertools.product([False, True], [False, True], [False, True],
                                  [1, 2], *([[False, True]] * 4)):
        directory, acl, reparse, links, flush, commit, collision, fault = case
        writes, publish = model(case, mutation)
        assert not writes or (directory and acl and not reparse and links == 1)
        assert not publish or (writes and flush and commit and not collision and not fault)
        assert publish == (directory and acl and not reparse and links == 1 and flush
                           and commit and not collision and not fault)
        cases += 1
    return cases


class SyntheticWinStage:
    def __init__(self, trace, admitted, write_fault, rename_ok, _output):
        self.trace = trace
        self.admitted = admitted
        self.write_fault = write_fault
        self.rename_ok = rename_ok

    def __enter__(self):
        self.trace.append("enter")
        if not self.admitted:
            self.trace.append("rollback-enter")
            raise OSError("admission")
        return self

    def __exit__(self, *_exc):
        self.trace.append("close")

    def write(self, _data):
        self.trace.append("write")
        if self.trace.count("write") - 1 == self.write_fault:
            raise OSError("write")

    def publish(self):
        self.trace.append("publish")
        if not self.rename_ok:
            raise OSError("publish")


def check_bridge(source):
    """Run the real management bridge against a symbolic Win32 writer."""
    parsed = ast.parse(source)
    bridge, = [node for node in parsed.body
               if isinstance(node, ast.FunctionDef) and node.name == "_event_output"]
    code = compile(ast.Module(body=[bridge], type_ignores=[]), "<event output>", "exec")
    scenarios = 0
    for admitted, writes, write_fault, finished, rename_ok in itertools.product(
        [False, True], range(4), [None, 0, 1, 2], [False, True], [False, True],
    ):
        trace = []

        scope = {"contextmanager": contextmanager, "Path": Path, "BinaryIO": BinaryIO,
                 "Iterator": Iterator, "os": SimpleNamespace(name="nt"),
                 "WindowsPrivateExport": partial(
                     SyntheticWinStage, trace, admitted, write_fault, rename_ok)}
        exec(code, scope)
        observed = None
        try:
            with scope["_event_output"](Path("synthetic.jsonl")) as stream:
                for _ in range(writes):
                    stream.write(b"SYNTHETIC")
                if not finished:
                    raise OSError("report")
        except OSError as error:
            observed = str(error)

        # Independent failure-precedence oracle: failed stages disable subsequent
        # transitions, and successful admission always requires exactly one close.
        if not admitted:
            expected = ["enter", "rollback-enter"], "admission"
        elif write_fault is not None and write_fault < writes:
            expected = ["enter", *["write"] * (write_fault + 1), "close"], "write"
        elif not finished:
            expected = ["enter", *["write"] * writes, "close"], "report"
        else:
            expected = (["enter", *["write"] * writes, "publish", "close"],
                        None if rename_ok else "publish")
        assert (trace, observed) == expected
        scenarios += 1
    return scenarios


def bridge_mutants(source):
    original = "            yield stage\n            stage.publish()"
    assert source.count(original) == 1
    for altered in (
        "            stage.publish()\n            yield stage",
        "            try:\n                yield stage\n"
        "            finally:\n                stage.publish()",
        "            yield stage",
    ):
        yield source.replace(original, altered, 1)


def rejected(callback):
    try:
        callback()
    except AssertionError:
        return
    raise AssertionError('negative control escaped')


if __name__ == '__main__':
    dirs = verify_directory(directory_policy)
    files = verify_file(file_policy)
    paths = [r'C:\private\events.jsonl', r'C:\private\a b.jsonl',
             r'\\server\share\x', r'\\?\C:\private\x', r'C:relative',
             r'C:\private\x:stream', r'C:\private\..\x', r'C:\private\NUL.jsonl',
             r'C:\private\x. ', r'C:\private\COM1', r'C:\private\LPT1.txt']
    for i, name in enumerate(paths):
        try:
            check_path(name)
        except ValueError:
            assert i >= 2, name
        else:
            assert i < 2, name
    states = verify_model()
    rejected(lambda: verify_directory(lambda _owner, _aces, _user, _leaf: True))
    rejected(lambda: verify_file(lambda o, c, a, u: file_policy(o, c | PROTECTED, a, u)))
    for mutation in ['late_acl', 'eof_commit', 'replace', 'hardlink']:
        rejected(lambda mutation=mutation: verify_model(mutation))
    bridge_source = (Path(__file__).resolve().parents[2] / 'src/agentops/management.py').read_text(
        encoding='utf-8')
    bridge_cases = check_bridge(bridge_source)
    for mutant in bridge_mutants(bridge_source):
        rejected(lambda mutant=mutant: check_bridge(mutant))
    print(f'FIXTURE_ONLY PASS: {dirs} directory policy, {files} file policy, '
          f'{len(paths)} path cases, {states} abstract states, {bridge_cases} Windows bridge '
          'traces; 9 negative controls rejected.')
