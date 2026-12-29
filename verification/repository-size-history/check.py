"""Native synthetic P1 history replay, bounded independent oracle, fault/mutation controls."""

import copy
import datetime as dt
import hashlib
import itertools
import json
import os
import runpy
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
REPORT = ROOT / "scripts/report-repository-size-history.py"
P0 = ROOT / "scripts/report-repository-size.py"
START = dt.datetime(2026, 1, 1, 12, tzinfo=dt.UTC)


def need(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def stamp(day, second=0):
    return (START + dt.timedelta(days=day, seconds=second)).isoformat().replace("+00:00", "Z")


def row(i, size, *, archive=False, visibility="public", name=None):
    return {
        "id": i,
        "owner_id": 123,
        "name": "synthetic-repo-" + (name or str(i)),
        "size_kb": size,
        "archived": archive,
        "visibility": visibility,
    }


def payload(day, rows, *, second=0, chunk=100, source="synthetic:fixture", sc=None):
    chunks = [copy.deepcopy(rows[i : i + chunk]) for i in range(0, len(rows), chunk)] or [[]]
    return {
        "schema_version": 1,
        "mode": "SYNTHETIC_FIXTURE",
        "pages": [
            {
                "page": i + 1,
                "next_page": i + 2 if i + 1 < len(chunks) else None,
                "source": source,
                "owner_id": 123,
                "scope": sc or {"visibility": "all", "archived": "all"},
                "unit": "github_reported_kb_decimal",
                "observed_at": stamp(day, second),
                "total_count": len(rows),
                "repositories": part,
            }
            for i, part in enumerate(chunks)
        ],
    }


def encode(value):
    # Independent serialization of the documented canonical envelope.
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "ascii"
    )


def receipt(path):
    raw = json.loads(path.read_bytes())
    need(
        hashlib.sha256(encode(raw["payload"])).hexdigest() == raw["sha256"],
        "independent store digest",
    )
    return raw["payload"]


def output_keys(value):
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from output_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from output_keys(child)


