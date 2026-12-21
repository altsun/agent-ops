"""Bounded independent-oracle, endpoint controls, and stdin CLI acceptance."""
from __future__ import annotations

import copy
import itertools
import json
import subprocess
import sys
from pathlib import Path

import collector as c

SOURCE = Path(__file__).with_name("collector.py")
FIXTURE_METADATA = json.loads(Path(__file__).with_name("fixtures.metadata.json").read_text(encoding="utf-8"))
SHA = "a" * 40
OTHER = "b" * 40


def ts(second):
    return f"2026-12-21T00:00:{second:02d}Z"


def page(cursor, next_cursor, rows, total):
    return {"cursor": cursor, "next": next_cursor, "total": total, "items": copy.deepcopy(rows)}


def fixture():
    r1 = dict(id=51, workflow_id=7, head_sha=SHA, event="push",
              created_at=ts(1), run_attempt=2)
    r2 = {**r1, "id": 52, "created_at": ts(2), "run_attempt": 1}
    j1 = dict(id=81, run_id=51, head_sha=SHA, status="completed", conclusion="success",
              started_at=ts(3), completed_at=ts(8))
    j2 = {**j1, "id": 82, "started_at": ts(5), "completed_at": ts(10), "run_attempt": 1}
    j3 = {**j1, "id": 83, "started_at": ts(20), "completed_at": ts(25)}
    j4 = {**j1, "id": 84, "run_id": 52, "started_at": ts(7), "completed_at": ts(12)}
    j5 = {**j1, "id": 85, "conclusion": "skipped", "started_at": None, "completed_at": None}
    a1 = dict(id=91, digest="sha256:" + "1" * 64, expired=False,
              workflow_run=dict(id=51, repository_id=123, head_sha=SHA))
    p1 = dict(id=101, state="APPROVED", commit_id=SHA, submitted_at=ts(15),
              body="SYNTHETIC BODY MUST NOT ESCAPE")
    p2 = dict(id=102, state="PENDING", commit_id=OTHER)
    p3 = dict(id=103, state="COMMENTED", commit_id=OTHER, submitted_at=ts(20))
    return {
        "schema_version": 1, "repository_id": 123, "created_from": ts(0),
        "created_before": ts(27), "review_prs": [13],
        "run_partitions": [
            {"from": ts(0), "before": ts(2)}, {"from": ts(2), "before": ts(27)},
        ],
        "attempts": [
            {**r1, "run_attempt": 1, "run_started_at": ts(2), "status": "completed"},
            {**r1, "run_started_at": ts(19), "status": "completed"},
            {**r2, "run_started_at": ts(3), "status": "completed"},
        ],
        "streams": {
            "runs:0": [page("first", None, [r1], 1)],
            "runs:1": [page("first", None, [r2], 1)],
            "jobs:51:1": [page("opaque-2", None, [j2, j5], 3),
                          page("first", "opaque-2", [j1, j2], 3)],
            "jobs:51:2": [page("first", None, [j3], 1)],
            "jobs:52:1": [page("first", None, [j4], 1)],
            "artifacts:51": [page("first", None, [a1], 1)],
            "artifacts:52": [page("first", None, [], 0)],
            "reviews:13": [page("first", "next-reviews", [p1, p2], None),
                           page("next-reviews", None, [p1, p3], None)],
        },
    }


def oracle(intervals):
    """Each half-open, integer-second interval is a set of seconds."""
    return len({tick for left, right in intervals for tick in range(left, right)})


def check_model():
    intervals = list(itertools.combinations_with_replacement(range(5), 2))
    for flags in itertools.product(range(2), repeat=len(intervals)):
        chosen = [x for x, flag in zip(intervals, flags) if flag]
        assert c.union_seconds(chosen) == oracle(chosen)
        assert c.union_seconds(chosen[::-1] + chosen) == oracle(chosen)
    return 2**len(intervals)


def fixture_input(receipt, metadata):
    """Validate test-only provenance, and never serialize it to the collector."""
    if (type(metadata) is not dict
            or set(metadata) != {"fixture_id", "synthetic"}
            or metadata["fixture_id"] != "engineering-metrics-receipt"
            or metadata["synthetic"] is not True):
        raise ValueError("missing or invalid synthetic fixture metadata")
    if "synthetic" in receipt or "fixture_id" in receipt:
        raise ValueError("fixture metadata is not part of the receipt")
    return json.dumps(receipt)


def check_fixture_provenance():
    """Exhaust the small marker/identity/boundary domain against a literal oracle."""
    base = fixture()
    cases = 0
    for marker, identity, misplaced in itertools.product(
        (True, False, 1, "true"), ("engineering-metrics-receipt", "other"),
        (None, "synthetic", "fixture_id"),
    ):
        data = base if misplaced is None else {**base, misplaced: True}
        valid = marker is True and identity == "engineering-metrics-receipt" and misplaced is None
        try:
            serialized = fixture_input(data, {"synthetic": marker, "fixture_id": identity})
        except ValueError:
            assert not valid, (marker, identity, misplaced)
        else:
            assert valid and json.loads(serialized) == base
        cases += 1
    for missing_or_extra in ({}, {"synthetic": True}, {**FIXTURE_METADATA, "extra": True}):
        try:
            fixture_input(base, missing_or_extra)
        except ValueError:
            continue
        raise AssertionError("invalid fixture metadata accepted")
    assert json.loads(fixture_input(base, FIXTURE_METADATA)) == base
    return cases


