"""Offline, synthetic, no push and no installer command."""
import itertools
import os
from pathlib import Path
import tempfile
from unittest.mock import patch
import compose as c

if not __debug__:
    raise SystemExit("verification requires Python assertions enabled")


def model():
    # Enumerate transition traces. Oracle lists the only accepting input class.
    killed = set()
    outcomes = set()
    count = 0
    for ready, a, b, stream in itertools.product(
            (False, True), range(3), range(3), (b"", b"a", b"a\nb\n")):
        trace = []
        state = "guard" if ready else "deny"
        while state in ("guard", "legacy"):
            trace.append(stream)
            if state == "guard":
                state = "deny" if a else "legacy"
            else:
                state = "deny" if b else "allow"
        observed = state == "allow", trace
        want = ((ready, a, b) == (True, 0, 0), [stream] * (int(ready) * (1 + int(a == 0))))
        assert observed == want
        outcomes.add((state, len(trace)))
        for name, wrong in {
            "allow": (True, trace), "deny": (False, trace),
            "ignore-first": (ready and b == 0, trace),
            "ignore-last": (ready and a == 0, trace),
            "drained": (observed[0], trace[:1] + [b""] * (len(trace) - 1)),
            "ignore-setup": (not (a or b), trace),
        }.items():
            if wrong != want:
                killed.add(name)
        count += 1
    assert len(killed) == 6 and len(outcomes) == 4
    print("PASS model", count, "reachable terminal classes", len(outcomes), "mutants", sorted(killed))


def blocked(fn, why):
    try:
        fn()
    except ValueError as exc:
        assert why in str(exc), exc
    else:
        raise AssertionError(why)


