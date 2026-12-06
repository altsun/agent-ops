"""Read a local, privacy-minimized PR review sample and report like-for-like cohorts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import TypedDict

WORKFLOWS = frozenset({"manual", "codex", "devin", "cursor", "mixed", "other"})
CHANGE_KINDS = frozenset({"fix", "feature", "maintenance", "other"})
CHANGE_SIZES = frozenset({"small", "medium", "large"})
ROW_FIELDS = frozenset({
    "sample_id", "workflow", "change_kind", "size", "review_state",
    "active_review_seconds", "rework_required",
})
MAX_LINE_BYTES = 4096
MAX_ROWS = 50_000
MAX_REVIEW_SECONDS = 604_800
_SAMPLE_ID = re.compile(r"R[1-9][0-9]{0,7}")


@dataclass(frozen=True, slots=True)
class ReviewSample:
    sample_id: str
    workflow: str
    change_kind: str
    size: str
    review_state: str
    active_review_seconds: int | None
    rework_required: bool | None


class ReviewCohort(TypedDict):
    workflow: str
    change_kind: str
    size: str
    samples: int
    reviews_complete: int
    active_time_measured: int
    median_active_review_seconds: float | None
    rework_known: int
    rework_required: int
    rework_rate_bps: int | None


class ReviewReport(TypedDict):
    schema_version: int
    cohorts: list[ReviewCohort]


class ReviewInputError(ValueError):
    """Safe for user display: only controlled error text and a line number."""


def _object(entries: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in entries:
        if key in result:
            raise ReviewInputError("duplicate JSON key")
        result[key] = value
    return result


def _member(value: object, allowed: frozenset[str], field: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise ReviewInputError(f"invalid {field}")
    return value


def _row(raw: bytes) -> ReviewSample:
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
    if not isinstance(data, dict) or set(data) != ROW_FIELDS:
        raise ReviewInputError("expected exactly the documented fields")
    sample_id = data["sample_id"]
    if not isinstance(sample_id, str) or not _SAMPLE_ID.fullmatch(sample_id):
        raise ReviewInputError("invalid sample_id (use a local code such as R1)")
    workflow = _member(data["workflow"], WORKFLOWS, "workflow")
    kind = _member(data["change_kind"], CHANGE_KINDS, "change_kind")
    size = _member(data["size"], CHANGE_SIZES, "size")
    state = _member(data["review_state"], frozenset({"pending", "complete"}), "review_state")
    seconds = data["active_review_seconds"]
    if seconds is not None and (
        type(seconds) is not int or not 0 <= seconds <= MAX_REVIEW_SECONDS
    ):
        raise ReviewInputError("active_review_seconds must be a bounded integer or null")
    rework = data["rework_required"]
    if rework is not None and type(rework) is not bool:
        raise ReviewInputError("rework_required must be true, false, or null")
    if state == "pending" and (seconds is not None or rework is not None):
        raise ReviewInputError("pending review must have null time and outcome")
    return ReviewSample(sample_id, workflow, kind, size, state, seconds, rework)


def aggregate_review_samples(samples: Sequence[ReviewSample]) -> ReviewReport:
    """Aggregate validated unique sample rows. A missing observation is not a zero."""
    groups: dict[tuple[str, str, str], list[ReviewSample]] = defaultdict(list)
    for sample in samples:
        groups[(sample.workflow, sample.change_kind, sample.size)].append(sample)

    cohorts: list[ReviewCohort] = []
    for (workflow, kind, size), group in sorted(groups.items()):
        complete = [row for row in group if row.review_state == "complete"]
        times = [
            row.active_review_seconds for row in complete
            if row.active_review_seconds is not None
        ]
        known = sum(row.rework_required is not None for row in complete)
        required = sum(row.rework_required is True for row in complete)
        # Basis points represent 0.01 percentage points; round half up using integers.
        rate = (20_000 * required + known) // (2 * known) if known else None
        cohorts.append({
            "workflow": workflow,
            "change_kind": kind,
            "size": size,
            "samples": len(group),
            "reviews_complete": len(complete),
            "active_time_measured": len(times),
            "median_active_review_seconds": float(median(times)) if times else None,
            "rework_known": known,
            "rework_required": required,
            "rework_rate_bps": rate,
        })
    return {"schema_version": 1, "cohorts": cohorts}


def review_report(path: Path) -> ReviewReport:
    """Read exactly one explicit local file; do not write or return individual sample IDs."""
    if not path.is_file():
        raise ReviewInputError("expected a regular local JSONL input file")
    samples: list[ReviewSample] = []
    seen: set[str] = set()
    with path.open("rb") as stream:
        for number in range(1, MAX_ROWS + 2):
            raw = stream.readline(MAX_LINE_BYTES + 1)
            if not raw:
                break
            if number > MAX_ROWS:
                raise ReviewInputError("input exceeds the line limit")
            if len(raw) > MAX_LINE_BYTES:
                raise ReviewInputError(f"line {number}: exceeds byte limit")
            if number == 1:
                raw = raw.removeprefix(b"\xef\xbb\xbf")
            if not raw.strip():
                continue
            try:
                row = _row(raw)
            except ReviewInputError as exc:
                raise ReviewInputError(f"line {number}: {exc}") from None
            except (ValueError, RecursionError):
                raise ReviewInputError(f"line {number}: invalid UTF-8 JSON") from None
            if row.sample_id in seen:
                raise ReviewInputError(f"line {number}: repeated sample_id")
            seen.add(row.sample_id)
            samples.append(row)
    return aggregate_review_samples(samples)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="Local JSONL review sample")
    args = parser.parse_args()
    try:
        result = review_report(args.path)
    except ReviewInputError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except OSError:
        print("cannot read review sample", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
