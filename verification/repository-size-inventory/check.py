"""Synthetic P1B actual CLI proof and independent finite scope oracle."""

import copy
import datetime as dt
import hashlib
import itertools
import json
import runpy
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "scripts/check-repository-size-inventory.py"
MODE = "SYNTHETIC_INVENTORY_READINESS"
SCOPE = "OWNER_AFFILIATION_ALL_PUBLIC_PRIVATE_INCLUDING_ARCHIVED"
OWNER = 4321
START = dt.datetime(2026, 2, 1, 12, tzinfo=dt.UTC)
SOURCE = {
    "kind": "github_rest_user_repos",
    "endpoint": "/user/repos",
    "auth_source": "synthetic_authenticated_owner_connector",
    "unit": "github_reported_kb_decimal",
    "scope": SCOPE,
}
QUERY = {"endpoint": "/user/repos", "affiliation": "owner", "visibility": "all", "per_page": 100}


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def utc(value=START):
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def receipt_digest(value):
    # Independent canonical receipt oracle, never derived from response fields.
    return hashlib.sha256(encoded(value)).hexdigest()


def expected_scope(spec):
    return {
        "schema_version": 1,
        "mode": MODE,
        "kind": "synthetic_expected_scope",
        "approval_ref": "synthetic:independent-owner-scope",
        "approved": True,
        "owner_id": OWNER,
        "owner_type": "User",
        "scope": SCOPE,
        "source": copy.deepcopy(SOURCE),
        "query": copy.deepcopy(QUERY),
        "approved_at": utc(START - dt.timedelta(days=1)),
        "expires_at": utc(START + dt.timedelta(days=1)),
        "expected_count": len(spec),
        "expected_private_count": sum(v == "private" for _, v in spec),
        "expected_repositories": [{"id": i, "visibility": v} for i, v in spec],
    }


def repo(i, v, size, *, archived=False, fork=False):
    return {
        "id": i,
        "owner": {"id": OWNER, "type": "User"},
        "size": size,
        "visibility": v,
        "private": v == "private",
        "archived": archived,
        "fork": fork,
    }


def capture(approval, repos, *, chunk=100, empty_terminal=False, anchor=None, offset=0):
    chunks = [copy.deepcopy(repos[i : i + chunk]) for i in range(0, len(repos), chunk)] or [[]]
    if empty_terminal and chunks[-1]:
        chunks.append([])
    started = START + dt.timedelta(seconds=offset)
    completed = started + dt.timedelta(seconds=len(chunks) + 1)
    return {
        "schema_version": 1,
        "mode": MODE,
        "kind": "synthetic_connector_capture",
        "approval_sha256": receipt_digest(approval),
        "source": copy.deepcopy(SOURCE),
        "principal": {
            "id": OWNER,
            "type": "User",
            "auth_state": "SYNTHETIC_OWNER_AUTHENTICATED",
            "observed_at": utc(started),
        },
        "started_at": utc(started),
        "completed_at": utc(completed),
        "anchor_request": anchor,
        "pages": [
            {
                "page": i + 1,
                "http_status": 200,
                "query": copy.deepcopy(QUERY),
                "principal_id": OWNER,
                "received_at": utc(started + dt.timedelta(seconds=i + 1)),
                "link_next": {
                    "observed": True,
                    "next_page": i + 2 if i + 1 < len(chunks) else None,
                },
                "repositories": part,
            }
            for i, part in enumerate(chunks)
        ],
    }


