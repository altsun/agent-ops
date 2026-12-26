"""Explore finite ref-update decisions and compare the real hook with a lineage oracle."""

from __future__ import annotations

import itertools
import os
import subprocess
import tempfile
from pathlib import Path

if not __debug__:
    raise SystemExit("verification requires Python assertions enabled")

ROOT = Path(__file__).resolve().parents[2]
HOOKS = ROOT / ".githooks"
BRANCH = "refs/heads/main"
TAG = "refs/tags/keep"
OTHER = "refs/notes/check"
ZERO = "0" * 40


def git(repo: Path, *args: str, input_text: str = "", check: bool = True):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", LC_ALL="C")
    return subprocess.run(
        ["git", "-C", str(repo), *args], input=input_text, capture_output=True,
        text=True, encoding="utf-8", env=env, check=check, timeout=30,
    )


def lineage(graph, start):
    """Oracle: enumerate explicit parent paths; no Git calls or hook decisions."""
    stack = [start]
    ancestors = set()
    while stack:
        commit = stack.pop()
        if commit not in ancestors:
            ancestors.add(commit)
            stack.extend(graph[commit])
    return ancestors


def explore():
    # Every directed acyclic graph respecting the fixed order on four nodes.
    edges = [(child, parent) for child in range(4) for parent in range(child)]
    mutants = set()
    witnessed = set()
    cases = 0
    for mask in range(1 << len(edges)):
        graph = {i: [] for i in range(4)}
        for bit, (child, parent) in enumerate(edges):
            if mask & (1 << bit):
                graph[child].append(parent)
        # Abstract implementation of the git ancestry predicate: increasing
        # node order permits building the ancestor relation by parent unions.
        reachable = {}
        for k, direct in graph.items():
            reachable[k] = {k}.union(*(reachable[p] for p in direct))
        for new, old in itertools.product(graph, repeat=2):
            expected = old in lineage(graph, new)
            result = old in reachable[new]
            assert result == expected, (graph, old, new)
            witnessed.add("noop" if old == new else "advance" if expected else "reject")
            for label, mutant in {
                "allow-all": True,
                "reverse-ancestry": new in reachable[old],
                "direct-parents-only": old == new or old in graph[new],
            }.items():
                if mutant != expected:
                    mutants.add(label)
            cases += 1
    assert cases == 1024 and len(mutants) == 3
    assert witnessed == {"noop", "advance", "reject"}
    return cases, len(mutants)


def tuple_line(new, old, ref=BRANCH, local_ref="HEAD"):
    return f"{local_ref} {new} {ref} {old}\n"


def hook(repo, data):
    input_file = repo.parent / "hook-input.txt"
    input_file.write_bytes(data.encode("ascii"))
    return git(
        repo, "-c", f"core.hooksPath={HOOKS.as_posix()}", "hook", "run",
        f"--to-stdin={input_file.as_posix()}", "pre-push", "--", "test", "local-bare",
        check=False,
    )


def setup(parent):
    source, remote = parent / "source", parent / "bare"
    source.mkdir()
    remote.mkdir()
    git(source, "init", "--object-format=sha1", "-b", "main")
    git(remote, "init", "--bare", "--object-format=sha1", "-b", "main")
    git(source, "config", "--local", "user.name", "Synthetic")
    git(source, "config", "--local", "user.email", "fixture@example.invalid")
    git(source, "config", "--local", "commit.gpgsign", "false")
    tree = git(source, "mktree").stdout.strip()
    graph = {0: [], 1: [0], 2: [0], 3: [1], 4: [3, 2]}
    oids = {}
    for k, parents in graph.items():
        argv = [arg for parent_id in parents for arg in ("-p", oids[parent_id])]
        oids[k] = git(source, "commit-tree", tree, *argv, "-m", f"synthetic {k}").stdout.strip()
    return source, remote, graph, oids, tree


