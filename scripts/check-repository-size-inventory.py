"""P1B offline readiness check for synthetic owner-affiliation inventory fixtures."""

import argparse
import datetime as dt
import json
import runpy
from pathlib import Path

# Reuse the corrected P1 lexical JSON, canonical digest and exact UTC gates.
P1 = runpy.run_path(str(Path(__file__).with_name("report-repository-size-history.py")))
Unverified = P1["Unverified"]
need = P1["need"]
integer = P1["integer"]
exact = P1["exact"]
instant = P1["instant"]
stamp = P1["stamp"]
load = P1["load"]
digest = P1["digest"]
MAX_ROWS = P1["MAX_ROWS"]
MAX_PAGES = P1["MAX_PAGES"]
MAX_CAPTURE = P1["MAX_INPUT"]
MAX_APPROVAL = 256 * 1024
MODE = "SYNTHETIC_INVENTORY_READINESS"
SCOPE = "OWNER_AFFILIATION_ALL_PUBLIC_PRIVATE_INCLUDING_ARCHIVED"
SOURCE = {
    "kind": "github_rest_user_repos",
    "endpoint": "/user/repos",
    "auth_source": "synthetic_authenticated_owner_connector",
    "unit": "github_reported_kb_decimal",
    "scope": SCOPE,
}
QUERY = {"endpoint": "/user/repos", "affiliation": "owner", "visibility": "all", "per_page": 100}
VISIBILITY = {"public", "private"}
MAX_CAPTURE_SECONDS = 300

FLAGS = {
    "mode": MODE,
    "full_portfolio_verified": False,
    "history_write_authority": False,
    "blocking_authority": False,
    "scheduler_authority": False,
    "collection_authority": False,
    "historical_delta_kb": None,
}


def approved_scope(raw):
    need(
        exact(
            raw,
            {
                "schema_version",
                "mode",
                "kind",
                "approval_ref",
                "approved",
                "owner_id",
                "owner_type",
                "scope",
                "source",
                "query",
                "approved_at",
                "expires_at",
                "expected_count",
                "expected_private_count",
                "expected_repositories",
            },
        )
        and type(raw["schema_version"]) is int
        and raw["schema_version"] == 1
        and raw["mode"] == MODE
        and raw["kind"] == "synthetic_expected_scope"
        and raw["approved"] is True
        and integer(raw["owner_id"], 1)
        and raw["owner_type"] == "User"
        and raw["scope"] == SCOPE
        and raw["source"] == SOURCE
        and raw["query"] == QUERY
        and isinstance(raw["approval_ref"], str)
        and P1["SYNTHETIC"].fullmatch(raw["approval_ref"]),
        "invalid_expected_scope",
    )
    start, end = instant(raw["approved_at"]), instant(raw["expires_at"])
    need(start < end, "invalid_approval_interval")
    rows = raw["expected_repositories"]
    need(
        isinstance(rows, list)
        and len(rows) <= MAX_ROWS
        and integer(raw["expected_count"])
        and raw["expected_count"] == len(rows)
        and integer(raw["expected_private_count"]),
        "invalid_expected_count",
    )
    expected = {}
    for row in rows:
        need(
            exact(row, {"id", "visibility"})
            and integer(row["id"], 1)
            and isinstance(row["visibility"], str)
            and row["visibility"] in VISIBILITY,
            "invalid_expected_repository",
        )
        need(row["id"] not in expected, "duplicate_expected_id")
        expected[row["id"]] = row["visibility"]
    need(
        sum(v == "private" for v in expected.values()) == raw["expected_private_count"],
        "invalid_expected_private_count",
    )
    return expected, start, end


def validate_capture(raw, approval, start_approval, end_approval):
    need(
        exact(
            raw,
            {
                "schema_version",
                "mode",
                "kind",
                "approval_sha256",
                "source",
                "principal",
                "started_at",
                "completed_at",
                "anchor_request",
                "pages",
            },
        )
        and type(raw["schema_version"]) is int
        and raw["schema_version"] == 1
        and raw["mode"] == MODE
        and raw["kind"] == "synthetic_connector_capture",
        "invalid_capture_schema",
    )
    need(
        isinstance(raw["approval_sha256"], str)
        and P1["DIGEST"].fullmatch(raw["approval_sha256"])
        and raw["approval_sha256"] == digest(approval),
        "approval_receipt_mismatch",
    )
    need(raw["source"] == SOURCE, "unverified_source_class")
    principal = raw["principal"]
    need(
        exact(principal, {"id", "type", "auth_state", "observed_at"})
        and integer(principal["id"], 1)
        and principal["id"] == approval["owner_id"]
        and principal["type"] == "User"
        and principal["auth_state"] == "SYNTHETIC_OWNER_AUTHENTICATED",
        "unverified_owner_principal",
    )
    started, completed = instant(raw["started_at"]), instant(raw["completed_at"])
    seen_principal = instant(principal["observed_at"])
    need(
        started <= seen_principal <= completed
        and 0 <= (completed - started).total_seconds() <= MAX_CAPTURE_SECONDS,
        "invalid_acquisition_interval",
    )
    need(start_approval <= started and completed < end_approval, "approval_not_current")
    anchor = raw["anchor_request"]
    expected_anchor = None
    if anchor is not None:
        need(
            exact(anchor, {"comparison_at", "window_days"})
            and type(anchor["window_days"]) is int
            and anchor["window_days"] in (7, 30),
            "invalid_anchor_request",
        )
        expected_anchor = instant(anchor["comparison_at"]) - dt.timedelta(
            days=anchor["window_days"]
        )
    return started, completed, expected_anchor


