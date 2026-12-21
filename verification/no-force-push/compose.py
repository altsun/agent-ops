"""Read-only preview. Only the synthetic lab invokes the private swap functions."""
import hashlib
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys

GUARD = Path(__file__).resolve().parents[2] / ".githooks/pre-push"
OLD = "pre-push.agent-ops-original"
NEW = "pre-push.agent-ops-guard"
STAGE = "pre-push.agent-ops-stage"


def git(root, *args, check=True):
    return subprocess.run(["git", *args], cwd=root, capture_output=True, check=check)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def path(root, *args):
    raw = git(root, "rev-parse", "--path-format=absolute", *args).stdout
    require(raw.endswith(b"\n") and raw.count(b"\n") == 1, "ambiguous path")
    return Path(os.fsdecode(raw[:-1]))


def snapshot(p):
    info = p.lstat()
    require(stat.S_ISREG(info.st_mode) and (os.name == "nt" or os.access(p, os.X_OK)), "unsafe hook")
    data = p.read_bytes()
    require(data.startswith(b"#!/bin/sh\n") and b"\r" not in data,
            "only LF /bin/sh hooks supported in lab")
    return hashlib.sha256(data).hexdigest(), info.st_mode


def preview(root):
    require(not any(os.getenv(k) for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR")),
            "ambiguous Git environment")
    cfg = git(root, "config", "--show-origin", "--get-all", "core.hooksPath", check=False)
    require(cfg.returncode == 1 and not cfg.stdout and not cfg.stderr, "hooksPath or config error")
    require(path(root, "--show-toplevel").resolve() == root.resolve(), "use repository root")
    trees = git(root, "worktree", "list", "--porcelain", "-z").stdout
    common = path(root, "--git-common-dir")
    require(trees.count(b"\0\0") == 1 and common == root.resolve() / ".git"
            and not common.is_symlink(), "linked or nonstandard worktree")
    p = path(root, "--git-path", "hooks/pre-push")
    require(p == common / "hooks/pre-push" and p.resolve() == p, "redirected path")
    for name in (OLD, NEW, STAGE):
        require(not os.path.lexists(p.with_name(name)), "sidecar collision")
    require(p.lstat().st_nlink == 1, "shared inode")
    original = snapshot(p)
    require(b"# agent-ops lab dispatcher" not in p.read_bytes(), "recursive wrapper")
    digest = hashlib.sha256(GUARD.read_bytes()).hexdigest()
    require(digest == "d747ba7b4f9d8bd17697a985a31f4dc7fd2a529aa4c00b70f7698527b883a32e",
            "guard differs from reviewed #108")
    require(original[0] != digest, "guard already installed")
    return p, original, (digest, stat.S_IFREG | (0o666 if os.name == "nt" else 0o755))


# Generated shell entry point preserves Git's stdin while Python runs inline.
RUN = r"""
import hashlib, os, stat, subprocess, sys
from pathlib import Path
def main():
    if len(sys.argv) != 4:
        return 90
    paths = []
    for name, digest in CHECKS:
        p = Path(sys.argv[1]).absolute().with_name(name)
        if (not stat.S_ISREG(p.lstat().st_mode) or (os.name != "nt" and not os.access(p, os.X_OK))
                or hashlib.sha256(p.read_bytes()).hexdigest() != digest):
            return 91
        paths.append(p)
    raw = sys.stdin.buffer.read(8388609)
    if raw is None or len(raw) > 8388608 or b"\x00" in raw:
        return 92
    for p in paths:
        cmd = ["sh", p.as_posix()] if os.name == "nt" else [str(p)]
        result = subprocess.run(cmd + sys.argv[2:], input=raw)
        if result.returncode:
            return result.returncode if 0 < result.returncode < 126 else 93
    return 0
try:
    status = main()
    if status:
        print("chain refusal", status, file=sys.stderr)
    sys.exit(status)
except Exception:
    print("agent-ops chain: input or child failure", file=sys.stderr)
    sys.exit(94)
"""


def dispatcher(original, guard):
    code = f"CHECKS = {[(NEW, guard[0]), (OLD, original[0])]!r}\n" + RUN
    return ('#!/bin/sh\n# agent-ops lab dispatcher\nexec '
            + shlex.quote(Path(sys.executable).as_posix()) + ' -I -B -c '
            + shlex.quote(code) + ' "$0" "$@"\n').encode()


def create(p, data):
    with p.open("xb") as out:
        out.write(data)
    p.chmod(0o755)


def _discard_staging(root, plan, expected):
    """Remove only verified staging files after a failed swap, while the original is still active."""
    p, original, guard = plan
    backup, new, stage = [p.with_name(n) for n in (OLD, NEW, STAGE)]
    require(snapshot(p) == original, "swap cleanup requires original active")
    require(snapshot(backup) == original and snapshot(new) == guard
            and snapshot(stage) == expected, "swap cleanup drift")
    stage.unlink()
    new.unlink()
    backup.unlink()
    require(preview(root) == plan, "swap cleanup incomplete")


def _swap(root, plan):
    require(preview(root) == plan, "stale preview")
    p, original, guard = plan
    backup, new, stage = [p.with_name(n) for n in (OLD, NEW, STAGE)]
    os.link(p, backup)
    create(new, GUARD.read_bytes())
    create(stage, dispatcher(original, guard))
    expected = snapshot(stage)
    require(snapshot(backup) == snapshot(p) == original and snapshot(new) == guard,
            "staging drift")
    try:
        os.replace(stage, p)
    except OSError as replace_error:
        try:
            _discard_staging(root, plan, expected)
        except (OSError, ValueError) as cleanup_error:
            raise ValueError(
                f"swap failed: {replace_error}; staging cleanup refused: {cleanup_error}"
            ) from replace_error
        raise
    return expected


def _restore(plan, expected):
    p, original, guard = plan
    backup, new = p.with_name(OLD), p.with_name(NEW)
    require(snapshot(p) == expected and snapshot(backup) == original
            and snapshot(new) == guard, "rollback drift")
    os.replace(backup, p)
    new.unlink()


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "usage: compose.py REPO_ROOT")
        hook, old, guard = preview(Path(sys.argv[1]).resolve())
        print("PREVIEW ONLY", hook, "guard then original", guard, old)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"STOP: {exc}")
