"""Bounded exhaustive comparison of CI snapshot aggregation with a separate oracle."""
from itertools import combinations, product

from agentops.engineering import _ci

HEAD = "a" * 40
STALE = "b" * 40
STATUS = ("success", "failure", "pending", "other")


def oracle(records, head_matches):
    if not head_matches:
        return "unknown", None, None
    # Sort by workflow then reverse run number; independently select the first
    # record per workflow (not a mutation of the implementation's dictionary).
    sorted_rows = sorted(records, key=lambda r: (r["workflow_id"], -r["run_number"]))
    representatives = [r for i, r in enumerate(sorted_rows)
                       if i == 0 or sorted_rows[i - 1]["workflow_id"] != r["workflow_id"]]
    values = [r["status"] for r in representatives]
    state = next((label for condition, label in (
        (any(v == "failure" for v in values), "failure"),
        (any(v == "pending" for v in values), "pending"),
        (bool(values) and all(v == "success" for v in values), "observed_success"),
        (True, "unknown"),
    ) if condition))
    return state, len(records), len(representatives)


def main():
    positions = list(product((1, 2), (1, 2)))
    checked = 0
    controls = {"accept_stale": 0, "empty_is_success": 0, "count_every_run": 0,
                "use_old_failure": 0}
    for size in range(len(positions) + 1):
        for selected in combinations(positions, size):
            for states in product(STATUS, repeat=size):
                rows = [{"workflow_id": wf, "run_number": num, "run_id": i + 1, "status": status}
                        for i, ((wf, num), status) in enumerate(zip(selected, states, strict=True))]
                for matches in (True, False):
                    expected = oracle(rows, matches)
                    for records in (rows, list(reversed(rows))):
                        sample = {"head_sha": HEAD if matches else STALE, "runs": records}
                        actual = _ci(sample, HEAD)
                        assert actual == expected, (actual, expected, records)
                        checked += 1
                    if not matches and oracle(rows, True) != expected:
                        controls["accept_stale"] += 1
                    if matches and not rows and ("observed_success", 0, 0) != expected:
                        controls["empty_is_success"] += 1
                    if matches and (expected[0], len(rows), len(rows)) != expected:
                        controls["count_every_run"] += 1
                    if matches and any(r["status"] == "failure" for r in rows):
                        if ("failure", expected[1], expected[2]) != expected:
                            controls["use_old_failure"] += 1
    assert checked == 2500, checked
    assert all(controls.values()), controls
    print(f"{checked} bounded comparisons passed; rejected controls: {controls}")


if __name__ == "__main__":
    main()