def files_and_git(parent):
    source, remote, graph, oids, tree = setup(parent)
    checks = 0

    def expect(data, allowed, reason=None):
        nonlocal checks
        result = hook(source, data)
        assert (result.returncode == 0) == allowed, (data, result)
        if reason:
            assert reason in result.stderr, result
        checks += 1

    for new, old in itertools.product(graph, repeat=2):
        expect(tuple_line(oids[new], oids[old]), old in lineage(graph, new))
    expect("", True)
    expect(tuple_line(oids[1], ZERO), True)
    expect(tuple_line(oids[1], ZERO, TAG), True)
    expect(tuple_line(oids[1], oids[1], TAG), True)
    expect(tuple_line(oids[3], oids[1], TAG), False, "replacement of existing")
    expect(tuple_line(oids[3], oids[1], OTHER), False, "replacement of existing")
    expect(tuple_line(ZERO, oids[1], local_ref="(delete)"), True)
    expect(tuple_line(oids[1], ZERO, local_ref="(delete)"), False, "invalid deletion")
    expect(tuple_line(ZERO, ZERO, local_ref="(delete)"), False, "invalid deletion")
    expect(tuple_line(ZERO, oids[1]), False, "invalid deletion")
    expect(tuple_line(oids[1], "9" * 40), False, "remote tip unavailable")
    expect(tuple_line("8" * 40, oids[1]), False, "cannot verify candidate")
    expect(tuple_line(tree, oids[1]), False, "cannot verify candidate")
    expect(tuple_line(oids[1], oids[0], "refs/heads/.."), False, "invalid destination")
    expect(tuple_line(oids[1], "f" * 39), False, "invalid pre-push update")
    expect(tuple_line(oids[1], oids[0]).strip() + " extra\n", False, "invalid pre-push update")
    expect(tuple_line(oids[4], oids[3]) + tuple_line(oids[2], oids[3], "refs/heads/other"),
           False, "non-fast-forward")
    # Fixture replacement would make an unrelated commit appear reachable;
    # it is not evidence of the original parents on this graph.
    git(source, "replace", oids[2], oids[3])
    expect(tuple_line(oids[2], oids[1]), False, "non-fast-forward")
    git(source, "replace", "-d", oids[2])

    def push(*args, check=True):
        tip = git(source, "rev-parse", "HEAD").stdout.strip()
        return git(
            source, "-c", f"core.hooksPath={HOOKS.as_posix()}",
            "push", *args, str(remote), f"{tip}:{BRANCH}",
            check=check,
        )

    git(source, "update-ref", BRANCH, oids[1])
    push()
    git(source, "update-ref", BRANCH, oids[3])
    push()
    for flag in ("--force", f"--force-with-lease={BRANCH}:{oids[3]}"):
        git(source, "update-ref", BRANCH, oids[2])
        rejected = push(flag, check=False)
        assert rejected.returncode and "agent-ops pre-push: non-fast-forward" in rejected.stderr
        assert git(remote, "rev-parse", BRANCH).stdout.strip() == oids[3]
    # A normal new branch alongside a rewrite must not be partially sent.
    mixed = git(
        source, "-c", f"core.hooksPath={HOOKS.as_posix()}", "push", str(remote),
        f"{oids[4]}:refs/heads/new", f"+{oids[2]}:{BRANCH}", check=False,
    )
    assert mixed.returncode and "agent-ops pre-push: non-fast-forward" in mixed.stderr
    assert git(remote, "rev-parse", BRANCH).stdout.strip() == oids[3]
    assert git(remote, "show-ref", "--verify", "refs/heads/new", check=False).returncode != 0
    return checks


def sha256_git(parent):
    # Functional coverage of Git's other object-ID width; not a digest proof.
    source = parent / "source-64"
    source.mkdir()
    git(source, "init", "--object-format=sha256", "-b", "main")
    git(source, "config", "--local", "user.name", "Synthetic")
    git(source, "config", "--local", "user.email", "fixture@example.invalid")
    git(source, "config", "--local", "commit.gpgsign", "false")
    tree = git(source, "mktree").stdout.strip()
    old = git(source, "commit-tree", tree, "-m", "root").stdout.strip()
    new = git(source, "commit-tree", tree, "-p", old, "-m", "child").stdout.strip()
    assert len(new) == len(old) == 64
    assert hook(source, tuple_line(old, "0" * 64)).returncode == 0
    assert hook(source, tuple_line(new, old)).returncode == 0
    assert hook(source, tuple_line(old, new)).returncode != 0
    assert hook(source, tuple_line(new, ZERO)).returncode != 0
    return 4


if __name__ == "__main__":
    states, controls = explore()
    with tempfile.TemporaryDirectory() as directory:
        parent = Path(directory)
        calls = files_and_git(parent) + sha256_git(parent)
    print(f"PASS: {states} finite model cases, {controls} rejected mutants, "
          f"{calls} real hook vectors, 2 permitted and 3 blocked pushes to a local bare repo")
