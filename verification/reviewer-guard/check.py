"""Bounded model for the pre-transport guard, including replay after ambiguous outcomes."""

from __future__ import annotations

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")

import importlib
import itertools
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
guard = importlib.import_module("guard_deepseek_review_pilot")
COSTS = (1, 2, 2, 1, 2, 1)  # Abstract positive reservation units; the sixth tests the call cap.


def verify(candidate):
    states = checks = 0
    for cap in range(sum(COSTS) + 1):
        start = frozenset()
        seen, queue = {start}, deque([start])
        while queue:
            held = queue.popleft()
            reserved = sum(COSTS[i] for i in held)
            assert len(held) <= guard.MAX_CALLS and reserved <= cap
            states += 1
            for key, approved, allowed in itertools.product(
                range(len(COSTS)), (False, True), (False, True)
            ):
                proposed = held | {key}
                expected = (
                    approved and allowed and len(proposed) == len(held) + 1
                    and len(proposed) <= guard.MAX_CALLS
                    and sum(COSTS[i] for i in proposed) <= cap
                )
                actual = candidate(
                    approved, allowed, key in held, len(held), reserved, COSTS[key], cap,
                )
                if expected != actual:
                    raise AssertionError(
                        f"cap={cap}, held={held}, key={key}, flags={approved, allowed}"
                    )
                checks += 1
                # Successful, failed, timed out, or process restart all retain the reservation.
                if actual and proposed not in seen:
                    seen.add(proposed)
                    queue.append(proposed)
    return states, checks


def main():
    predicate = guard.approved_claim
    states, checks = verify(predicate)
    faults = (
        lambda a, s, e, n, x, c, b: predicate(True, s, e, n, x, c, b),
        lambda a, s, e, n, x, c, b: predicate(a, True, e, n, x, c, b),
        lambda a, s, e, n, x, c, b: predicate(a, s, False, n, x, c, b),
        lambda a, s, e, n, x, c, b: predicate(a, s, e, 0, x, c, b),
        lambda a, s, e, n, x, c, b: predicate(a, s, e, n, 0, c, b),
    )
    for i, fault in enumerate(faults, 1):
        try:
            verify(fault)
        except AssertionError:
            continue
        raise SystemExit(f"Negative control {i} survived")
    print(f"PASS: {states} reachable states, {checks} guard checks, {len(faults)} mutants rejected")


if __name__ == "__main__":
    main()