def validate_pages(raw, approval, started, completed):
    rows = raw["pages"]
    need(isinstance(rows, list) and 1 <= len(rows) <= MAX_PAGES, "page_limit")
    inventory = {}
    prior_time = started
    for index, page in enumerate(rows, 1):
        need(
            exact(
                page,
                {
                    "page",
                    "http_status",
                    "query",
                    "principal_id",
                    "received_at",
                    "link_next",
                    "repositories",
                },
            ),
            "invalid_page_schema",
        )
        need(type(page["page"]) is int and page["page"] == index, "page_sequence")
        need(type(page["http_status"]) is int and page["http_status"] == 200, "page_not_success")
        need(
            page["query"] == QUERY
            and integer(page["principal_id"], 1)
            and page["principal_id"] == approval["owner_id"],
            "page_scope_drift",
        )
        received = instant(page["received_at"])
        if index == 1:
            need(instant(raw["principal"]["observed_at"]) <= received, "page_before_principal")
        need(prior_time <= received <= completed, "page_time_drift")
        prior_time = received
        link = page["link_next"]
        need(
            exact(link, {"observed", "next_page"}) and link["observed"] is True,
            "pagination_metadata_missing",
        )
        last = index == len(rows)
        nxt = link["next_page"]
        need(
            (last and nxt is None) or (not last and type(nxt) is int and nxt == index + 1),
            "incomplete_page_chain",
        )
        repos = page["repositories"]
        need(
            isinstance(repos, list) and len(repos) <= 100 and (last or bool(repos)),
            "invalid_page_rows",
        )
        for repo in repos:
            need(
                exact(repo, {"id", "owner", "size", "visibility", "private", "archived", "fork"})
                and integer(repo["id"], 1)
                and integer(repo["size"])
                and isinstance(repo["visibility"], str)
                and repo["visibility"] in VISIBILITY
                and type(repo["private"]) is bool
                and repo["private"] == (repo["visibility"] == "private")
                and type(repo["archived"]) is bool
                and type(repo["fork"]) is bool,
                "invalid_projected_repository",
            )
            owner = repo["owner"]
            need(
                exact(owner, {"id", "type"})
                and integer(owner["id"], 1)
                and owner["id"] == approval["owner_id"]
                and owner["type"] == "User",
                "non_owner_repository",
            )
            need(repo["id"] not in inventory, "duplicate_observed_id")
            inventory[repo["id"]] = repo
    need(len(inventory) <= MAX_ROWS, "repository_limit")
    return inventory


def reconcile(expected, inventory):
    absent = expected.keys() - inventory.keys()
    extra = inventory.keys() - expected.keys()
    drift = [
        i for i in expected.keys() & inventory.keys() if expected[i] != inventory[i]["visibility"]
    ]
    counts = {
        "expected_count": len(expected),
        "expected_private_count": sum(v == "private" for v in expected.values()),
        "observed_count": len(inventory),
        "observed_private_count": sum(r["private"] for r in inventory.values()),
        "missing_expected_count": len(absent),
        "missing_expected_private_count": sum(expected[i] == "private" for i in absent),
        "unexpected_count": len(extra),
        "visibility_drift_count": len(drift),
    }
    if absent or extra or drift:
        return counts | {
            "status": "UNVERIFIED",
            "scope_status": "OBSERVED_SUBSET_ONLY"
            if absent and not extra and not drift
            else "SCOPE_MISMATCH",
            "reason": "expected_scope_incomplete"
            if absent and not extra and not drift
            else "expected_scope_mismatch",
            "observed_total_reported_kb": None,
        }
    total = sum(row["size"] for row in inventory.values())
    need(integer(total), "aggregate_size_range")
    return counts | {
        "status": "FIXTURE_SCOPE_RECONCILED",
        "scope_status": "EXACT_EXPECTED_FIXTURE_IDS",
        "observed_total_reported_kb": total,
        "observed_archived_count": sum(row["archived"] for row in inventory.values()),
        "observed_fork_count": sum(row["fork"] for row in inventory.values()),
    }


def run(approval_path, capture_path):
    # No file writes, network, credentials, live history or scheduler interface.
    need(approval_path.resolve() != capture_path.resolve(), "approval_capture_alias")
    approval = load(approval_path, MAX_APPROVAL)
    expected, first, last = approved_scope(approval)
    raw = load(capture_path, MAX_CAPTURE)
    started, completed, requested = validate_capture(raw, approval, first, last)
    inventory = validate_pages(raw, approval, started, completed)
    scope_result = reconcile(expected, inventory)
    # Completion time is an observation, never replaced by a desired schedule.
    result = (
        FLAGS
        | scope_result
        | {
            "observed_at": stamp(completed),
            "synthetic_anchor_match": False,
            "anchor_status": "UNVERIFIED_SCOPE",
        }
    )
    if scope_result["status"] != "FIXTURE_SCOPE_RECONCILED":
        return result
    if requested is None:
        return result | {"anchor_status": "UNVERIFIED_NO_ANCHOR_REQUEST"}
    if completed != requested:
        return result | {
            "status": "UNVERIFIED",
            "reason": "anchor_not_exact",
            "anchor_status": "UNVERIFIED_LATE_OR_MISMATCHED",
        }
    return result | {"anchor_status": "EXACT_SYNTHETIC_ANCHOR", "synthetic_anchor_match": True}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approval", type=Path, required=True)
    p.add_argument("--capture", type=Path, required=True)
    args = p.parse_args()
    try:
        result = run(args.approval, args.capture)
    except Unverified as exc:
        result = FLAGS | {"status": "UNVERIFIED", "reason": str(exc)}
    except (OSError, UnicodeError, OverflowError, RecursionError):
        result = FLAGS | {"status": "UNVERIFIED", "reason": "local_io_or_encoding"}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "FIXTURE_SCOPE_RECONCILED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
