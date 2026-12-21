"""Offline engineering-metrics receipt prototype. No network or telemetry writes."""
from __future__ import annotations

import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

MAX_ROWS = 50_000
MAX_JSON_BYTES = 32 * 1024 * 1024


class EvidenceError(ValueError):
    pass


def need(test, reason):
    if not test:
        raise EvidenceError(reason)


def number(value):
    need(type(value) is int and 0 < value <= 2**63 - 1, "invalid identifier")
    return value


def sha(value):
    need(isinstance(value, str) and re.fullmatch(r"[0-9a-f]{40}", value),
         "invalid commit id")
    return value


def stamp(value):
    need(isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value),
         "missing or noncanonical timestamp")
    date = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    return (date - datetime(1970, 1, 1, tzinfo=timezone.utc)) // timedelta(seconds=1)


def unique(rows, key):
    seen = {}
    for row in rows:
        identity = key(row)
        need(identity not in seen or row == seen[identity], "conflicting identity replay")
        seen[identity] = row
    need(len(seen) <= MAX_ROWS, "record budget")
    return seen


def replay(stream, key, normalize, *, counted=True, capped=False):
    """Replay opaque rel=next cursor receipts from one scoped list endpoint."""
    pages = unique(stream, lambda p: p["cursor"])
    cursor = "first"
    visited = set()
    totals = set()
    rows = []
    while cursor is not None:
        need(isinstance(cursor, str) and 0 < len(cursor) <= 150, "invalid cursor")
        need(cursor in pages and cursor not in visited, "missing or cyclic page")
        visited.add(cursor)
        page = pages[cursor]
        total = page["total"]
        if counted:
            need(type(total) is int and total >= 0, "missing total_count")
            need(not capped or total < 1_000, "filtered workflow search must be partitioned")
            totals.add(total)
        else:
            need(total is None, "reviews must not invent total_count")
        rows.extend(normalize(row) for row in page["items"])
        need(len(rows) <= MAX_ROWS, "record budget")
        cursor = page["next"]
    need(visited == pages.keys(), "orphan page")
    found = unique(rows, key)
    if counted:
        need(totals == {len(found)}, "incomplete or changing total_count")
    return found


def union_seconds(intervals):
    end = None
    covered = 0
    for start, stop in sorted(intervals):
        if end is None or start >= end:
            covered += stop - start
        elif stop > end:
            covered += stop - end
        end = stop if end is None or stop > end else end
    return covered


