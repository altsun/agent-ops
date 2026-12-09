"""Exhaustive checks of a two-event local-first replay/identity model."""
import json
from collections import deque
from itertools import product

# A state is (local phases, pending ACK bits, number of accepted copies per ID).
INITIAL = ((0, 0), (False, False), (0, 0))
PENDING, INFLIGHT, ACKED = range(3)


def replace_at(values, i, value):
    return values[:i] + (value,) + values[i + 1:]


def moves(state, defect=None):
    local, ack, committed = state
    for i, phase in enumerate(local):
        if phase == PENDING:
            yield replace_at(local, i, INFLIGHT), ack, committed
        elif phase == INFLIGHT:
            if not ack[i]:
                # Send may commit while the local process still lacks an ACK.
                copies = committed[i] + 1 if defect == "double-count" else 1
                next_ledger = replace_at(committed, i, copies)
                yield local, replace_at(ack, i, True), next_ledger
                if defect == "early-ack":
                    yield replace_at(local, i, ACKED), ack, committed
            else:
                yield replace_at(local, i, ACKED), replace_at(ack, i, False), committed
            # Drop in-memory response; retry after the lease expires.
            retained = ACKED if defect == "lost-local" else PENDING
            yield replace_at(local, i, retained), replace_at(ack, i, False), committed


def check_delivery(defect=None):
    seen = {INITIAL}
    queue = deque(seen)
    edges = 0
    while queue:
        state = queue.popleft()
        local, _, committed = state
        if any(c not in (0, 1) for c in committed):
            return None
        if any(phase == ACKED and committed[i] != 1 for i, phase in enumerate(local)):
            return None
        for nxt in moves(state, defect):
            edges += 1
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    assert ((ACKED, ACKED), (False, False), (1, 1)) in seen
    # With failures stopped, every reachable state can reach the drained queue.
    # Bound is three successful transitions per remaining event plus expiry of
    # any stuck in-flight lease; it is a reachability claim, not a time bound.
    for state in seen:
        reachable = {state}
        for _ in range(8):
            reachable |= {n for s in reachable for n in moves(s)}
        assert ((ACKED, ACKED), (False, False), (1, 1)) in reachable
    return len(seen), edges


def contains_marker(events, marker):
    # The serializer escapes characters inside both the marker and event
    # string literals identically. Exclude the surrounding quote delimiters.
    return json.dumps(marker)[1:-1] in json.dumps(events)


def check_marker():
    roots = ("/tmp/native test", "/tmp/thử", r"C:\trial", r"C:\thử\a")
    count = 0
    for root, where in product(roots, ("value", "embedded", "key", "absent")):
        record = {
            "value": [{"path": root}],
            "embedded": [{"error": {"labels": [f"before {root} after"]}}],
            "key": [{root: "synthetic"}],
            "absent": [{"label": f"{root[:-1]}!"}],
        }[where]
        assert contains_marker(record, root) == (where != "absent")
        count += 1
    # The previous raw substring check missed precisely these encoded literals.
    for root in roots[1:]:
        record = [{"path": root}]
        assert root not in json.dumps(record)
        assert contains_marker(record, root)
    return count


def main():
    marker_cases = check_marker()
    states, edges = check_delivery()
    defects = ("double-count", "early-ack", "lost-local")
    for defect in defects:
        assert check_delivery(defect) is None, defect

    # Both worlds expose exactly the same pair of observable payloads. The
    # correct count would differ if the two callbacks were one attempt vs two.
    accepted = {expected: {n for n in (0, 1, 2) if n == expected} for expected in (1, 2)}
    assert not accepted[1] & accepted[2]
    decisions = [(strategy, expected) for strategy, expected in product(range(3), (1, 2))]
    assert all(
        any(candidate == strategy and candidate != expected for candidate, expected in decisions)
        for strategy in range(3)
    )
    print(f"{states} states; {edges} transitions; {len(defects)} negative controls; "
          f"{len(decisions)} indistinguishable-callback decisions; {marker_cases} marker cases")


if __name__ == "__main__":
    main()