def check_cli(f):
    return subprocess.run([sys.executable, "-B", str(SOURCE)], input=fixture_input(f, FIXTURE_METADATA), text=True,
                          capture_output=True, check=False)


def check_conformance():
    f = fixture()
    got = c.collect(f)
    assert got["run_count"] == 2
    assert got["runner_duration_seconds"] == 20
    assert got["runner_active_union_seconds"] == 14
    assert [a["attempt_span_to_last_job_seconds"] for a in got["attempts"]] == [8, 6, 9]
    assert [a["job_ids"] for a in got["attempts"]] == [[81, 82, 85], [83], [84]]
    assert got["same_sha_workflow_event_candidates"] == [[51, 52]]
    assert (len(got["reviews"]), got["reviews"][1]["submitted_at_epoch"]) == (3, None)
    assert got["reviews"][-1]["commit_sha"] == OTHER
    assert got["artifact_provenance"][0]["attempt"] is None
    assert got["artifact_provenance"][0]["bytes_verified"] is False
    assert got["cost_inferred"] is False
    assert "SYNTHETIC BODY" not in json.dumps(got)

    for pages in f["streams"].values():
        pages.reverse()
        for item in pages:
            item["items"].reverse()
        pages.extend(copy.deepcopy(pages))
    f["attempts"].reverse()
    f["attempts"].extend(copy.deepcopy(f["attempts"]))
    assert c.collect(f) == got
    cli = check_cli(f)
    assert cli.returncode == 0 and json.loads(cli.stdout) == got


def set_at(data, path, value):
    for key in path[:-1]:
        data = data[key]
    data[path[-1]] = value


def check_controls():
    controls = [
        (("streams", "runs:0", 0, "total"), 1000, "must be partitioned"),
        (("streams", "jobs:51:1", 1, "next"), "lost", "missing or cyclic"),
        (("streams", "jobs:51:1", 0, "next"), "first", "missing or cyclic"),
        (("streams", "jobs:51:1", 0, "total"), 4, "changing total_count"),
        (("streams", "jobs:51:1", 0, "items", 0, "completed_at"), ts(11),
         "conflicting identity replay"),
        (("streams", "jobs:51:2", 0, "items", 0, "run_attempt"), 1, "job binding mismatch"),
        (("streams", "jobs:51:2", 0, "items", 0, "head_sha"), OTHER, "job binding mismatch"),
        (("streams", "jobs:51:2", 0, "items", 0, "completed_at"), ts(18), "backward job"),
        (("streams", "jobs:51:2", 0, "items", 0, "id"), 81, "under multiple attempts"),
        (("attempts", 1, "run_attempt"), 3, "missing run attempt"),
        (("attempts", 1, "status"), "in_progress", "nonterminal run attempt"),
        (("streams", "artifacts:51", 0, "items", 0, "workflow_run", "repository_id"),
         133, "artifact binding mismatch"),
        (("streams", "reviews:13", 0, "items", 1, "submitted_at"), ts(20), "pending review"),
        (("streams", "reviews:13", 1, "items", 0, "commit_id"), OTHER,
         "conflicting identity replay"),
        (("streams", "reviews:13", 0, "next"), None, "orphan page"),
        (("run_partitions", 1, "from"), ts(3), "partition gap or overlap"),
        (("run_partitions", 0, "before"), ts(3), "partition gap or overlap"),
        (("run_partitions", 1, "before"), ts(25), "does not cover window"),
    ]
    for path, value, reason in controls:
        f = fixture()
        set_at(f, path, value)
        cli = check_cli(f)
        assert cli.returncode == 2, (path, cli.stdout)
        obj = json.loads(cli.stdout)
        assert obj["status"] == "incomplete" and reason in obj["reason"], (path, obj)
        assert "runner_duration_seconds" not in obj

    # Targeted mutated rules, with independent known answers and no exceptions as success.
    points = [(0, 3), (1, 4)]
    assert sum(b-a for a, b in points) != oracle(points)
    assert (max(b for _, b in [(0, 1), (3, 4)])
            - min(a for a, _ in [(0, 1), (3, 4)])) != oracle([(0, 1), (3, 4)])
    return len(controls)


if __name__ == "__main__":
    provenance = check_fixture_provenance()
    model = check_model()
    check_conformance()
    controls = check_controls()
    print(f"PASS: {model:,} interval sets + duplicate/reversal; "
          f"CLI positive (2 runs/3 attempts); {controls} CLI negatives; 2 arithmetic mutants; "
          f"{provenance} provenance states + 3 shape controls")