class Fixture:
    def __init__(self, root):
        self.root = root
        self.file = root / "fixture.json"

    def store(self, name):
        p = self.root / ("synthetic-size-history-" + name)
        p.mkdir(mode=0o700)
        return p

    def write(self, value):
        if isinstance(value, bytes):
            self.file.write_bytes(value)
        else:
            self.file.write_text(json.dumps(value), encoding="utf-8")
        return self.file

    def invoke(self, value, store, program=REPORT, optimized=False):
        self.write(value)
        args = [sys.executable, "-I", "-B"]
        if optimized:
            args.append("-O")
        p = subprocess.run(
            [*args, str(program), "--fixture", str(self.file), "--store", str(store)],
            capture_output=True,
            timeout=120,
            check=False,
        )
        need(p.stderr == b"", "unexpected CLI stderr or traceback")
        try:
            result = json.loads(p.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("machine JSON missing") from exc
        forbidden = {
            "id",
            "repository_id",
            "owner_id",
            "name",
            "name_digest",
            "repositories",
            "source",
            "scope",
        }
        need(
            result["blocking_authority"] is False
            and "synthetic-repo-" not in p.stdout.decode()
            and not (forbidden & set(output_keys(result))),
            "privacy/authority",
        )
        return p.returncode, result

    def expect(self, value, store, status, reason=None, **kwargs):
        rc, r = self.invoke(value, store, **kwargs)
        need(
            r["status"] == status and rc == (2 if status == "UNVERIFIED" else 0),
            f"unexpected state {r}",
        )
        if reason is not None:
            need(r["reason"] == reason, f"expected {reason} got {r}")
        return r


def scenarios(f):
    names = []
    s = f.store("scenarios")
    a = [
        row(1, 100),
        row(2, 50, visibility="private"),
        row(3, 0, archive=True),
        row(4, 100),
        row(5, 50),
        row(6, 100),
        row(7, 200),
        row(8, 20),
    ]
    b = [
        row(1, 25100, name="renamed"),
        row(3, 30000, archive=True),
        row(4, 0, visibility="private"),
        row(5, 50),
        row(6, 25099),
        row(7, 25201),
        row(8, 20, archive=True),
        row(9, 0),
    ]
    c = [
        row(1, 100100),
        row(2, 50, visibility="private"),
        row(3, 0),
        row(4, 100099),
        row(5, 100051),
        row(7, 100),
        row(8, 20, archive=True),
        row(10, 0),
    ]
    p0 = payload(0, a, chunk=3)
    p7 = payload(7, b, chunk=3)
    p30 = payload(30, c, chunk=3)
    r = f.expect(p0, s, "RECORDED")
    need(
        r["growth"]["7d"]["status"] == "UNVERIFIED"
        and r["growth"]["30d"]["aggregate_signed_delta_kb"] is None
        and r["zero_size_count"] == 1,
        "first missing anchors",
    )
    names.append("first_complete_multi_page")
    file = s / "history.json"
    golden = file.read_bytes()
    stored = receipt(file)
    need(
        stored["generation"] == 1
        and b"synthetic-repo-" not in golden
        and all(
            "name_digest" in x and "name" not in x for x in stored["snapshots"][0]["repositories"]
        ),
        "private normalized rows",
    )
    names.append("hashed_name_storage_and_aggregate_output")
    r = f.expect(p0, s, "UNCHANGED")
    need(r["generation"] == 1 and file.read_bytes() == golden, "idempotent lost ACK replay")
    names.append("same_observation_idempotent")
    # Same normalized content with re-ordered rows/pages must not create a revision.
    r = f.expect(payload(0, list(reversed(a)), chunk=2), s, "UNCHANGED")
    need(file.read_bytes() == golden, "pagination reordering changed identity")
    names.append("page_partition_order_independent")
    for label, bad, reason in [
        (
            "partial_terminal_chain",
            {"schema_version": 1, "mode": "SYNTHETIC_FIXTURE", "pages": p7["pages"][:-1]},
            "incomplete_page_chain",
        ),
        ("partial_declared_total", payload(7, b[:-1]) | {}, ""),  # corrected declaration below
        ("date_only", payload(7, b), "invalid_observation_utc"),
        ("offset_time", payload(7, b), "invalid_observation_utc"),
        ("duplicate_id", payload(7, b + [row(1, 8, name="other")]), "duplicate_repository_id"),
        (
            "duplicate_name",
            payload(7, b + [row(999, 8, name="renamed")]),
            "duplicate_repository_name",
        ),
        ("foreign_owner", payload(7, b), "invalid_repository_row"),
        ("bool_size", payload(7, b), "invalid_repository_row"),
        ("wrong_unit", payload(7, b), "invalid_source_owner_unit"),
        ("real_marker", payload(7, b), "invalid_fixture_schema"),
        ("actual_name", payload(7, b), "invalid_synthetic_name"),
        (
            "out_of_scope",
            payload(7, b, sc={"visibility": "public", "archived": "all"}),
            "repository_outside_scope",
        ),
        ("page_drift", payload(7, b, chunk=3), "page_drift"),
        ("wrong_sequence", payload(7, b, chunk=3), "page_sequence"),
        ("empty_nonterminal", payload(7, b, chunk=3), "invalid_page_rows"),
        (
            "different_history_scope",
            payload(7, b, source="synthetic:other"),
            "history_scope_mismatch",
        ),
        ("same_day_conflict", payload(0, a, second=1), "nonmonotonic_or_conflicting_observation"),
    ]:
        if label == "partial_declared_total":
            bad["pages"][0]["total_count"] = len(b)
            reason = "incomplete_total_count"
        elif label == "date_only":
            bad["pages"][0]["observed_at"] = "2026-01-08"
        elif label == "offset_time":
            bad["pages"][0]["observed_at"] = "2026-01-08T12:00:00+00:00"
        elif label == "foreign_owner":
            bad["pages"][0]["repositories"][0]["owner_id"] = 456
        elif label == "bool_size":
            bad["pages"][0]["repositories"][0]["size_kb"] = True
        elif label == "wrong_unit":
            bad["pages"][0]["unit"] = "bytes"
        elif label == "real_marker":
            bad["mode"] = "REAL"
        elif label == "actual_name":
            bad["pages"][0]["repositories"][0]["name"] = "real-name"
        elif label == "page_drift":
            bad["pages"][1]["observed_at"] = stamp(7, 1)
        elif label == "wrong_sequence":
            bad["pages"][1]["page"] = 3
        elif label == "empty_nonterminal":
            bad["pages"][0]["repositories"] = []
        f.expect(bad, s, "UNVERIFIED", reason)
        need(file.read_bytes() == golden, label + " changed sound snapshot")
        names.append(label)
    f.expect(b'{"schema_version":1,"schema_version":1}', s, "UNVERIFIED", "duplicate_json_key")
    need(file.read_bytes() == golden, "duplicate JSON mutated")
    names.append("duplicate_json")
    f.expect(b" " * (2 * 1024 * 1024 + 1), s, "UNVERIFIED", "input_size_limit")
    need(file.read_bytes() == golden, "oversize input mutated")
    names.append("bounded_input_size")
    raw = encode(p7)
    need(raw.count(b'"size_kb":25100') == 1, "numeric input anchor")
    for label, token in (
        ("input_fractional_number", b"1.5"),
        ("input_integral_float", b"25100.0"),
        ("input_finite_exponent", b"251e2"),
        ("input_overflow_exponent", b"1e999"),
    ):
        bad = raw.replace(b'"size_kb":25100', b'"size_kb":' + token, 1)
        f.expect(bad, s, "UNVERIFIED", "invalid_json_number")
        need(
            file.read_bytes() == golden and not (s / "history.lock").exists(),
            "numeric input modified sound snapshot",
        )
        names.append(label)
    r = f.expect(p7, s, "RECORDED")
    g = r["growth"]["7d"]
    expected = {
        "status": "COMPARED",
        "comparable_count": 7,
        "new_to_scope_count": 1,
        "not_observed_count": 1,
        "renamed_count": 1,
        "archive_changed_count": 1,
        "visibility_changed_count": 1,
        "aggregate_signed_delta_kb": 104900,
        "negative_delta_count": 1,
        "zero_delta_count": 2,
        "positive_delta_count": 4,
        "active_review_eligible_count": 5,
        "archived_review_excluded_count": 2,
        "review_count": 2,
    }
    need(all(g[k] == v for k, v in expected.items()), "7d independent literal oracle " + str(g))
    names.append("exact_7d_signed_rename_archive_visibility_absence")
    r = f.expect(p30, s, "RECORDED")
    g = r["growth"]["30d"]
    expected = {
        "status": "COMPARED",
        "comparable_count": 7,
        "new_to_scope_count": 1,
        "not_observed_count": 1,
        "archive_changed_count": 2,
        "aggregate_signed_delta_kb": 299900,
        "negative_delta_count": 1,
        "zero_delta_count": 3,
        "positive_delta_count": 3,
        "review_count": 2,
        "active_review_eligible_count": 6,
        "archived_review_excluded_count": 1,
    }
    need(all(g[k] == v for k, v in expected.items()), "30d independent literal oracle " + str(g))
    need(r["growth"]["7d"]["status"] == "UNVERIFIED", "missing anchor not verified")
    names.append("exact_30d_boundary_and_missing_7d")
    golden = file.read_bytes()
    f.expect(p7, s, "UNVERIFIED", "nonmonotonic_or_conflicting_observation")
    need(file.read_bytes() == golden, "out-of-order mutated")
    names.append("out_of_order_preserves_history")
    f.expect(payload(37, c), s, "RECORDED")
    r = f.expect(payload(37, c), s, "UNCHANGED", optimized=True)
    need(
        r["growth"]["7d"]["status"] == "COMPARED"
        and r["growth"]["30d"]["status"] == "COMPARED"
        and r["growth"]["7d"]["zero_delta_count"] == len(c),
        "both exact anchors",
    )
    names.append("both_anchors_and_optimized")
    time_store = f.store("timestamp")
    f.expect(p0, time_store, "RECORDED")
    r = f.expect(payload(7, b, second=1), time_store, "RECORDED")
    need(r["growth"]["7d"]["status"] == "UNVERIFIED", "date-only anchor admitted")
    names.append("exact_utc_anchor_not_calendar_only")
    empty = f.store("empty")
    r = f.expect(payload(0, []), empty, "RECORDED")
    need(r["repository_count"] == 0 and r["total_reported_kb"] == 0, "complete empty not zero")
    r = f.expect(payload(7, [row(99, 0)]), empty, "RECORDED")
    need(
        r["growth"]["7d"]["status"] == "UNVERIFIED_NO_COMMON_IDS"
        and r["growth"]["7d"]["aggregate_signed_delta_kb"] is None,
        "no common IDs",
    )
    names.append("complete_empty_and_no_common")
    return names, p0, p7


def storage(f, p0, p7):
    names = []
    s = f.store("fault")
    f.expect(p0, s, "RECORDED")
    target = s / "history.json"
    golden = target.read_bytes()
    m = runpy.run_path(str(REPORT))
    file = f.write(p7)
    with patch.object(m["os"], "replace", side_effect=OSError("synthetic precommit failure")):
        try:
            m["run"](file, s)
        except OSError:
            pass
        else:
            raise RuntimeError("injected replace failure not observed")
    need(
        target.read_bytes() == golden and {p.name for p in s.iterdir()} == {"history.json"},
        "atomic failed write not preserved",
    )
    names.append("injected_atomic_replace_failure")
    # fsync is an earlier write boundary; no replace should occur on its failure.
    with patch.object(m["os"], "fsync", side_effect=OSError("synthetic fsync failure")):
        try:
            m["run"](file, s)
        except OSError:
            pass
        else:
            raise RuntimeError("injected fsync failure not observed")
    need(
        target.read_bytes() == golden and {p.name for p in s.iterdir()} == {"history.json"},
        "atomic failed fsync not preserved",
    )
    names.append("injected_fsync_failure")
    # Exercise the actual size guard at a synthetic injectable bound.
    with patch.dict(m["run"].__globals__, {"MAX_STORE": len(golden) + 10}):
        try:
            m["run"](file, s)
        except m["Unverified"] as e:
            need(str(e) == "store_size_limit", "wrong byte-limit refusal")
        else:
            raise RuntimeError("size limit admitted")
    need(target.read_bytes() == golden, "byte limit changed last sound")
    names.append("injected_store_byte_bound")
    # Cooperating writer lock and crash residue must never be removed by reporter.
    lock = s / "history.lock"
    lock.write_bytes(b"synthetic other writer")
    f.expect(p7, s, "UNVERIFIED", "store_busy")
    need(
        lock.read_bytes() == b"synthetic other writer" and target.read_bytes() == golden,
        "busy lock changed",
    )
    lock.unlink()
    names.append("busy_lock_preserved")
    orphan = s / ".history-synthetic.tmp"
    orphan.write_bytes(b"synthetic crash residue")
    f.expect(p7, s, "UNVERIFIED", "unexpected_store_file")
    need(
        orphan.read_bytes() == b"synthetic crash residue" and target.read_bytes() == golden,
        "orphan changed",
    )
    orphan.unlink()
    names.append("crash_residue_preserved")
    corrupt = f.store("corrupt")
    bad = json.loads(golden)
    bad["sha256"] = "0" * 64
    corrupted = encode(bad) + b"\n"
    (corrupt / "history.json").write_bytes(corrupted)
    f.expect(p7, corrupt, "UNVERIFIED", "store_digest_mismatch")
    need((corrupt / "history.json").read_bytes() == corrupted, "corrupt history rewritten")
    names.append("corrupt_digest_preserved")
    # Prior exact failure: default JSON float parser converted this lexical
    # exponent to infinity, breaking canonical hashing before validation.
    need(golden.count(b'"generation":1') == 1, "overflow store anchor")
    overflow = golden.replace(b'"generation":1', b'"generation":1e999', 1)
    (corrupt / "history.json").write_bytes(overflow)
    f.expect(p7, corrupt, "UNVERIFIED", "invalid_json_number")
    need(
        (corrupt / "history.json").read_bytes() == overflow
        and {p.name for p in corrupt.iterdir()} == {"history.json"},
        "overflow store changed bytes or lock",
    )
    names.append("stored_overflow_exponent_preserved_no_stderr")
    # Re-sealed invalid stored snapshot must still refuse semantic inconsistency.
    bad = json.loads(golden)
    bad["payload"]["snapshots"][0]["repositories"][0]["size_kb"] = -1
    bad["sha256"] = hashlib.sha256(encode(bad["payload"])).hexdigest()
    malformed = encode(bad) + b"\n"
    (corrupt / "history.json").write_bytes(malformed)
    f.expect(p7, corrupt, "UNVERIFIED", "invalid_repository_row")
    need((corrupt / "history.json").read_bytes() == malformed, "invalid stored row rewritten")
    names.append("resealed_invalid_history_preserved")
    # Synthetic Git marker, not an actual user checkout.
    git_root = f.root / "synthetic-git"
    git_root.mkdir()
    (git_root / ".git").mkdir()
    git_store = git_root / "synthetic-size-history-rejected"
    git_store.mkdir(mode=0o700)
    f.expect(p0, git_store, "UNVERIFIED", "store_inside_git")
    need(not list(git_store.iterdir()), "inside Git store mutated")
    names.append("outside_git_refusal")
    lexical = f.store("lexical-target")
    intermediate = f.root / "lexical-parent"
    intermediate.mkdir()
    f.expect(p0, intermediate / ".." / lexical.name, "UNVERIFIED", "ambiguous_store_path")
    need(not list(lexical.iterdir()), "lexically normalized store was touched")
    names.append("lexical_parent_refusal")
    if os.name != "nt":
        alias = f.root / "synthetic-git-alias"
        alias.symlink_to(git_root, target_is_directory=True)
        f.expect(p0, alias / git_store.name, "UNVERIFIED", "invalid_store_directory")
        need(not list(git_store.iterdir()), "resolved ancestry alias mutated")
        names.append("resolved_git_ancestry_alias_refusal")
        # Actual raw alias/../ resolution differs from pre-resolve abspath:
        # raw path reaches a store inside the Git marker, lexical path outside.
        outside = f.store("rejected")
        deeper = git_root / "deeper"
        deeper.mkdir()
        deep_alias = f.root / "synthetic-git-deep-alias"
        deep_alias.symlink_to(deeper, target_is_directory=True)
        ambiguous = deep_alias / ".." / git_store.name
        need(
            ambiguous.resolve() == git_store.resolve()
            and Path(os.path.abspath(ambiguous)) == outside.resolve(),
            "POSIX alias/parent independent path witness",
        )
        f.expect(p0, ambiguous, "UNVERIFIED", "ambiguous_store_path")
        need(
            not list(outside.iterdir()) and not list(git_store.iterdir()),
            "alias/parent selected an unexpected store",
        )
        names.append("resolved_alias_parent_refusal")
    if os.name != "nt":
        public = f.store("nonprivate")
        public.chmod(0o755)
        f.expect(p0, public, "UNVERIFIED", "store_not_private_mode")
        names.append("posix_private_mode_refusal")
    # Competing independent CLI processes cannot both record different content
    # for one observation. They may serialize or see the exclusive lock busy.
    competing = f.store("competing")
    paths = [f.root / "writer-a.json", f.root / "writer-b.json"]
    for size, path in zip((1, 2), paths, strict=True):
        path.write_bytes(encode(payload(0, [row(1, size)])))
    writers = [
        subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-B",
                str(REPORT),
                "--fixture",
                str(path),
                "--store",
                str(competing),
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for path in paths
    ]
    try:
        outputs = [json.loads(w.communicate(timeout=120)[0]) for w in writers]
    finally:
        for writer in writers:
            if writer.poll() is None:
                writer.kill()
                writer.communicate()
    need(sorted(w.returncode for w in writers) == [0, 2], "competing writer exit codes")
    need(
        sorted(r["status"] for r in outputs) == ["RECORDED", "UNVERIFIED"],
        "competing writer result",
    )
    loser = next(r for r in outputs if r["status"] == "UNVERIFIED")
    need(
        loser["reason"] in {"store_busy", "nonmonotonic_or_conflicting_observation"},
        "competing writer unspecified refusal",
    )
    hist = receipt(competing / "history.json")
    need(
        hist["generation"] == 1
        and len(hist["snapshots"]) == 1
        and hist["snapshots"][0]["repositories"][0]["size_kb"] in {1, 2}
        and {p.name for p in competing.iterdir()} == {"history.json"},
        "competing writer store integrity",
    )
    names.append("competing_conflicting_writers")
    retention = f.store("retention")
    for day in range(42):
        r = f.expect(payload(day, [row(1, day)]), retention, "RECORDED")
    hist = receipt(retention / "history.json")
    need(
        r["generation"] == 42
        and r["retained_count"] == 40
        and len(hist["snapshots"]) == 40
        and hist["snapshots"][0]["observed_at"] == stamp(2)
        and hist["snapshots"][-1]["observed_at"] == stamp(41),
        "daily retention",
    )
    names.append("actual_42_day_retention")
    return names


def model(m):
    # Independent P0 thresholds, expected values from owner specification.
    limits = runpy.run_path(str(P0))["LIMITS"]
    need(
        (limits["growth_7d_review_kb"], limits["growth_30d_review_kb"]) == (25000, 100000),
        "P0 threshold drift",
    )
    worlds = 0
    for days, T in ((7, 25000), (30, 100000)):
        states = (None, 0, T, T + 1)
        for assignment in itertools.product(states, repeat=6):
            left, right = assignment[:3], assignment[3:]
            old = m["normalize"](
                payload(
                    0, [row(i + 1, n, archive=i == 2) for i, n in enumerate(left) if n is not None]
                )
            )
            current = m["normalize"](
                payload(
                    days,
                    [row(i + 1, n, archive=i == 2) for i, n in enumerate(right) if n is not None],
                )
            )
            result = m["compare"](current, old, days)
            # Index-aligned literal oracle, unlike OID/id map implementation.
            count = 0
            joined = 0
            missing = 0
            added = 0
            reviewed = 0
            for i, (a, b) in enumerate(zip(left, right, strict=True)):
                if a is None:
                    added += b is not None
                elif b is None:
                    missing += 1
                else:
                    count += 1
                    joined += b - a
                    reviewed += i != 2 and b - a >= T
            need(
                result["comparable_count"] == count
                and result["new_to_scope_count"] == added
                and result["not_observed_count"] == missing
                and result["aggregate_signed_delta_kb"] == (joined if count else None)
                and result["review_count"] == (reviewed if count else None)
                and result["status"] == ("COMPARED" if count else "UNVERIFIED_NO_COMMON_IDS"),
                "bounded comparison oracle",
            )
            worlds += 1
    retention_worlds = 0
    for bits in itertools.product((False, True), repeat=6):
        days = [d for d, b in zip((0, 7, 30, 39, 40, 41), bits, strict=True) if b]
        history = None
        for day in days:
            current = m["normalize"](payload(day, []))
            history, status = m["next_history"](history, current)
            need(status == "RECORDED", "bounded retention admission")
            expected = [stamp(d) for d in days if day - 39 <= d <= day]
            need([s["observed_at"] for s in history["snapshots"]] == expected, "retention oracle")
        retention_worlds += 1
    return {"comparison_worlds": worlds, "retention_worlds": retention_worlds, "FP": 0, "FN": 0}


def mutations(f, p0, p7):
    text = REPORT.read_text(encoding="utf-8")
    killed = []

    def mutant(name, old, new):
        need(text.count(old) == 1, "mutation anchor " + name)
        path = f.root / (name + ".py")
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        return path

    # Real entrypoint negative inputs must be wrongly recorded by their mutant.
    drift = copy.deepcopy(p7)
    drift["pages"][1]["observed_at"] = stamp(7, 1)
    partial = copy.deepcopy(p7)
    for page in partial["pages"]:
        page["total_count"] += 1
    duplicate = payload(7, [row(1, 0), row(1, 1, name="other")])
    for name, old, new, value in (
        (
            "page_drift",
            'need(current == expected_meta and page["total_count"] == expected_total, '
            '"page_drift")',
            'need(True, "page_drift")',
            drift,
        ),
        (
            "incomplete_total",
            'need(len(rows) == expected_total, "incomplete_total_count")',
            'need(True, "incomplete_total_count")',
            partial,
        ),
        (
            "duplicate_id",
            'need(len({r["id"] for r in rows}) == len(rows), "duplicate_repository_id")',
            'need(True, "duplicate_repository_id")',
            duplicate,
        ),
    ):
        bad = mutant(name, old, new)
        s = f.store("mutant-" + name.replace("_", "-"))
        rc, r = f.invoke(value, s, program=bad)
        need(rc == 0 and r["status"] == "RECORDED", f"mutant not demonstrated {name}: {r}")
        killed.append(name)
    real = runpy.run_path(str(REPORT))
    old = real["normalize"](payload(0, [row(1, 0)]))
    current = real["normalize"](payload(7, [row(1, 25000)]))
    wrong_time = real["normalize"](payload(0, [row(1, 0)], second=1))
    bad = runpy.run_path(
        str(mutant("exact_anchor", 'or previous["observed_at"] != anchor', "or False"))
    )
    need(
        real["compare"](current, wrong_time, 7)["status"] == "UNVERIFIED"
        and bad["compare"](current, wrong_time, 7)["status"] == "COMPARED",
        "anchor mutation",
    )
    killed.append("exact_anchor")
    bad = runpy.run_path(
        str(mutant("inclusive_threshold", "deltas[i] >= threshold", "deltas[i] > threshold"))
    )
    need(
        real["compare"](current, old, 7)["review_count"] == 1
        and bad["compare"](current, old, 7)["review_count"] == 0,
        "threshold mutation",
    )
    killed.append("inclusive_threshold")
    bad = runpy.run_path(
        str(
            mutant(
                "retention_date",
                "s for s in snapshots if (now.date() - "
                'instant(s["observed_at"]).date()).days < KEEP_DAYS',
                "s for s in snapshots if (now.date() - "
                'instant(s["observed_at"]).date()).days <= KEEP_DAYS',
            )
        )
    )
    first, _ = real["next_history"](None, old)
    late = real["normalize"](payload(40, []))
    need(
        len(real["next_history"](first, late)[0]["snapshots"]) == 1
        and len(bad["next_history"](first, late)[0]["snapshots"]) == 2,
        "retention mutation",
    )
    killed.append("retention_date")
    bad = runpy.run_path(
        str(
            mutant(
                "direct_write",
                'os.replace(temp, store / "history.json")',
                '(store / "history.json").write_bytes(data)\n'
                '        os.replace(temp, store / "history.json")',
            )
        )
    )
    s = f.store("mutant-atomic")
    f.expect(p0, s, "RECORDED")
    target = s / "history.json"
    golden = target.read_bytes()
    file = f.write(p7)
    with patch.object(bad["os"], "replace", side_effect=OSError("synthetic failure")):
        try:
            bad["run"](file, s)
        except OSError:
            pass
        else:
            raise RuntimeError("atomic mutant no failure")
    need(target.read_bytes() != golden, "atomic mutant did not violate previous state")
    killed.append("direct_write_before_replace")
    # Removing the lexical number gate yields the secondary canonical guard
    # instead: the targeted reason control distinguishes it, but defense in
    # depth still refuses and neither mutates history nor emits stderr.
    decoder = mutant("float_decoder_bypass", "parse_float=invalid_number,", "")
    number_store = f.store("mutant-float")
    f.expect(p0, number_store, "RECORDED")
    target = number_store / "history.json"
    golden = target.read_bytes()
    overflow = golden.replace(b'"generation":1', b'"generation":1e999', 1)
    need(overflow != golden, "overflow mutation anchor")
    target.write_bytes(overflow)
    f.expect(p7, number_store, "UNVERIFIED", "invalid_json_number")
    f.expect(p7, number_store, "UNVERIFIED", "invalid_canonical_json", program=decoder)
    need(
        target.read_bytes() == overflow
        and {p.name for p in number_store.iterdir()} == {"history.json"},
        "float bypass mutation side effects",
    )
    killed.append("float_decoder_bypass_reason_guard")
    lexical_mutant = mutant(
        "lexical_parent_bypass",
        'need(".." not in path.parts, "ambiguous_store_path")',
        'need(True, "ambiguous_store_path")',
    )
    lexical_store = f.store("mutant-lexical")
    parent = f.root / "mutant-lexical-parent"
    parent.mkdir()
    ambiguous = parent / ".." / lexical_store.name
    f.expect(p0, ambiguous, "UNVERIFIED", "ambiguous_store_path")
    need(not list(lexical_store.iterdir()), "baseline lexical refusal mutated")
    f.expect(p0, ambiguous, "RECORDED", program=lexical_mutant)
    need((lexical_store / "history.json").is_file(), "lexical mutant not demonstrated")
    killed.append("lexical_parent_bypass")
    return killed


def benchmark(f):
    s = f.store("benchmark")
    large = payload(
        0,
        [row(i, i % 10, visibility="private" if i % 3 == 0 else "public") for i in range(1, 2001)],
    )
    start = time.perf_counter()
    r = f.expect(large, s, "RECORDED")
    elapsed = time.perf_counter() - start
    need(r["repository_count"] == 2000 and len(large["pages"]) == 20, "max bounds")
    start = time.perf_counter()
    f.expect(large, s, "UNCHANGED")
    replay = time.perf_counter() - start
    f.expect(payload(1, [row(i, 0) for i in range(1, 2002)]), s, "UNVERIFIED", "page_limit")
    return {
        "rows": 2000,
        "pages": 20,
        "fixture_bytes": len(encode(large)),
        "store_bytes": (s / "history.json").stat().st_size,
        "initial_seconds": round(elapsed, 4),
        "idempotent_seconds": round(replay, 4),
    }


def main():
    start = time.perf_counter()
    m = runpy.run_path(str(REPORT))
    with tempfile.TemporaryDirectory(prefix="size-history-proof-") as temp:
        f = Fixture(Path(temp))
        controls, p0, p7 = scenarios(f)
        controls.extend(storage(f, p0, p7))
        killed = mutations(f, p0, p7)
        model_summary = model(m)
        bench = benchmark(f)
        print(
            json.dumps(
                {
                    "status": "PASS",
                    "controls": controls,
                    "count": len(controls),
                    "model": model_summary,
                    "mutants": killed,
                    "benchmark": bench,
                    "posix_private_mode": "tested" if os.name != "nt" else "NOT_APPLICABLE",
                    "python": sys.version.split()[0],
                    "platform": sys.platform,
                    "seconds": round(time.perf_counter() - start, 3),
                },
                sort_keys=True,
            )
        )


if __name__ == "__main__":
    main()