def output_keys(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from output_keys(v)
    elif isinstance(value, list):
        for v in value:
            yield from output_keys(v)


class Fixture:
    def __init__(self, root):
        self.root = root
        self.approval = root / "expected.json"
        self.capture = root / "capture.json"

    def write(self, approval, data):
        self.approval.write_bytes(approval if isinstance(approval, bytes) else encoded(approval))
        self.capture.write_bytes(data if isinstance(data, bytes) else encoded(data))

    def invoke(self, approval, data, *, program=REPORT, optimized=False, alias=False):
        self.write(approval, data)
        before = {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        paths = set(p.name for p in self.root.iterdir())
        cmd = [sys.executable, "-I", "-B"]
        if optimized:
            cmd.append("-O")
        cmd.extend(
            [
                str(program),
                "--approval",
                str(self.approval),
                "--capture",
                str(self.approval if alias else self.capture),
            ]
        )
        p = subprocess.run(cmd, capture_output=True, timeout=120, check=False)
        need(p.stderr == b"", "unexpected stderr/traceback")
        result = json.loads(p.stdout)
        forbidden = {
            "id",
            "owner_id",
            "principal_id",
            "repository_id",
            "name",
            "full_name",
            "token",
            "source",
            "scope",
            "query",
            "approval_ref",
            "approval_sha256",
            "repositories",
            "owner",
        }
        need(
            not (forbidden & set(output_keys(result)))
            and result["full_portfolio_verified"] is False
            and result["history_write_authority"] is False
            and result["blocking_authority"] is False
            and result["scheduler_authority"] is False
            and result["collection_authority"] is False
            and result["historical_delta_kb"] is None,
            "authority or identifying output",
        )
        need(
            paths == set(p.name for p in self.root.iterdir())
            and before == {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()},
            "readiness CLI wrote/modified a file",
        )
        return p.returncode, result

    def expect(self, approval, data, reason=None, **kwargs):
        rc, r = self.invoke(approval, data, **kwargs)
        if reason is None:
            need(rc == 0 and r["status"] == "FIXTURE_SCOPE_RECONCILED", str(r))
        else:
            need(
                rc == 2 and r["status"] == "UNVERIFIED" and r["reason"] == reason,
                f"wanted {reason}, got {r}",
            )
        return r


SPEC = [(11, "public"), (22, "private"), (33, "private"), (44, "public")]
ROWS = [
    repo(11, "public", 10),
    repo(22, "private", 0),
    repo(33, "private", 25, archived=True),
    repo(44, "public", 5, fork=True),
]


def controls(f):
    a = expected_scope(SPEC)
    full = capture(a, ROWS, chunk=2, empty_terminal=True)
    names = []
    r = f.expect(a, full)
    need(
        r["expected_count"] == 4
        and r["observed_count"] == 4
        and r["observed_private_count"] == 2
        and r["observed_total_reported_kb"] == 40
        and r["observed_archived_count"] == 1
        and r["observed_fork_count"] == 1
        and r["anchor_status"] == "UNVERIFIED_NO_ANCHOR_REQUEST"
        and not r["synthetic_anchor_match"],
        "exact expected fixture",
    )
    names.append("full_expected_owner_scope_terminal_empty")
    r = f.expect(a, capture(a, list(reversed(ROWS)), chunk=3))
    need(r["observed_total_reported_kb"] == 40, "partition reorder")
    names.append("scope_order_independent")
    # Two independently complete-looking terminal subsets, with disjoint
    # visibility makeup, cannot be combined or claimed complete.
    one = capture(a, ROWS[:2], chunk=2, empty_terminal=True)
    two = capture(a, [ROWS[0], ROWS[3]], chunk=2, empty_terminal=True)
    for label, data, want in (("terminal_subset_a", one, 1), ("terminal_subset_b", two, 2)):
        r = f.expect(a, data, "expected_scope_incomplete")
        need(
            r["scope_status"] == "OBSERVED_SUBSET_ONLY"
            and r["missing_expected_count"] == 2
            and r["missing_expected_private_count"] == want
            and r["observed_total_reported_kb"] is None,
            "terminal subset shrinkage overclaim",
        )
        names.append(label)
    r = f.expect(a, capture(a, ROWS[:3] + [repo(99, "public", 100)]), "expected_scope_mismatch")
    need(
        r["missing_expected_count"] == 1
        and r["unexpected_count"] == 1
        and r["observed_total_reported_kb"] is None,
        "equal-count different ID",
    )
    names.append("same_count_different_id")
    drift = copy.deepcopy(ROWS)
    drift[1]["visibility"] = "public"
    drift[1]["private"] = False
    r = f.expect(a, capture(a, drift), "expected_scope_mismatch")
    need(
        r["visibility_drift_count"] == 1 and r["observed_total_reported_kb"] is None,
        "visibility drift",
    )
    names.append("private_visibility_drift")
    r = f.expect(a, capture(a, ROWS + [repo(99, "private", 100)]), "expected_scope_mismatch")
    need(
        r["unexpected_count"] == 1 and r["missing_expected_count"] == 0, "extra unapproved owner ID"
    )
    names.append("unexpected_owned_repository")
    empty = expected_scope([])
    r = f.expect(empty, capture(empty, []))
    need(r["expected_count"] == 0 and r["observed_total_reported_kb"] == 0, "authorized empty")
    names.append("approved_empty_inventory")
    r = f.expect(a, capture(a, []), "expected_scope_incomplete")
    need(
        r["missing_expected_count"] == 4 and r["observed_total_reported_kb"] is None, "empty subset"
    )
    names.append("terminal_empty_not_zero")
    for days in (7, 30):
        req = {
            "comparison_at": utc(
                dt.datetime.fromisoformat(full["completed_at"].replace("Z", "+00:00"))
                + dt.timedelta(days=days)
            ),
            "window_days": days,
        }
        use = copy.deepcopy(full)
        use["anchor_request"] = req
        r = f.expect(a, use)
        need(
            r["synthetic_anchor_match"]
            and r["anchor_status"] == "EXACT_SYNTHETIC_ANCHOR"
            and r["observed_at"] == full["completed_at"],
            "exact anchor",
        )
        names.append(f"exact_{days}d_fixture_anchor")
        late = capture(a, ROWS, chunk=2, empty_terminal=True, anchor=req, offset=1)
        r = f.expect(a, late, "anchor_not_exact")
        need(
            not r["synthetic_anchor_match"] and r["observed_at"] == late["completed_at"],
            "late anchor backdated",
        )
        names.append(f"late_{days}d_anchor_refused")
    bad = copy.deepcopy(full)
    bad["anchor_request"] = {"comparison_at": "2026-02-08", "window_days": 7}
    f.expect(a, bad, "invalid_observation_utc")
    names.append("date_only_historical_anchor_refused")
    bad = copy.deepcopy(full)
    bad["anchor_request"] = {"comparison_at": "2026-02-08T12:00:00Z", "window_days": 8}
    f.expect(a, bad, "invalid_anchor_request")
    names.append("unsupported_anchor_window")
    negatives = [
        (
            "approval_mismatch",
            "approval_receipt_mismatch",
            lambda x: x.update(approval_sha256="0" * 64),
        ),
        (
            "per_repo_token",
            "unverified_source_class",
            lambda x: x["source"].update(auth_source="github_actions_token"),
        ),
        (
            "other_listing_source",
            "unverified_source_class",
            lambda x: x["source"].update(endpoint="/users/example/repos"),
        ),
        ("other_principal", "unverified_owner_principal", lambda x: x["principal"].update(id=123)),
        (
            "organization_principal",
            "unverified_owner_principal",
            lambda x: x["principal"].update(type="Organization"),
        ),
        (
            "unknown_auth",
            "unverified_owner_principal",
            lambda x: x["principal"].update(auth_state="UNKNOWN"),
        ),
        (
            "wrong_principal_time",
            "invalid_acquisition_interval",
            lambda x: x["principal"].update(observed_at=utc(START - dt.timedelta(seconds=1))),
        ),
        (
            "date_only_capture",
            "invalid_observation_utc",
            lambda x: x.update(completed_at="2026-02-01"),
        ),
        (
            "bad_capture_duration",
            "invalid_acquisition_interval",
            lambda x: x.update(completed_at=utc(START + dt.timedelta(seconds=301))),
        ),
        ("page_403", "page_not_success", lambda x: x["pages"][0].update(http_status=403)),
        (
            "collaborator_query",
            "page_scope_drift",
            lambda x: x["pages"][0]["query"].update(affiliation="collaborator"),
        ),
        (
            "visibility_filter",
            "page_scope_drift",
            lambda x: x["pages"][0]["query"].update(visibility="private"),
        ),
        (
            "page_principal_drift",
            "page_scope_drift",
            lambda x: x["pages"][1].update(principal_id=123),
        ),
        (
            "nonmonotonic_receive_time",
            "page_time_drift",
            lambda x: x["pages"][1].update(received_at=utc(START)),
        ),
        (
            "unknown_link_metadata",
            "pagination_metadata_missing",
            lambda x: x["pages"][-1]["link_next"].update(observed=False),
        ),
        (
            "missing_link_observation",
            "pagination_metadata_missing",
            lambda x: x["pages"][-1]["link_next"].pop("observed"),
        ),
        (
            "unfollowed_next_link",
            "incomplete_page_chain",
            lambda x: x["pages"][-1]["link_next"].update(next_page=4),
        ),
        ("missing_terminal_page", "incomplete_page_chain", lambda x: x["pages"].pop()),
        ("wrong_page_index", "page_sequence", lambda x: x["pages"][1].update(page=3)),
        ("empty_nonterminal", "invalid_page_rows", lambda x: x["pages"][0].update(repositories=[])),
        (
            "other_owner_row",
            "non_owner_repository",
            lambda x: x["pages"][0]["repositories"][0]["owner"].update(id=999),
        ),
        (
            "organization_row",
            "non_owner_repository",
            lambda x: x["pages"][0]["repositories"][0]["owner"].update(type="Organization"),
        ),
        (
            "private_flag_mismatch",
            "invalid_projected_repository",
            lambda x: x["pages"][0]["repositories"][0].update(private=True),
        ),
        (
            "negative_size",
            "invalid_projected_repository",
            lambda x: x["pages"][0]["repositories"][0].update(size=-1),
        ),
        (
            "bool_size",
            "invalid_projected_repository",
            lambda x: x["pages"][0]["repositories"][0].update(size=True),
        ),
        (
            "raw_name_rejected",
            "invalid_projected_repository",
            lambda x: x["pages"][0]["repositories"][0].update(full_name="synthetic-not-projected"),
        ),
        (
            "duplicate_observed_id",
            "duplicate_observed_id",
            lambda x: x["pages"][1]["repositories"].append(
                copy.deepcopy(x["pages"][0]["repositories"][0])
            ),
        ),
        (
            "raw_token_rejected",
            "invalid_capture_schema",
            lambda x: x.update(token="synthetic-not-a-token"),
        ),
    ]
    auth_after_page = copy.deepcopy(full)
    auth_after_page["principal"]["observed_at"] = utc(START + dt.timedelta(seconds=2))
    f.expect(a, auth_after_page, "page_before_principal")
    names.append("principal_witness_after_first_page")
    for label, reason, change in negatives:
        data = copy.deepcopy(full)
        change(data)
        f.expect(a, data, reason)
        names.append(label)
    for label, reason, change in (
        ("unapproved_scope", "invalid_expected_scope", lambda x: x.update(approved=False)),
        ("wrong_expected_count", "invalid_expected_count", lambda x: x.update(expected_count=99)),
        (
            "wrong_private_count",
            "invalid_expected_private_count",
            lambda x: x.update(expected_private_count=0),
        ),
        (
            "duplicate_expected_id",
            "duplicate_expected_id",
            lambda x: x["expected_repositories"][1].update(id=11),
        ),
        (
            "approval_expired_at_completion",
            "approval_not_current",
            lambda x: x.update(expires_at=full["completed_at"]),
        ),
        ("non_user_owner", "invalid_expected_scope", lambda x: x.update(owner_type="Organization")),
        (
            "owner_scope_filter",
            "invalid_expected_scope",
            lambda x: x.update(scope="OWNER_PUBLIC_ONLY"),
        ),
    ):
        altered = copy.deepcopy(a)
        change(altered)
        data = copy.deepcopy(full)
        data["approval_sha256"] = receipt_digest(altered)
        f.expect(altered, data, reason)
        names.append(label)
    f.expect(a, encoded(full).replace(b'"size":10', b'"size":1e999', 1), "invalid_json_number")
    names.append("strict_numeric_parser_reused")
    f.expect(a, b'{"schema_version":1,"schema_version":1}', "duplicate_json_key")
    names.append("duplicate_json_reused")
    f.expect(a, full, "approval_capture_alias", alias=True)
    names.append("independent_input_files")
    for label, field, value in (
        ("approval_source_class", "source", SOURCE | {"auth_source": "other"}),
        ("approval_query_scope", "query", QUERY | {"affiliation": "collaborator"}),
    ):
        altered = copy.deepcopy(a)
        altered[field] = value
        data = copy.deepcopy(full)
        data["approval_sha256"] = receipt_digest(altered)
        f.expect(altered, data, "invalid_expected_scope")
        names.append(label)
    oversized = copy.deepcopy(full)
    oversized["pages"] = [copy.deepcopy(full["pages"][0]) for _ in range(21)]
    f.expect(a, oversized, "page_limit")
    names.append("bounded_page_count")
    oversized = copy.deepcopy(full)
    oversized["pages"][0]["repositories"] = [repo(i, "public", 0) for i in range(1, 102)]
    f.expect(a, oversized, "invalid_page_rows")
    names.append("bounded_page_rows")
    too_many = expected_scope([(i, "public") for i in range(1, 2002)])
    f.expect(too_many, full, "invalid_expected_count")
    names.append("bounded_expected_id_count")
    f.expect(b" " * (256 * 1024 + 1), full, "input_size_limit")
    names.append("bounded_approval_bytes")
    f.expect(a, b" " * (2 * 1024 * 1024 + 1), "input_size_limit")
    names.append("bounded_capture_bytes")
    f.expect(a, full, optimized=True)
    names.append("optimized_exact_scope")
    return names, a, full, one


def model(f):
    m = runpy.run_path(str(REPORT))
    states = (None, "public", "private")
    accepted = 0
    worlds = 0
    for values in itertools.product(states, repeat=6):
        left, right = values[:3], values[3:]
        expected = {i + 1: v for i, v in enumerate(left) if v is not None}
        inventory = {
            i + 1: repo(i + 1, v, (i + 1) * 10) for i, v in enumerate(right) if v is not None
        }
        result = m["reconcile"](expected, inventory)
        # Independent tuple-by-position reference rather than ID-map subtraction.
        exact_match = left == right
        missing = sum(a is not None and b is None for a, b in zip(left, right, strict=True))
        missing_private = sum(
            a == "private" and b is None for a, b in zip(left, right, strict=True)
        )
        extras = sum(a is None and b is not None for a, b in zip(left, right, strict=True))
        drift = sum(
            a is not None and b is not None and a != b for a, b in zip(left, right, strict=True)
        )
        expected_total = (
            sum((i + 1) * 10 for i, v in enumerate(right) if v is not None) if exact_match else None
        )
        need(
            (result["status"] == "FIXTURE_SCOPE_RECONCILED") == exact_match
            and result["missing_expected_count"] == missing
            and result["missing_expected_private_count"] == missing_private
            and result["unexpected_count"] == extras
            and result["visibility_drift_count"] == drift
            and result["observed_total_reported_kb"] == expected_total,
            "bounded scope oracle",
        )
        accepted += exact_match
        worlds += 1
    need(worlds == 729 and accepted == 27, "scope nonvacuity")
    a = expected_scope(SPEC)
    valid = capture(a, ROWS)
    instant = dt.datetime.fromisoformat(valid["completed_at"].replace("Z", "+00:00"))
    anchor_worlds = 0
    for days in (7, 30):
        req = {"comparison_at": utc(instant + dt.timedelta(days=days)), "window_days": days}
        for offset, want in ((-1, False), (0, True), (1, False)):
            current = capture(a, ROWS, anchor=req, offset=offset)
            f.write(a, current)
            r = m["run"](f.approval, f.capture)
            need(
                r["synthetic_anchor_match"] is want
                and (r["status"] == "FIXTURE_SCOPE_RECONCILED") is want,
                "bounded exact anchor oracle",
            )
            anchor_worlds += 1
    return {
        "scope_worlds": worlds,
        "scope_admitted": accepted,
        "scope_refused": worlds - accepted,
        "anchor_worlds": anchor_worlds,
        "FP": 0,
        "FN": 0,
    }


def mutations(f, a, full, subset):
    text = REPORT.read_text(encoding="utf-8")
    # Mutants reside in the synthetic fixture directory, so copy the exact
    # unchanged trusted P1 helper they import. No real data copied.
    helper = REPORT.with_name("report-repository-size-history.py")
    (f.root / helper.name).write_bytes(helper.read_bytes())
    killed = []

    def mutant(name, old, new):
        need(text.count(old) == 1, "mutation anchor " + name)
        p = f.root / (name + ".py")
        p.write_text(text.replace(old, new, 1), encoding="utf-8")
        return p

    cases = []
    cases.append(("skip_scope_reconcile", "if absent or extra or drift:", "if False:", subset))
    nonowner = copy.deepcopy(full)
    nonowner["pages"][0]["repositories"][0]["owner"]["id"] = 999
    cases.append(("skip_owner_id", 'owner["id"] == approval["owner_id"]', "True", nonowner))
    bad_source = copy.deepcopy(full)
    bad_source["source"]["auth_source"] = "github_actions_token"
    cases.append(
        (
            "skip_source_class",
            'need(raw["source"] == SOURCE, "unverified_source_class")',
            'need(True, "unverified_source_class")',
            bad_source,
        )
    )
    auth = copy.deepcopy(full)
    auth["principal"]["id"] = 999
    cases.append(("skip_principal_id", 'principal["id"] == approval["owner_id"]', "True", auth))
    unknown = copy.deepcopy(full)
    unknown["pages"][-1]["link_next"]["observed"] = False
    cases.append(("skip_link_observed", 'link["observed"] is True', "True", unknown))
    truncated = copy.deepcopy(full)
    truncated["pages"][-1]["link_next"]["next_page"] = 4
    cases.append(("skip_terminal_link", "last and nxt is None", "last", truncated))
    wrong_bind = copy.deepcopy(full)
    wrong_bind["approval_sha256"] = "0" * 64
    cases.append(
        ("skip_approval_binding", 'raw["approval_sha256"] == digest(approval)', "True", wrong_bind)
    )
    q = copy.deepcopy(full)
    q["pages"][0]["query"]["affiliation"] = "collaborator"
    cases.append(("skip_owner_affiliation", 'page["query"] == QUERY', "True", q))
    dupe = copy.deepcopy(full)
    dupe["pages"][1]["repositories"].append(copy.deepcopy(dupe["pages"][0]["repositories"][0]))
    cases.append(
        (
            "skip_duplicate_observed",
            'need(repo["id"] not in inventory, "duplicate_observed_id")',
            'need(True, "duplicate_observed_id")',
            dupe,
        )
    )
    late = copy.deepcopy(full)
    t = dt.datetime.fromisoformat(full["completed_at"].replace("Z", "+00:00"))
    late["anchor_request"] = {
        "comparison_at": utc(t + dt.timedelta(days=7, seconds=-1)),
        "window_days": 7,
    }
    cases.append(("skip_exact_anchor", "if completed != requested:", "if False:", late))
    auth_after_page = copy.deepcopy(full)
    auth_after_page["principal"]["observed_at"] = utc(START + dt.timedelta(seconds=2))
    cases.append(
        (
            "skip_principal_temporal_binding",
            'need(instant(raw["principal"]["observed_at"]) <= received, "page_before_principal")',
            'need(True, "page_before_principal")',
            auth_after_page,
        )
    )
    for name, old, new, value in cases:
        code, base = f.invoke(a, value)
        need(code == 2 and base["status"] == "UNVERIFIED", "baseline negative " + name)
        bad = mutant(name, old, new)
        code, r = f.invoke(a, value, program=bad)
        need(
            code == 0 and r["status"] == "FIXTURE_SCOPE_RECONCILED",
            f"mutant not demonstrated {name}: {r}",
        )
        killed.append(name)
    return killed


def benchmark(f):
    spec = [(i, "private" if i % 2 == 0 else "public") for i in range(1, 2001)]
    a = expected_scope(spec)
    data = capture(a, [repo(i, v, i % 5) for i, v in spec])
    start = time.perf_counter()
    r = f.expect(a, data)
    elapsed = time.perf_counter() - start
    need(
        r["observed_count"] == 2000
        and r["observed_private_count"] == 1000
        and len(data["pages"]) == 20,
        "bound witness",
    )
    return {
        "rows": 2000,
        "pages": 20,
        "approval_bytes": len(encoded(a)),
        "capture_bytes": len(encoded(data)),
        "seconds": round(elapsed, 4),
    }


def main():
    start = time.perf_counter()
    with tempfile.TemporaryDirectory(prefix="inventory-readiness-synthetic-") as temp:
        f = Fixture(Path(temp))
        names, a, full, subset = controls(f)
        killed = mutations(f, a, full, subset)
        model_receipt = model(f)
        bench = benchmark(f)
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "controls": names,
                    "count": len(names),
                    "mutants": killed,
                    "model": model_receipt,
                    "benchmark": bench,
                    "platform": sys.platform,
                    "python": sys.version.split()[0],
                    "seconds": round(time.perf_counter() - start, 3),
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
