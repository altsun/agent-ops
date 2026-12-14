"""Bounded policy/refinement check using actual snapshot and renderer functions."""
from __future__ import annotations

from dataclasses import replace
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agentops.dashboard import demo_data, render_dashboard, with_engineering_snapshot
from agentops.engineering import load_snapshot

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "docs/examples/engineering-synthetic.json"
VALID = FIXTURE.read_bytes()
STATES = ("absent", "valid", "malformed", "missing", "unreadable")
EXPECTED = {
    "absent": (False, False), "valid": (True, False), "malformed": (False, True),
    "missing": (False, True), "unreadable": (False, True),
}


def verify(decorate, states):
    count = 0
    for group, first, second in product(("model", "project", "day"), states, states):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "private-path-marker.json"
            initial = demo_data(group)
            data = initial
            for state in (first, second):
                path.unlink(missing_ok=True)
                if state in ("valid", "unreadable"):
                    path.write_bytes(VALID)
                if state == "malformed":
                    path.write_bytes(b'{"private-payload-marker":')
                if state == "unreadable":
                    with patch("agentops.engineering.load_snapshot",
                               side_effect=OSError("private-path-marker")):
                        data = decorate(data, path)
                else:
                    data = decorate(data, None if state == "absent" else path)
                expected_report, expected_notice = EXPECTED[state]
                assert (data.engineering is not None, data.engineering_unavailable) == (
                    expected_report, expected_notice)
                assert replace(data, engineering=None, engineering_unavailable=False) == initial
                page = render_dashboard(data, group)
                assert ("demo/backend#1" in page) == expected_report
                assert ("Không đọc được ảnh chụp PR" in page) == expected_notice
                assert "private-path-marker" not in page and "private-payload-marker" not in page
                assert "Chi phí API quy đổi" in page and "Công review PR" in page
                count += 1
    return count


def abort(data, path):
    return replace(data, engineering=load_snapshot(path) if path is not None else None)


def keep_stale(data, path):
    result = with_engineering_snapshot(data, path)
    if result.engineering_unavailable:
        return replace(result, engineering=data.engineering)
    return result


def hide_notice(data, path):
    return replace(with_engineering_snapshot(data, path), engineering_unavailable=False)


if __name__ == "__main__":
    count = verify(with_engineering_snapshot, STATES)
    for mutant, states in (
        (abort, ("absent", "malformed")),
        (keep_stale, ("valid", "malformed")),
        (hide_notice, ("absent", "missing")),
    ):
        try:
            verify(mutant, states)
        except (AssertionError, ValueError):
            continue
        raise AssertionError(f"accepted weakened policy: {mutant.__name__}")
    print(f"{count} authorized pane states matched the oracle; three weakened policies rejected")
