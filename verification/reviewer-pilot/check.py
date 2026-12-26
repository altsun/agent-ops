"""Exhaustive bounded check of the actual offline dispatch guard."""
from __future__ import annotations

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")

import itertools
import sys
from collections import deque
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from deepseek_review_pilot import CEILING, MAX_CALLS, RESERVE, Gate, can_use_fake


class State(NamedTuple):
    used: int
    calls: int
    remaining: int


def verify(candidate):
    # Abstraction partitions budget at both sides of the decision threshold;
    # include starts that force exhaustion of either allowance or the call limit.
    budgets = (0, RESERVE - 1, RESERVE, 2 * RESERVE - 1, 2 * RESERVE, CEILING)
    states = checks = 0
    for initial in budgets:
        start = State(0, 0, initial)
        queue, seen = deque([start]), {start}
        while queue:
            state = queue.popleft()
            assert 0 <= state.calls <= MAX_CALLS
            assert state.used.bit_count() == state.calls
            assert 0 <= state.remaining <= initial
            assert state.remaining == initial - state.calls * RESERVE
            states += 1
            # "live" is included as a nonexistent-operation negative control.
            for idx, mode, approval, eligible in itertools.product(
                range(MAX_CALLS + 1), ("preview", "simulate", "live"), (False, True), (False, True)
            ):
                used = bool(state.used & (1 << idx))
                gate = Gate(mode, approval, eligible, used, MAX_CALLS - state.calls, state.remaining)
                # Independent declarative oracle, using post-state constraints.
                after = State(state.used | (1 << idx), state.calls + 1, state.remaining - RESERVE)
                expected = (
                    (mode, approval, eligible) == ("simulate", True, True)
                    and after.used.bit_count() == after.calls <= MAX_CALLS
                    and after.remaining >= 0
                )
                actual = candidate(gate)
                checks += 1
                if actual != expected:
                    raise AssertionError(f"counterexample: start={initial} state={state} gate={gate}")
                if actual and after not in seen:
                    seen.add(after)
                    queue.append(after)
    return states, checks


if __name__ == "__main__":
    states, checks = verify(can_use_fake)
    mutations = {
        "allow preview/live": lambda g: can_use_fake(g._replace(mode="simulate")),
        "ignore input approval": lambda g: can_use_fake(g._replace(approved=True)),
        "ignore repository scope": lambda g: can_use_fake(g._replace(allowed=True)),
        "allow duplicate case": lambda g: can_use_fake(g._replace(used=False)),
        "ignore call cap": lambda g: can_use_fake(g._replace(remaining_calls=1)),
        "ignore remaining budget": lambda g: can_use_fake(g._replace(remaining_microusd=RESERVE)),
    }
    for label, mutant in mutations.items():
        try:
            verify(mutant)
        except AssertionError:
            continue
        raise SystemExit(f"negative control survived: {label}")
    print(f"PASS: {states} reachable states, {checks} guard checks, {len(mutations)} negative controls rejected")
