"""Enumerate synthetic launcher schedules against an independent owner oracle."""

from __future__ import annotations

import subprocess
import sys
from contextlib import ExitStack
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

from agentops.dsh_connect import DshConnectError, _claim_phone_state

# Metadata stays outside the runtime store and launcher arguments.
FIXTURE = {"synthetic": True, "actors": ("A", "B"), "schedule_length": 4}
EVENTS = tuple(product(FIXTURE["actors"], ("claim", "stop", "uncertain")))


def oracle(events: tuple[tuple[str, str], ...]) -> tuple[tuple[str, bool], ...]:
    owner: str | None = None
    trace = []
    for actor, event in events:
        if event == "claim":
            outcome = "blocked" if owner is not None else "claimed"
            if owner is None:
                owner = actor
        elif owner != actor:
            outcome = "ignored"
        else:
            outcome = event
            owner = None if event == "stop" else "orphan"
        trace.append((outcome, owner is not None))
    return tuple(trace)


def observe(root: Path, events: tuple[tuple[str, str], ...]) -> tuple[tuple[str, bool], ...]:
    trace = []
    holders = {}
    with ExitStack() as cleanup:
        for actor, event in events:
            if event == "claim":
                owner = ExitStack()
                try:
                    claim = owner.enter_context(_claim_phone_state(root))
                except DshConnectError as exc:
                    assert "already in use" in str(exc), exc
                    outcome = "blocked"
                else:
                    cleanup.callback(owner.close)
                    holders[actor] = (owner, claim)
                    outcome = "claimed"
            elif actor not in holders:
                outcome = "ignored"
            else:
                owner, claim = holders.pop(actor)
                claim.retain = event == "uncertain"
                owner.close()
                outcome = event
            trace.append((outcome, (root / ".host-active").is_dir()))
    return tuple(trace)


def child(root: Path) -> None:
    try:
        with _claim_phone_state(root):
            print("claimed")
    except DshConnectError as exc:
        assert "already in use" in str(exc), exc
        print("blocked")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "child":
        child(Path(sys.argv[2]))
        raise SystemExit(0)
    assert FIXTURE["synthetic"] is True
    outcomes: set[str] = set()
    with TemporaryDirectory() as temp:
        root = Path(temp)
        for index, schedule in enumerate(product(EVENTS, repeat=FIXTURE["schedule_length"]), 1):
            expected = oracle(schedule)
            assert observe(root / str(index), schedule) == expected, schedule
            outcomes.update(label for label, _ in expected)
        assert outcomes == {"claimed", "blocked", "ignored", "stop", "uncertain"}
        probe = root / "interprocess"
        argv = [sys.executable, "-B", str(Path(__file__).resolve()), "child", str(probe)]

        def call_child() -> str:
            return subprocess.run(
                argv, check=True, capture_output=True, text=True, timeout=15
            ).stdout.strip()

        with _claim_phone_state(probe):
            assert call_child() == "blocked"
        assert call_child() == "claimed"
        with _claim_phone_state(probe) as claim:
            claim.retain = True
        assert call_child() == "blocked"
    print(f"PASS {index} schedules / {index * FIXTURE['schedule_length']} transitions; "
          "5 reachable outcomes; subprocess blocked/released/retained")
