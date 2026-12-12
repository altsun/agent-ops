"""Verify that the Ruff I001 fix changed only whitespace in one import."""
from __future__ import annotations

import ast
import hashlib
from pathlib import Path

PRE_FIX_TEST_BLOB = "3758f55eea759d90af00732259f1d707bc168bb0"
OLD = (
    b"from agentops.engineering import (\n"
    b"    MAX_BYTES, SnapshotError, load_snapshot, render_engineering, snapshot_report,\n"
    b")\n"
)
NEW = (
    b"from agentops.engineering import (\n"
    b"    MAX_BYTES,\n"
    b"    SnapshotError,\n"
    b"    load_snapshot,\n"
    b"    render_engineering,\n"
    b"    snapshot_report,\n"
    b")\n"
)


def verify(candidate: bytes) -> None:
    if candidate.count(NEW) != 1 or OLD in candidate:
        raise ValueError("expected the expanded import block once")
    before = candidate.replace(NEW, OLD, 1)
    git_blob = b"blob " + str(len(before)).encode("ascii") + b"\0" + before
    if hashlib.sha1(git_blob).hexdigest() != PRE_FIX_TEST_BLOB:
        raise ValueError("bytes outside the import reflow changed")
    if ast.dump(ast.parse(before)) != ast.dump(ast.parse(candidate)):
        raise ValueError("Python syntax tree changed")


def main() -> None:
    path = Path(__file__).resolve().parents[2] / "tests" / "test_engineering.py"
    candidate = path.read_bytes().replace(b"\r\n", b"\n")
    verify(candidate)
    controls = (
        candidate.replace(NEW, OLD, 1),
        candidate.replace(b"    MAX_BYTES,\n    SnapshotError,\n",
                          b"    SnapshotError,\n    MAX_BYTES,\n", 1),
        candidate.replace(b'HEAD = "a" * 40', b'HEAD = "c" * 40', 1),
    )
    for control in controls:
        if control == candidate:
            raise AssertionError("negative-control mutation did not apply")
        try:
            verify(control)
        except ValueError:
            continue
        raise AssertionError("negative control incorrectly passed")
    print("Exact pre-fix blob reconstructed; AST unchanged; 3 negative controls rejected")


if __name__ == "__main__":
    main()