def collect(snapshot):
    """Return only machine metadata from validated and deduplicated observations."""
    need(type(snapshot.get("schema_version")) is int and snapshot["schema_version"] == 1,
         "unsupported receipt version")
    repo = number(snapshot["repository_id"])
    streams = snapshot["streams"]
    used = set()

    def read(name, key, normalize, **flags):
        need(name in streams, "missing endpoint")
        used.add(name)
        return replay(streams[name], key, normalize, **flags)

    def run(row):
        return tuple(number(row[key]) for key in ("id", "workflow_id", "run_attempt")) + (
            sha(row["head_sha"]), stamp(row["created_at"]), row["event"],
        )

    def attempt(row):
        return (*run(row), stamp(row["run_started_at"]), row["status"])

    def job(row):
        status = row["status"]
        need(status == "completed", "nonterminal job")
        no_runner = row["conclusion"] == "skipped"
        interval = None if no_runner else (stamp(row["started_at"]), stamp(row["completed_at"]))
        if interval is not None:
            need(interval[1] >= interval[0], "backward job timestamps")
        attempt_id = row.get("run_attempt")
        return (number(row["id"]), number(row["run_id"]),
                None if attempt_id is None else number(attempt_id),
                sha(row["head_sha"]), no_runner, interval)

    def artifact(row):
        binding = row["workflow_run"]
        digest = row.get("digest")
        need(digest is None or (isinstance(digest, str)
             and bool(re.fullmatch(r"sha256:[0-9a-f]{64}", digest))), "invalid artifact digest")
        need(type(row["expired"]) is bool, "missing artifact expiry status")
        return (number(row["id"]), number(binding["id"]), number(binding["repository_id"]),
                sha(binding["head_sha"]), digest, row["expired"])

    def review(row):
        pending = row["state"] == "PENDING"
        submitted = row.get("submitted_at")
        need(not pending or submitted is None, "pending review with submission")
        return (number(row["id"]), sha(row["commit_id"]),
                None if pending else stamp(submitted), row["state"])

    start, stop = stamp(snapshot["created_from"]), stamp(snapshot["created_before"])
    need(start < stop, "empty cohort window")
    run_rows = []
    segment_start = start
    for i, segment in enumerate(snapshot["run_partitions"]):
        first, last = stamp(segment["from"]), stamp(segment["before"])
        need(first == segment_start and first < last <= stop, "run partition gap or overlap")
        chunk = read(f"runs:{i}", lambda r: r[0], run, capped=True)
        need(all(first <= row[4] < last for row in chunk.values()), "run outside partition")
        run_rows.extend(chunk.values())
        segment_start = last
    need(segment_start == stop, "run partition does not cover window")
    runs = unique(run_rows, lambda r: r[0])
    attempts = unique(map(attempt, snapshot["attempts"]), lambda a: (a[0], a[2]))
    consumed = set()
    intervals = []
    job_ids = {}
    artifact_ids = {}
    review_ids = {}
    attempt_report = []
    artifact_report = []
    review_report = []
    repeat_candidates = defaultdict(set)

    for rid, workflow, count, head, created, event in sorted(runs.values()):
        need(start <= created < stop and count <= 50, "run scope or attempt budget")
        need(isinstance(event, str) and re.fullmatch(r"[a-z_]{1,40}", event), "invalid event")
        repeat_candidates[workflow, head, event].add(rid)
        for index in range(1, count + 1):
            identity = (rid, index)
            need(identity in attempts, "missing run attempt")
            consumed.add(identity)
            _, aworkflow, _, ahead, acreated, aevent, began, state = attempts[identity]
            need((aworkflow, ahead, acreated, aevent) == (workflow, head, created, event),
                 "attempt binding mismatch")
            need(state == "completed", "nonterminal run attempt")
            need(began >= created, "attempt start before run creation")
            jobs = read(f"jobs:{rid}:{index}", lambda j: j[0], job)
            active = []
            for jid, jrun, jtry, jhead, _, interval in jobs.values():
                need(jrun == rid and jtry in (None, index) and jhead == head,
                     "job binding mismatch")
                need(jid not in job_ids, "job id appeared under multiple attempts")
                job_ids[jid] = identity
                if interval is not None:
                    need(interval[0] >= began, "job before attempt")
                    active.append(interval)
            intervals.extend(active)
            attempt_report.append({
                "workflow_id": workflow, "run_id": rid, "attempt": index, "head_sha": head,
                "job_ids": sorted(jobs), "runner_duration_seconds": sum(b-a for a, b in active),
                "runner_active_union_seconds": union_seconds(active),
                "attempt_span_to_last_job_seconds": max((b for _, b in active), default=began)
                - began if active else None,
            })
        artifacts = read(f"artifacts:{rid}", lambda a: a[0], artifact)
        for aid, arun, arepo, ahead, digest, expired in sorted(artifacts.values()):
            need((arun, arepo, ahead) == (rid, repo, head), "artifact binding mismatch")
            need(aid not in artifact_ids, "artifact id appeared under multiple runs")
            artifact_ids[aid] = rid
            artifact_report.append({
                "artifact_id": aid, "run_id": rid, "head_sha": head, "attempt": None,
                "reported_digest": digest, "expired": expired, "bytes_verified": False,
            })
    need(consumed == attempts.keys(), "orphan run attempt")
    pr_scope = snapshot["review_prs"]
    need(type(pr_scope) is list and len(set(map(number, pr_scope))) == len(pr_scope),
         "invalid PR scope")
    for pr in sorted(pr_scope):
        reviews = read(f"reviews:{pr}", lambda r: r[0], review, counted=False)
        for review_id, commit, submitted, state in sorted(reviews.values()):
            need(review_id not in review_ids, "review id appeared under multiple PRs")
            need(state in {"PENDING", "APPROVED", "COMMENTED", "CHANGES_REQUESTED", "DISMISSED"},
                 "unknown review state")
            review_ids[review_id] = pr
            review_report.append({
                "review_id": review_id, "pr_number": pr, "commit_sha": commit,
                "submitted_at_epoch": submitted, "state": state,
            })
    need(used == streams.keys(), "orphan endpoint")
    return {
        "status": "complete_for_receipt_scope", "source_schema": 1, "repository_id": repo,
        "run_count": len(runs), "attempts": attempt_report, "reviews": review_report,
        "review_pr_scope": sorted(pr_scope), "artifact_provenance": artifact_report,
        "same_sha_workflow_event_candidates": sorted(
            sorted(ids) for ids in repeat_candidates.values() if len(ids) > 1
        ),
        "runner_duration_seconds": sum(b-a for a, b in intervals),
        "runner_active_union_seconds": union_seconds(intervals),
        "telemetry_join": "not_collected_no_independent_mapping",
        "cost_inferred": False,
    }


def exact_keys(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_JSON_BYTES + 1)
        need(len(raw) <= MAX_JSON_BYTES, "snapshot size budget")
        report = collect(json.loads(raw, object_pairs_hook=exact_keys))
    except EvidenceError as error:
        print(json.dumps({"status": "incomplete", "reason": str(error)}))
        return 2
    except (KeyError, ValueError, TypeError, AttributeError, RecursionError, OverflowError):
        print('{"status":"incomplete","reason":"malformed receipt"}')
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
