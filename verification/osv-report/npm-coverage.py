"""Compare frozen npm advisory and lock bytes; never runs the scanner."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import zipfile
import zlib

import report

MAX_ZIP = 512 * 1024 * 1024
MAX_CHECKS = 1_000_000
MAX_MATCHES = 100_000
MAX_VERSION = 128
HEX = re.compile("[0-9a-f]{64}")
STRICT = re.compile(
    r"(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?"
)
SOURCE_PATHS = ("package-lock.json", "./package-lock.json", "/locks/package-lock.json")


class Unsupported(ValueError):
    """A relevant applicability claim cannot be independently decided."""


def semver(raw):
    # Build metadata is outside this narrow evidence contract. Do not coerce.
    m = STRICT.fullmatch(raw) if isinstance(raw, str) and len(raw) <= MAX_VERSION else None
    if not m:
        raise Unsupported("unsupported strict SemVer spelling")
    major, minor, patch, pre = m.groups()
    parts = []
    for item in pre.split(".") if pre is not None else []:
        if item.isdecimal():
            if len(item) > 1 and item[0] == "0":
                raise Unsupported("numeric prerelease with leading zeros")
            parts.append((0, int(item)))
        else:
            parts.append((1, item))
    return int(major), int(minor), int(patch), pre is None, tuple(parts)


def interval(span):
    if not isinstance(span, dict) or span.get("type") != "SEMVER":
        raise Unsupported("non-SemVer range")
    events = span.get("events")
    if (not isinstance(events, list) or len(events) != 2
            or any(not isinstance(e, dict) or len(e) != 1 for e in events)
            or "introduced" not in events[0]):
        raise Unsupported("not a single two-event interval")
    (stop, boundary), = events[1].items()
    if stop not in ("fixed", "last_affected"):
        raise Unsupported("unsupported closing event")
    introduced = events[0]["introduced"]
    lower = None if introduced == "0" else semver(introduced)
    upper = semver(boundary)
    if lower is not None and (lower > upper or (lower == upper and stop == "fixed")):
        raise Unsupported("invalid or empty interval")
    return lower, upper, stop == "last_affected"


def applicability(entry, pins):
    versions, spans = entry.get("versions", []), entry.get("ranges", [])
    if not isinstance(versions, list) or not isinstance(spans, list) or not (versions or spans):
        raise Unsupported("missing or malformed applicability")
    for v in versions:
        semver(v)
    exact = set(versions)
    intervals = [interval(span) for span in spans]
    for v in pins:
        key = semver(v)
        if v in exact or any((lo is None or lo <= key) and (key < hi or (inclusive and key == hi))
                             for lo, hi, inclusive in intervals):
            yield v


def loads(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=report._unique_object,
                      parse_constant=report._reject_constant)


def timestamp(raw):
    if not isinstance(raw, str):
        return False
    try:
        return datetime.fromisoformat(raw).utcoffset() is not None
    except ValueError:
        return False


def advisory_matches(fd, pins):
    for _, v in pins:
        semver(v)
    by_name = {}
    for n, v in pins:
        by_name.setdefault(n, set()).add(v)
    stats = dict(archive_members=0, archive_advisory_ids=0, locked_pairs=len(pins),
                 locked_names=len(by_name), relevant_active_ids=0, relevant_entries=0,
                 relevant_comparisons=0, relevant_withdrawn_ids=0, unresolved_entries=0)
    ids, relevant, withdrawn, matches, ambiguity = set(), set(), set(), set(), set()
    active_npm_seen = False
    with zipfile.ZipFile(fd) as archive:
        members = archive.infolist()
        stats["archive_members"] = len(members)
        if (not members or len(members) > report.MAX_DB_MEMBERS
                or sum(m.file_size for m in members) > report.MAX_DB_EXPANDED
                or len({m.filename for m in members}) != len(members)):
            raise ValueError("archive empty, oversized, or duplicate members")
        for m in members:
            if m.is_dir():
                continue
            with archive.open(m) as stream:
                if not m.filename.endswith(".json"):
                    while stream.read(64 * 1024):
                        pass
                    continue
                if not 0 < m.file_size <= report.MAX_ADVISORY:
                    raise ValueError("invalid advisory byte count")
                data = stream.read(report.MAX_ADVISORY + 1)
                if len(data) != m.file_size:
                    raise ValueError("advisory byte count mismatch")
            record = loads(data)
            key = record.get("id") if isinstance(record, dict) else None
            if (not isinstance(key, str) or not key.strip() or key in ids
                    or not timestamp(record.get("modified"))):
                raise ValueError("invalid or duplicate advisory identity")
            ids.add(key)
            retired = "withdrawn" in record
            if retired and not timestamp(record["withdrawn"]):
                raise ValueError("invalid withdrawal")
            affected = record.get("affected", [])
            if not isinstance(affected, list):
                raise ValueError("invalid affected record list")
            for entry in affected:
                if not isinstance(entry, dict):
                    raise ValueError("invalid affected package record")
                package = entry.get("package")
                if package is None:
                    # OSV permits repository-only GIT entries. Their paths
                    # cannot be mapped to a registry lock identity here.
                    ranges = entry.get("ranges")
                    if (not isinstance(ranges, list) or not ranges
                            or any(not isinstance(x, dict) or x.get("type") != "GIT"
                                   or not isinstance(x.get("repo"), str) or not x["repo"]
                                   for x in ranges)):
                        raise ValueError("invalid repository-only advisory")
                    # No guessed mapping to npm lock pins.
                    continue
                ecosystem, name = (package.get("ecosystem"), package.get("name")) if isinstance(package, dict) else (None, None)
                if not isinstance(ecosystem, str) or not ecosystem or not isinstance(name, str) or not name.strip():
                    raise ValueError("invalid affected identity")
                if ecosystem != "npm":
                    continue
                if retired:
                    if name in by_name:
                        withdrawn.add(key)
                    continue
                if entry.get("versions") or entry.get("ranges"):
                    active_npm_seen = True
                if name not in by_name:
                    if name.lower() in by_name:
                        relevant.add(key)
                        stats["relevant_entries"] += 1
                        stats["unresolved_entries"] += 1
                        ambiguity.add((key, name, "non-exact npm identity"))
                    continue
                relevant.add(key)
                stats["relevant_entries"] += 1
                stats["relevant_comparisons"] += len(by_name[name])
                if stats["relevant_comparisons"] > MAX_CHECKS:
                    raise ValueError("relevant comparison budget exceeded")
                try:
                    matches.update(("npm", name, v, key) for v in applicability(entry, by_name[name]))
                except Unsupported as exc:
                    stats["unresolved_entries"] += 1
                    ambiguity.add((key, name, str(exc)))
                if len(matches) > MAX_MATCHES or len(ambiguity) > MAX_MATCHES:
                    raise ValueError("evidence size budget exceeded")
    if not active_npm_seen:
        raise ValueError("no active npm applicability in archive")
    stats.update(archive_advisory_ids=len(ids), relevant_active_ids=len(relevant),
                 relevant_withdrawn_ids=len(withdrawn), expected_advisory_tuples=len(matches))
    return stats, matches, ambiguity


def receipt_matches(data, pins, engine_exit):
    payload = loads(data)
    if not isinstance(payload, dict) or payload.get("errors"):
        raise ValueError("invalid scanner JSON or reported error")
    rows = payload.get("results")
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise ValueError("expected one scanner result")
    row = rows[0]
    source = row.get("source")
    if not isinstance(source, dict) or source.get("path") not in SOURCE_PATHS:
        raise ValueError("receipt source is not the npm lock")
    if not isinstance(row.get("packages"), list):
        raise ValueError("missing scanner package inventory")
    emitted = {}
    for item in row["packages"]:
        pkg = item.get("package") if isinstance(item, dict) else None
        if not isinstance(pkg, dict) or pkg.get("ecosystem") != "npm":
            raise ValueError("invalid scanner package ecosystem")
        key = pkg.get("name"), pkg.get("version")
        if not all(isinstance(x, str) for x in key) or key not in pins:
            raise ValueError("unexpected scanner package key")
        hits = item.get("vulnerabilities", [])
        if not isinstance(hits, list) or any(not isinstance(a, dict) or not isinstance(a.get("id"), str)
                                            or not a["id"].strip() for a in hits):
            raise ValueError("invalid scanner advisory ID")
        actual = {a["id"] for a in hits}
        if len(actual) != len(hits) or (key in emitted and emitted[key] != actual):
            raise ValueError("duplicate or conflicting scanner advisory evidence")
        emitted[key] = actual
    if set(emitted) != pins:
        raise ValueError("scanner inventory is not exact")
    tuples = {("npm", n, v, a) for (n, v), hits in emitted.items() for a in hits}
    if engine_exit not in (0, 1) or engine_exit != int(bool(tuples)):
        raise ValueError("scanner exit inconsistent with advisory tuples")
    return tuples


def file_sha(data):
    return hashlib.sha256(data).hexdigest()


def verify(lock_bytes, archive, expected_sha, receipt=None, engine_exit=None):
    pins = report.expected_inventory("package-lock.json", lock_bytes)
    if not HEX.fullmatch(expected_sha):
        raise ValueError("expected ZIP SHA256 must be lowercase hex")
    with Path(archive).open("rb") as fd:
        fd.seek(0, 2)
        if not 0 < fd.tell() <= MAX_ZIP:
            raise ValueError("invalid compressed archive size")
        fd.seek(0)
        observed = hashlib.file_digest(fd, "sha256").hexdigest()
        if observed != expected_sha:
            raise ValueError("archive SHA256 does not match expected identity")
        fd.seek(0)
        stats, expected, unknown = advisory_matches(fd, pins)
    evidence = {"scope": "npm lock and supplied archive snapshot only", "archive_sha256": observed,
                "lock_sha256": file_sha(lock_bytes), "counts": stats,
                "expected_tuples": sorted(expected), "unknown": sorted(unknown)}
    if receipt is None:
        evidence["comparison"] = "NOT RUN (NO SCANNER RECEIPT)"
        return evidence, 2
    evidence["receipt_sha256"] = file_sha(receipt)
    evidence["receipt_provenance"] = "UNATTESTED BY THIS TOOL"
    actual = receipt_matches(receipt, pins, engine_exit)
    evidence["scanner_advisory_tuples"] = len(actual)
    evidence["missing_from_scanner"] = sorted(expected - actual)
    evidence["unexpected_in_scanner"] = sorted(actual - expected)
    if unknown or actual != expected:
        evidence["comparison"] = "MISMATCH OR UNSUPPORTED"
        return evidence, 2
    evidence["comparison"] = "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT"
    return evidence, 0


def runner_summary(args):
    """Counts and full digests only; no package IDs, raw JSON, or exceptions."""
    if (not args.receipt or not args.lock_sha256 or not HEX.fullmatch(args.lock_sha256)
            or not args.headers or not args.stderr_file or not args.commit
            or not re.fullmatch(r"[0-9a-f]{40}", args.commit)
            or not args.image or not re.fullmatch(
                r"ghcr\.io/google/osv-scanner:[a-zA-Z0-9._-]+@sha256:[0-9a-f]{64}", args.image)):
        return "NOT VERIFIED (missing runner provenance)", 2
    if args.stderr_file.stat().st_size:
        return "NOT VERIFIED (scanner diagnostics)", 2
    if not report.recent_database(report.bounded_read(args.headers).decode("utf-8"),
                                  datetime.now(timezone.utc)):
        return "NOT VERIFIED (database freshness)", 2
    lock_bytes = report.bounded_read(args.lock)
    if file_sha(lock_bytes) != args.lock_sha256:
        return "NOT VERIFIED (staged lock changed)", 2
    out, code = verify(lock_bytes, args.archive, args.archive_sha256,
                       report.bounded_read(args.receipt), args.engine_exit)
    counts = out["counts"]
    return (f"{out['comparison']}; commit={args.commit}; image={args.image}; "
            f"lock-sha256={out['lock_sha256']}; archive-sha256={out['archive_sha256']}; "
            f"receipt-sha256={out['receipt_sha256']}; archive-ids={counts['archive_advisory_ids']}; "
            f"locked-pairs={counts['locked_pairs']}; relevant-ids={counts['relevant_active_ids']}; "
            f"relevant-comparisons={counts['relevant_comparisons']}; unresolved={counts['unresolved_entries']}; "
            f"expected-tuples={counts['expected_advisory_tuples']}; scanner-tuples={out['scanner_advisory_tuples']}; "
            f"missing={len(out['missing_from_scanner'])}; unexpected={len(out['unexpected_in_scanner'])}", code)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--engine-exit", type=int, choices=(0, 1))
    parser.add_argument("--runner-summary", action="store_true")
    parser.add_argument("--lock-sha256")
    parser.add_argument("--headers", type=Path)
    parser.add_argument("--stderr-file", type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--image")
    args = parser.parse_args(argv)
    if (args.receipt is None) != (args.engine_exit is None):
        parser.error("--receipt and --engine-exit must be supplied together")
    if args.runner_summary:
        try:
            summary, code = runner_summary(args)
        except (OSError, ValueError, RuntimeError, EOFError, NotImplementedError, zipfile.BadZipFile, zlib.error):
            summary, code = "NOT VERIFIED (invalid or changed companion input)", 2
        print(summary)
        return code
    try:
        result, code = verify(report.bounded_read(args.lock), args.archive, args.archive_sha256,
                              report.bounded_read(args.receipt) if args.receipt else None,
                              args.engine_exit)
    except (OSError, ValueError, RuntimeError, EOFError, NotImplementedError, zipfile.BadZipFile, zlib.error) as exc:
        result, code = {"comparison": "NOT VERIFIED", "reason": str(exc)}, 2
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
