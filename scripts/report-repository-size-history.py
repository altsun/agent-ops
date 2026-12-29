"""P1 synthetic-only paginated repository-size observations, local aggregate history."""

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import stat
import tempfile
from pathlib import Path

MAX_INT = 2**53 - 1
MAX_INPUT = 2 * 1024 * 1024
MAX_STORE = 16 * 1024 * 1024
MAX_PAGES = 20
MAX_ROWS = 2000
KEEP_DAYS = 40
UNIT = "github_reported_kb_decimal"
REVIEW = {7: 25_000, 30: 100_000}
UTC = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\Z")
SYNTHETIC = re.compile(r"synthetic:[a-z0-9-]{1,40}\Z")
NAME = re.compile(r"synthetic-repo-[a-z0-9-]{1,48}\Z")
STORE = re.compile(r"synthetic-size-history-[A-Za-z0-9-]{1,64}\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
VISIBILITIES = {"public", "private", "internal"}


class Unverified(ValueError):
    """Stable reason code, never raw inventory or paths."""


def need(ok, reason):
    if not ok:
        raise Unverified(reason)


def integer(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_INT


def exact(obj, fields):
    return isinstance(obj, dict) and set(obj) == set(fields)


def canonical(obj):
    try:
        return json.dumps(
            obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    except (TypeError, ValueError, OverflowError, RecursionError) as exc:
        raise Unverified("invalid_canonical_json") from exc


def digest(obj):
    return hashlib.sha256(canonical(obj)).hexdigest()


def unique(pairs):
    obj = {}
    for key, value in pairs:
        need(key not in obj, "duplicate_json_key")
        obj[key] = value
    return obj


def invalid_constant(_):
    raise Unverified("invalid_json_constant")


def invalid_number(_):
    # Every declared numeric field uses an integer JSON token; even a finite
    # integral-valued float or exponent must not be converted or accepted.
    raise Unverified("invalid_json_number")


def load(path, limit):
    need(path.is_file() and not path.is_symlink(), "input_not_regular")
    need(path.stat().st_size <= limit, "input_size_limit")
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
        need(len(data) <= limit, "input_size_limit")
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=unique,
            parse_constant=invalid_constant,
            parse_float=invalid_number,
        )
    except Unverified:
        raise
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise Unverified("invalid_json") from exc


def instant(value):
    need(isinstance(value, str) and UTC.fullmatch(value), "invalid_observation_utc")
    try:
        return dt.datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError as exc:
        raise Unverified("invalid_observation_utc") from exc


def stamp(value):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def scope(value):
    need(
        exact(value, {"visibility", "archived"})
        and isinstance(value["visibility"], str)
        and value["visibility"] in VISIBILITIES | {"all"}
        and isinstance(value["archived"], str)
        and value["archived"] in {"all", "active", "archived"},
        "invalid_scope",
    )


def in_scope(row, sc):
    return (sc["visibility"] == "all" or row["visibility"] == sc["visibility"]) and (
        sc["archived"] == "all" or row["archived"] == (sc["archived"] == "archived")
    )


def metadata(obj):
    need(
        isinstance(obj["source"], str)
        and SYNTHETIC.fullmatch(obj["source"])
        and integer(obj["owner_id"], 1)
        and obj["unit"] == UNIT,
        "invalid_source_owner_unit",
    )
    scope(obj["scope"])
    instant(obj["observed_at"])
    return {k: obj[k] for k in ("source", "owner_id", "unit", "scope", "observed_at")}


def identity(snapshot):
    return tuple(canonical(snapshot[k]) for k in ("source", "owner_id", "scope", "unit"))


def normalized_row(row, owner, sc, stored=False):
    fields = {"id", "owner_id", "size_kb", "archived", "visibility"} | {
        "name_digest" if stored else "name"
    }
    need(exact(row, fields), "invalid_repository_row")
    need(
        integer(row["id"], 1)
        and type(row["owner_id"]) is int
        and row["owner_id"] == owner
        and integer(row["size_kb"])
        and type(row["archived"]) is bool
        and isinstance(row["visibility"], str)
        and row["visibility"] in VISIBILITIES,
        "invalid_repository_row",
    )
    name = row["name_digest" if stored else "name"]
    need(
        isinstance(name, str) and (DIGEST if stored else NAME).fullmatch(name),
        "invalid_synthetic_name",
    )
    need(in_scope(row, sc), "repository_outside_scope")
    return {k: row[k] for k in ("id", "owner_id", "size_kb", "archived", "visibility")} | {
        "name_digest": name if stored else hashlib.sha256(name.encode("ascii")).hexdigest()
    }


def unique_rows(rows):
    need(len(rows) <= MAX_ROWS, "repository_limit")
    need(len({r["id"] for r in rows}) == len(rows), "duplicate_repository_id")
    need(len({r["name_digest"] for r in rows}) == len(rows), "duplicate_repository_name")
    return sorted(rows, key=lambda r: r["id"])


def normalize(payload):
    need(
        exact(payload, {"schema_version", "mode", "pages"})
        and type(payload["schema_version"]) is int
        and payload["schema_version"] == 1
        and payload["mode"] == "SYNTHETIC_FIXTURE",
        "invalid_fixture_schema",
    )
    pages = payload["pages"]
    need(isinstance(pages, list) and 1 <= len(pages) <= MAX_PAGES, "page_limit")
    expected_meta = None
    expected_total = None
    rows = []
    for index, page in enumerate(pages, 1):
        need(
            exact(
                page,
                {
                    "page",
                    "next_page",
                    "total_count",
                    "source",
                    "owner_id",
                    "scope",
                    "unit",
                    "observed_at",
                    "repositories",
                },
            ),
            "invalid_page_schema",
        )
        current = metadata(page)
        need(type(page["page"]) is int and page["page"] == index, "page_sequence")
        need(
            integer(page["total_count"]) and page["total_count"] <= MAX_ROWS, "invalid_total_count"
        )
        if expected_meta is None:
            expected_meta, expected_total = current, page["total_count"]
        need(current == expected_meta and page["total_count"] == expected_total, "page_drift")
        last = index == len(pages)
        next_page = page["next_page"]
        need(
            (last and next_page is None)
            or (not last and type(next_page) is int and next_page == index + 1),
            "incomplete_page_chain",
        )
        repos = page["repositories"]
        need(
            isinstance(repos, list) and len(repos) <= 100 and (last or bool(repos)),
            "invalid_page_rows",
        )
        rows.extend(normalized_row(row, current["owner_id"], current["scope"]) for row in repos)
    need(len(rows) == expected_total, "incomplete_total_count")
    rows = unique_rows(rows)
    # A complete empty collection is distinct from a failed/incomplete request.
    need(expected_meta is not None, "invalid_fixture_schema")
    need(sum(r["size_kb"] for r in rows) <= MAX_INT, "aggregate_size_range")
    return expected_meta | {"repositories": rows}


def stored_snapshot(snapshot):
    need(
        exact(snapshot, {"source", "owner_id", "unit", "scope", "observed_at", "repositories"}),
        "invalid_stored_snapshot",
    )
    meta = metadata(snapshot)
    rows = snapshot["repositories"]
    need(isinstance(rows, list) and len(rows) <= MAX_ROWS, "repository_limit")
    clean = unique_rows(
        [normalized_row(row, meta["owner_id"], meta["scope"], True) for row in rows]
    )
    need(clean == rows and sum(r["size_kb"] for r in rows) <= MAX_INT, "invalid_stored_snapshot")
    return snapshot


def history_payload(raw):
    need(exact(raw, {"payload", "sha256"}), "invalid_store_envelope")
    body = raw["payload"]
    need(
        isinstance(raw["sha256"], str)
        and DIGEST.fullmatch(raw["sha256"])
        and digest(body) == raw["sha256"],
        "store_digest_mismatch",
    )
    need(
        exact(body, {"schema_version", "generation", "snapshots"})
        and type(body["schema_version"]) is int
        and body["schema_version"] == 1
        and integer(body["generation"], 1)
        and isinstance(body["snapshots"], list)
        and 1 <= len(body["snapshots"]) <= KEEP_DAYS
        and body["generation"] >= len(body["snapshots"]),
        "invalid_store_history",
    )
    snapshots = [stored_snapshot(s) for s in body["snapshots"]]
    times = [instant(s["observed_at"]) for s in snapshots]
    need(all(identity(s) == identity(snapshots[0]) for s in snapshots), "stored_scope_drift")
    need(
        all(a.date() < b.date() for a, b in zip(times, times[1:], strict=False)),
        "invalid_store_chronology",
    )
    need((times[-1].date() - times[0].date()).days < KEEP_DAYS, "invalid_store_retention")
    return body


def safe_store(path):
    need(".." not in path.parts, "ambiguous_store_path")
    absolute = Path(os.path.abspath(path))
    need(absolute.name and STORE.fullmatch(absolute.name), "invalid_synthetic_store_name")
    need(
        absolute.is_dir() and not absolute.is_symlink() and absolute.resolve() == absolute,
        "invalid_store_directory",
    )
    for parent in (absolute, *absolute.parents):
        dotgit = parent / ".git"
        need(not dotgit.exists() and not dotgit.is_symlink(), "store_inside_git")
        need(
            not (
                (parent / "HEAD").is_file()
                and (parent / "objects").is_dir()
                and (parent / "refs").is_dir()
            ),
            "store_inside_git",
        )
    if os.name != "nt":
        need(stat.S_IMODE(absolute.stat().st_mode) & 0o077 == 0, "store_not_private_mode")
    return absolute


def compare(current, previous, days):
    threshold = REVIEW[days]
    anchor = stamp(instant(current["observed_at"]) - dt.timedelta(days=days))
    empty = {
        "status": "UNVERIFIED",
        "anchor_utc": anchor,
        "threshold_kb": threshold,
        "aggregate_signed_delta_kb": None,
        "review_count": None,
    }
    if (
        previous is None
        or previous["observed_at"] != anchor
        or identity(previous) != identity(current)
    ):
        return empty
    old = {r["id"]: r for r in previous["repositories"]}
    new = {r["id"]: r for r in current["repositories"]}
    common = old.keys() & new.keys()
    deltas = {i: new[i]["size_kb"] - old[i]["size_kb"] for i in common}
    # Only comparable current active repositories receive growth-review signals.
    active = {i for i in common if not new[i]["archived"]}
    total = sum(deltas.values())
    need(-MAX_INT <= total <= MAX_INT, "aggregate_delta_range")
    return {
        "status": "COMPARED" if common else "UNVERIFIED_NO_COMMON_IDS",
        "anchor_utc": anchor,
        "threshold_kb": threshold,
        "comparable_count": len(common),
        "new_to_scope_count": len(new.keys() - old.keys()),
        "not_observed_count": len(old.keys() - new.keys()),
        "renamed_count": sum(new[i]["name_digest"] != old[i]["name_digest"] for i in common),
        "archive_changed_count": sum(new[i]["archived"] != old[i]["archived"] for i in common),
        "visibility_changed_count": sum(
            new[i]["visibility"] != old[i]["visibility"] for i in common
        ),
        "aggregate_signed_delta_kb": total if common else None,
        "negative_delta_count": sum(d < 0 for d in deltas.values()),
        "zero_delta_count": sum(d == 0 for d in deltas.values()),
        "positive_delta_count": sum(d > 0 for d in deltas.values()),
        "active_review_eligible_count": len(active),
        "archived_review_excluded_count": len(common - active),
        "review_count": sum(deltas[i] >= threshold for i in active) if common else None,
    }


def next_history(history, current):
    if history is None:
        return {"schema_version": 1, "generation": 1, "snapshots": [current]}, "RECORDED"
    snapshots = history["snapshots"]
    last = snapshots[-1]
    need(identity(last) == identity(current), "history_scope_mismatch")
    if current == last:
        return history, "UNCHANGED"
    now, then = instant(current["observed_at"]), instant(last["observed_at"])
    need(now.date() > then.date(), "nonmonotonic_or_conflicting_observation")
    kept = [
        s for s in snapshots if (now.date() - instant(s["observed_at"]).date()).days < KEEP_DAYS
    ]
    need(integer(history["generation"] + 1, 1), "generation_limit")
    return {
        "schema_version": 1,
        "generation": history["generation"] + 1,
        "snapshots": (kept + [current])[-KEEP_DAYS:],
    }, "RECORDED"


def envelope(history):
    return canonical({"payload": history, "sha256": digest(history)}) + b"\n"


def atomic_write(store, history):
    data = envelope(history)
    need(len(data) <= MAX_STORE, "store_size_limit")
    fd, name = tempfile.mkstemp(prefix=".history-", suffix=".tmp", dir=store)
    temp = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, store / "history.json")
    finally:
        if temp.exists():
            temp.unlink()


def result(history, current, status):
    now = instant(current["observed_at"])
    anchors = {s["observed_at"]: s for s in history["snapshots"]}
    rows = current["repositories"]
    return {
        "status": status,
        "mode": "SYNTHETIC_WARNING_ONLY",
        "blocking_authority": False,
        "observed_at": current["observed_at"],
        "unit": UNIT,
        "repository_count": len(rows),
        "total_reported_kb": sum(r["size_kb"] for r in rows),
        "zero_size_count": sum(r["size_kb"] == 0 for r in rows),
        "archived_count": sum(r["archived"] for r in rows),
        "generation": history["generation"],
        "retained_count": len(history["snapshots"]),
        "history_sha256": digest(history),
        "growth": {
            f"{days}d": compare(current, anchors.get(stamp(now - dt.timedelta(days=days))), days)
            for days in REVIEW
        },
    }


def run(input_path, store_path):
    current = normalize(load(input_path, MAX_INPUT))
    store = safe_store(store_path)
    lock = store / "history.lock"
    try:
        handle = lock.open("xb")
    except FileExistsError as exc:
        raise Unverified("store_busy") from exc
    try:
        with handle:
            # Unknown files or prior crash remnants require an explicit manual
            # decision outside this prototype; never silently delete them.
            need(
                {p.name for p in store.iterdir()} <= {"history.lock", "history.json"},
                "unexpected_store_file",
            )
            target = store / "history.json"
            need(not target.is_symlink(), "invalid_store_target")
            history = history_payload(load(target, MAX_STORE)) if target.exists() else None
            proposed, status = next_history(history, current)
            # Calculate report, including limits, before the atomic commit.
            report = result(proposed, current, status)
            if status == "RECORDED":
                atomic_write(store, proposed)
            return report
    finally:
        lock.unlink()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--fixture", type=Path, required=True)
    cli.add_argument("--store", type=Path, required=True)
    args = cli.parse_args()
    try:
        report = run(args.fixture, args.store)
    except Unverified as exc:
        print(
            json.dumps(
                {
                    "status": "UNVERIFIED",
                    "reason": str(exc),
                    "mode": "SYNTHETIC_WARNING_ONLY",
                    "blocking_authority": False,
                }
            )
        )
        return 2
    except (OSError, UnicodeError, OverflowError, RecursionError):
        print(
            json.dumps(
                {
                    "status": "UNVERIFIED",
                    "reason": "local_state_or_io",
                    "mode": "SYNTHETIC_WARNING_ONLY",
                    "blocking_authority": False,
                }
            )
        )
        return 2
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