def lab(base):
    root = base / "repo with spaces"
    root.mkdir()
    def git(*args):
        return c.git(root, *args).stdout.strip()
    git("init", "--template=", "-b", "main")
    git("commit", "--allow-empty", "-m", "A")
    a = git("rev-parse", "HEAD")
    git("commit", "--allow-empty", "-m", "B")
    b = git("rev-parse", "HEAD")
    p = root / ".git/hooks/pre-push"
    p.parent.mkdir(exist_ok=True)
    old = b"""#!/bin/sh
set -eu
printf '%s\\0' "$@" > args
cat > seen
if test -f veto; then echo legacy-veto >&2; exit 37; fi
"""
    c.create(p, old)
    sentinel = p.with_name("pre-commit")
    c.create(sentinel, b"#!/bin/sh\necho intact > sentinel\n")
    def inventory():
        return {f.name: (f.read_bytes(), f.stat().st_mode) for f in p.parent.iterdir()}
    before = inventory()
    config = (root / ".git/config").read_bytes()
    plan = c.preview(root)
    assert inventory() == before
    with patch.dict(os.environ, GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="core.hooksPath",
                    GIT_CONFIG_VALUE_0="shared"):
        blocked(lambda: c.preview(root), "hooksPath")
    collision = p.with_name(c.OLD)
    collision.write_bytes(b"mine")
    blocked(lambda: c.preview(root), "collision")
    assert collision.read_bytes() == b"mine"
    collision.unlink()
    p.write_bytes(old + b"# edit\n")
    blocked(lambda: c._swap(root, plan), "stale")
    p.write_bytes(old)
    linked = base / "linked tree"
    git("worktree", "add", "--detach", str(linked))
    assert c.path(linked, "--git-path", "hooks/pre-push") == p
    for tree in (root, linked):
        blocked(lambda: c.preview(tree), "linked")
    git("worktree", "remove", str(linked))
    assert before == inventory()
    print("PASS preview, custom config, collision, stale plan, both worktrees")
    expected = c._swap(root, plan)
    git("hook", "run", "pre-commit")
    assert (root / "sentinel").read_bytes().strip() == b"intact"
    args = ["up stream", "file:///fake path/$x&*'q"]
    seen = root / "seen"
    def run(data, error=None, reached=True):
        seen.unlink(missing_ok=True)
        source = base / "input"
        source.write_bytes(data)
        result = c.git(root, "hook", "run", "--to-stdin=" + str(source),
                       "pre-push", "--", *args, check=False)
        if error is None:
            assert result.returncode == 0, result.stderr
        else:
            assert result.returncode and error in result.stderr, result
        assert reached == seen.exists()
        if reached:
            assert seen.read_bytes() == data
            assert (root / "args").read_bytes() == b"\0".join(map(str.encode, args)) + b"\0"
    ff = b"HEAD " + b + b" refs/heads/main " + a + b"\n"
    create = b"HEAD " + a + b" refs/heads/new " + b"0"*40 + b"\n"
    rewind = b"HEAD " + a + b" refs/heads/main " + b + b"\n"
    run(b"")
    run(create + ff)
    run(ff.rstrip())
    run(create + rewind, b"non-fast-forward", False)
    run(b"invalid\n", b"invalid pre-push", False)
    (root / "veto").touch()
    run(ff, b"legacy-veto")
    (root / "veto").unlink()
    run(b"x"*8388609, b"chain refusal 92", False)
    run(b"\x00", b"chain refusal 92", False)
    for name in [c.OLD, c.NEW]:
        child = p.with_name(name)
        saved = child.read_bytes()
        child.write_bytes(saved + b"# drift\n")
        run(ff, b"chain refusal 91", False)
        blocked(lambda: c._restore(plan, expected), "drift")
        child.write_bytes(saved)
    absent = p.with_name(c.NEW)
    absent.rename(p.with_name("held"))
    run(ff, b"input or child failure", False)
    p.with_name("held").rename(absent)
    wrapper = p.read_bytes()
    # Substitute a first-position recorder only inside this disposable fixture.
    probe = old.replace(b"> args", b"> first_args").replace(b"> seen", b"> first_seen")
    actual = absent.read_bytes()
    absent.write_bytes(probe)
    p.write_bytes(c.dispatcher(plan[1], c.snapshot(absent)))
    for payload in (b"", create + ff, b"x" * 262144 + b"\r\nlast"):
        run(payload)
        assert (root / "first_args").read_bytes() == b"\0".join(map(str.encode, args)) + b"\0"
        assert (root / "first_seen").read_bytes() == payload
    absent.write_bytes(actual)
    p.write_bytes(wrapper)
    print("PASS both recorder positions: argv and byte oracle, missing guard refused")
    p.write_bytes(wrapper + b"# drift\n")
    blocked(lambda: c._restore(plan, expected), "drift")
    p.write_bytes(wrapper)
    c._restore(plan, expected)
    assert inventory() == before and config == (root / ".git/config").read_bytes()
    run(b"legacy only\n")
    print("PASS Git hook run: replay, vetoes, size/NUL, drift, sentinel and exact rollback")
    with patch("compose.os.replace", side_effect=OSError("injected")):
        try:
            c._swap(root, plan)
        except OSError as exc:
            assert str(exc) == "injected"
        else:
            raise AssertionError("missing fault")
    assert p.read_bytes() == old
    assert c.preview(root) == plan and inventory() == before
    expected = c._swap(root, plan)
    c._restore(plan, expected)
    assert p.read_bytes() == old and inventory() == before
    print("PASS interrupted swap rolls back staging, preserves original and permits safe retry")
    def drift_then_fail(source, destination):
        with p.with_name(c.STAGE).open("ab") as out:
            out.write(b"# unexpected staging bytes\n")
        raise OSError("injected drift")
    with patch("compose.os.replace", side_effect=drift_then_fail):
        try:
            c._swap(root, plan)
        except ValueError as exc:
            assert "staging cleanup refused: swap cleanup drift" in str(exc), exc
        else:
            raise AssertionError("staging drift was not refused")
    assert p.read_bytes() == old
    blocked(lambda: c.preview(root), "collision")
    assert all(p.with_name(n).exists() for n in (c.OLD, c.NEW, c.STAGE))
    print("PASS staging drift is not deleted; original stays live and retry remains blocked")


if __name__ == "__main__":
    model()
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder).resolve()
        env = {k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(HOME=str(base), XDG_CONFIG_HOME=str(base), GIT_CONFIG_NOSYSTEM="1",
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file",
                   GIT_AUTHOR_NAME="Fixture", GIT_COMMITTER_NAME="Fixture",
                   GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid")
        with patch.dict(os.environ, env, clear=True):
            print(c.git(base, "--version").stdout.decode().strip())
            lab(base)
