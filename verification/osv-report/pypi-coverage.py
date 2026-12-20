#!/usr/bin/env python3
"""Compare the pinned scanner's PyPI tuples with independent PEP 440 evaluation."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from enum import StrEnum
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sys
from urllib.parse import unquote_to_bytes
import zipfile
import zlib

# Isolated Python does not add the script directory or honor PYTHONPATH.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import report

MAX_ZIP = 512 * 1024**2
MAX_COMPARISONS = 500_000
MAX_PURL = 512
PYPI_PURL_PREFIX = re.compile(r"pkg:/*pypi/", re.IGNORECASE | re.ASCII)
PURL_NAME_BYTES = re.compile(r"(?:[A-Za-z0-9._-]|%[0-9A-Fa-f]{2})+")
PURL_TYPE_CORE = re.compile(r"pkg:/*([A-Za-z][A-Za-z0-9.-]*)/(.+)", re.IGNORECASE | re.ASCII)
PURL_COMPONENT = re.compile(r"(?:[A-Za-z0-9._~-]|%[0-9a-fA-F]{2})+")
HEX = re.compile("[0-9a-f]{64}")
WHEEL_NAME = "packaging-26.3-py3-none-any.whl"
WHEEL_SHA = "d7193f7c8e4e93f444fde0262bf90af30e16fa0ad0ad44cb553c87339b23cd1c"
WHEEL_SIZE = 129956


class Gap(StrEnum):
    IDENTITY_WILDCARD = "identity_wildcard"
    IDENTITY_OPAQUE = "identity_opaque"
    IDENTITY_CONFLICT = "identity_conflict"
    RANGE_GIT = "range_git"
    RANGE_SEMVER = "range_semver"
    RANGE_LIMIT = "range_limit"
    RANGE_TIMELINE = "range_timeline"
    RANGE_VERSION_FORMAT = "range_version_format"
    EXPLICIT_VERSION_FORMAT = "explicit_version_format"
    FORMAT_NO_SELECTORS = "format_no_selectors"


class Unsupported(ValueError):
    def __init__(self, message, gap):
        super().__init__(message)
        self.gap = gap


def load_comparator(wheel):
    if (wheel.name != WHEEL_NAME or wheel.stat().st_size != WHEEL_SIZE
            or sha256(wheel.read_bytes()).hexdigest() != WHEEL_SHA):
        raise ValueError("PEP 440 wheel bytes do not match the approved pin")
    from zipimport import zipimporter
    loader = zipimporter(str(wheel))
    spec = loader.find_spec("packaging")
    if spec is None:
        raise ImportError("pinned wheel does not contain packaging")
    # CLI runs with -I and only prepends this immutable, digest-checked wheel.
    sys.path.insert(0, str(wheel))
    from packaging.version import Version
    import packaging
    if not str(packaging.__file__).startswith(str(wheel) + "/") or packaging.__version__ != "26.3":
        raise ImportError("comparator is not from the approved wheel")
    return Version


def version(value, parse):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise Unsupported("invalid PEP 440 version field", Gap.EXPLICIT_VERSION_FORMAT)
    try:
        return parse(value)
    except ValueError as exc:
        raise Unsupported("unsupported PEP 440 version spelling", Gap.EXPLICIT_VERSION_FORMAT) from exc


def ranges(span, parse):
    """Supported OSV ecosystem timelines. Never extrapolate opaque ranges."""
    if span.get("type") != "ECOSYSTEM":
        gap = {"GIT": Gap.RANGE_GIT, "SEMVER": Gap.RANGE_SEMVER}.get(span.get("type"), Gap.RANGE_TIMELINE)
        raise Unsupported("non-PyPI version ordering", gap)
    points = span.get("events")
    if not isinstance(points, list) or not points:
        raise Unsupported("missing timeline", Gap.RANGE_TIMELINE)
    intervals = []
    opened = False
    lower = upper = None
    previous_inclusive = False
    terminal = set()
    for point in points:
        if not isinstance(point, dict) or len(point) != 1:
            raise Unsupported("invalid event", Gap.RANGE_TIMELINE)
        kind, value = next(iter(point.items()))
        if kind == "introduced":
            if opened or (value == "0" and intervals):
                raise Unsupported("overlapping timeline", Gap.RANGE_TIMELINE)
            lower = None if value == "0" else version(value, parse)
            if upper is not None and (lower < upper or (previous_inclusive and lower == upper)):
                raise Unsupported("events not safely ordered", Gap.RANGE_TIMELINE)
            opened = True
        elif kind in ("fixed", "last_affected"):
            if not opened:
                raise Unsupported("unexpected closing event", Gap.RANGE_TIMELINE)
            terminal.add(kind)
            if len(terminal) > 1:
                raise Unsupported("mixed fixed and last-affected events", Gap.RANGE_TIMELINE)
            upper = version(value, parse)
            previous_inclusive = kind == "last_affected"
            if lower is not None and (upper < lower or (upper == lower and not previous_inclusive)):
                raise Unsupported("reversed or empty interval", Gap.RANGE_TIMELINE)
            intervals.append((lower, upper, previous_inclusive))
            opened = False
        else:
            # Limit and alternate ordering need separately verified semantics.
            gap = Gap.RANGE_LIMIT if kind == "limit" else Gap.RANGE_TIMELINE
            raise Unsupported("unimplemented range event", gap)
    if opened:
        intervals.append((lower, None, False))
    if not intervals:
        raise Unsupported("empty timeline", Gap.RANGE_TIMELINE)
    return intervals


def applicability(entry, pins, parse, *, gaps=None):
    exact, spans = entry.get("versions", []), entry.get("ranges", [])
    if not exact and not spans:
        if gaps is not None:
            gaps.add(Gap.FORMAT_NO_SELECTORS)
        return set(), True
    wanted, unknown = set(), False
    for item in exact:
        try:
            x = version(item, parse)
        except Unsupported as exc:
            if gaps is not None:
                gaps.add(exc.gap)
            unknown = True
            continue
        wanted.update(raw for raw, v in pins.items() if v == x)
    for span in spans:
        try:
            intervals = ranges(span, parse)
        except Unsupported as exc:
            if gaps is not None:
                gaps.add(Gap.RANGE_VERSION_FORMAT if exc.gap == Gap.EXPLICIT_VERSION_FORMAT else exc.gap)
            unknown = True
            continue
        wanted.update(raw for raw, v in pins.items() if any(
            (lo is None or lo <= v) and (hi is None or v < hi or (inclusive and v == hi))
            for lo, hi, inclusive in intervals
        ))
    return wanted, unknown


def load_json(raw):
    return json.loads(raw.decode("utf-8"), object_pairs_hook=report._unique_object,
                      parse_constant=report._reject_constant)


def pypi_purl_identity(value):
    """Return a bounded PyPI name hint, supported form, and explicit type.

    Unsupported qualifiers, version or path cannot certify agreement. Keep
    the core name hint if it can still be decoded unambiguously, so an invalid
    locator cannot make a locked package irrelevant.
    """
    if not isinstance(value, str):
        return None, False, False
    # compare_archive caps the decoded advisory input. Classify type before
    # the locator cap so leading padding cannot hide an explicit PyPI type.
    raw = value.strip()
    prefix = PYPI_PURL_PREFIX.match(raw)
    if prefix is None:
        return None, False, False
    if len(value) > MAX_PURL:
        return None, False, True
    rest = raw[prefix.end():]
    parts = re.split(r"[@?#]", rest, maxsplit=1)
    if not PURL_NAME_BYTES.fullmatch(parts[0]):
        return None, False, True
    try:
        name = unquote_to_bytes(parts[0]).decode("ascii")
    except UnicodeDecodeError:
        return None, False, True
    if not report.PYPI_NAME.fullmatch(name):
        return None, False, True
    supported = value == raw and prefix.group() == "pkg:pypi/" and len(parts) == 1
    return report._pypi_name(name), supported, True


def contradicts_pypi(name, purl, hint):
    # Diagnostics only. A different bounded PyPI name contradicts the
    # declared name; an opaque selector or a malformed locator does not.
    if hint is not None:
        return name != hint
    if not isinstance(purl, str) or len(purl) > MAX_PURL:
        return False
    core = re.split(r"[@?#]", purl.strip(), maxsplit=1)[0]
    match = PURL_TYPE_CORE.fullmatch(core)
    if match is None or match[1].lower() in ("pypi", "generic"):
        return False
    # Establish a bounded foreign package core before claiming a conflict.
    # This is a conservative syntax check, not a new identity parser.
    return all(PURL_COMPONENT.fullmatch(part) for part in match[2].split("/"))


def compare_archive(db, expected, parse, *, gap_counts=None):
    by_name = defaultdict(dict)
    for name, raw in expected:
        by_name[name][raw] = version(raw, parse)
    advisory_ids, tuples = set(), set()
    relevant, unresolved, checks = set(), 0, 0
    active = False
    with zipfile.ZipFile(db) as archive:
        members = archive.infolist()
        if (not members or len(members) > report.MAX_DB_MEMBERS
                or len({m.filename for m in members}) != len(members)
                or sum(m.file_size for m in members) > report.MAX_DB_EXPANDED):
            raise ValueError("invalid advisory archive shape")
        for member in members:
            if member.is_dir():
                continue
            with archive.open(member) as entry:
                if not member.filename.endswith(".json"):
                    while entry.read(64 * 1024):
                        pass
                    continue
                if not 0 < member.file_size <= report.MAX_ADVISORY:
                    raise ValueError("invalid advisory length")
                raw = entry.read(report.MAX_ADVISORY + 1)
                if len(raw) != member.file_size:
                    raise ValueError("advisory length mismatch")
            row = load_json(raw)
            advisory_id, usable = report._advisory_envelope(row, "PyPI")
            if advisory_id in advisory_ids:
                raise ValueError("duplicate advisory ID")
            advisory_ids.add(advisory_id)
            active |= usable
            if "withdrawn" in row:
                continue
            advisory_gaps = set() if gap_counts is not None else None
            for affected in row.get("affected", []):
                pkg = affected.get("package", {})
                purl = pkg.get("purl")
                purl_name, supported_purl, explicit_pypi = pypi_purl_identity(purl)
                if pkg.get("ecosystem") != "PyPI":
                    if purl_name in by_name or (explicit_pypi and purl_name is None):
                        # The typed PyPI locator conflicts with the declared ecosystem.
                        relevant.add(advisory_id)
                        unresolved += 1
                        if advisory_gaps is not None:
                            advisory_gaps.add(Gap.IDENTITY_OPAQUE if purl_name is None else Gap.IDENTITY_CONFLICT)
                    continue
                name = pkg["name"]
                if name == "*":
                    unresolved += 1  # A wildcard cannot prove scope is clean.
                    if advisory_gaps is not None:
                        advisory_gaps.add(Gap.IDENTITY_WILDCARD)
                        if explicit_pypi and purl_name is None:
                            advisory_gaps.add(Gap.IDENTITY_OPAQUE)
                    continue
                if not report.PYPI_NAME.fullmatch(name):
                    raise ValueError("invalid PyPI advisory package spelling")
                name = report._pypi_name(name)
                if name not in by_name and purl_name not in by_name:
                    # A malformed locator that explicitly claims the PyPI
                    # ecosystem but has no bounded name cannot exclude scope.
                    if not explicit_pypi or purl_name is not None:
                        continue
                relevant.add(advisory_id)
                if "purl" in pkg and (not supported_purl or name != purl_name):
                    unresolved += 1
                    if advisory_gaps is not None:
                        gap = Gap.IDENTITY_CONFLICT if contradicts_pypi(name, purl, purl_name) else Gap.IDENTITY_OPAQUE
                        advisory_gaps.add(gap)
                    continue
                operations = len(affected.get("versions", []))
                operations += sum(len(span["events"]) for span in affected.get("ranges", []))
                checks += max(1, operations) * len(by_name[name])
                if checks > MAX_COMPARISONS:
                    raise ValueError("relevant applicability budget exceeded")
                matches, unknown = applicability(affected, by_name[name], parse, gaps=advisory_gaps)
                unresolved += int(unknown)
                tuples.update(("PyPI", name, v, advisory_id) for v in matches)
            if gap_counts is not None:
                gap_counts.update(advisory_gaps)
    if not active:
        raise ValueError("no active PyPI advisory with usable packages")
    return tuples, (len(advisory_ids), len(relevant), checks, unresolved)


def diagnostic_line(counts):
    """Report only the fixed categories and distinct advisory-record counts."""
    return "PyPI incomplete categories (advisories; may overlap): " + "; ".join(
        f"{gap.value}={counts[gap]}" for gap in Gap
    )


def receipt_tuples(payload, expected, code):
    if report.classify("uv.lock", code, payload, expected) == "NOT SCANNED":
        raise ValueError("invalid or incomplete scanner receipt")
    observed, tuples = {}, set()
    for row in payload["results"][0]["packages"]:
        pkg = row["package"]
        key = report._pypi_name(pkg["name"]), pkg["version"]
        hits = [hit["id"] for hit in row.get("vulnerabilities", [])]
        if len(set(hits)) != len(hits) or (key in observed and observed[key] != frozenset(hits)):
            raise ValueError("duplicate or conflicting scanner evidence")
        observed[key] = frozenset(hits)
        tuples.update(("PyPI", *key, hit) for hit in hits)
    return tuples


def verify(lock, staged, archive, receipt, diagnostics, headers, code, identities, now, parse, *, gap_counts=None):
    original_sha, staged_sha, archive_sha = identities
    if sha256(lock).hexdigest() != original_sha or sha256(staged).hexdigest() != staged_sha:
        raise ValueError("lock inputs changed")
    expected = report.expected_inventory("uv.lock", lock)
    if report.scanner_manifest("uv.lock", lock) != staged:
        raise ValueError("projected lock is not the original exact registry inventory")
    if diagnostics or not report.recent_database(headers, now):
        raise ValueError("scanner diagnostics or stale data")
    with Path(archive).open("rb") as db:
        size = db.seek(0, 2)
        if not 0 < size <= MAX_ZIP:
            raise ValueError("invalid advisory archive size")
        db.seek(0)
        if file_digest(db, "sha256").hexdigest() != archive_sha:
            raise ValueError("advisory archive changed")
        db.seek(0)
        wanted, stats = compare_archive(db, expected, parse, gap_counts=gap_counts)
    observed = receipt_tuples(load_json(receipt), expected, code)
    total, relevant, checks, unknown = stats
    verdict = "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT" if not unknown and wanted == observed else "MISMATCH OR UNSUPPORTED"
    return verdict, dict(archive_ids=total, locked_pairs=len(expected), relevant_ids=relevant,
                         comparisons=checks, unresolved=unknown, expected_tuples=len(wanted),
                         scanner_tuples=len(observed), missing=len(wanted-observed), extra=len(observed-wanted))


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("lock", "staged", "archive", "receipt", "diagnostics", "headers", "wheel"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--image", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--engine-exit", type=int, choices=(0, 1), required=True)
    for name in ("lock", "staged", "archive"):
        parser.add_argument(f"--{name}-sha256", required=True)
    args = parser.parse_args()
    try:
        ids = args.lock_sha256, args.staged_sha256, args.archive_sha256
        if (not all(HEX.fullmatch(x) for x in ids) or not re.fullmatch(r"[0-9a-f]{40}", args.commit)
                or not re.fullmatch(r"ghcr\.io/google/osv-scanner:[a-zA-Z0-9._-]+@sha256:[0-9a-f]{64}", args.image)):
            raise ValueError("invalid runner provenance")
        receipt = report.bounded_read(args.receipt)
        headers = report.bounded_read(args.headers).decode("utf-8")
        gap_counts = Counter()
        verdict, counts = verify(report.bounded_read(args.lock), report.bounded_read(args.staged),
                                 args.archive, receipt, args.diagnostics.stat().st_size, headers,
                                 args.engine_exit, ids, datetime.now(timezone.utc), load_comparator(args.wheel),
                                 gap_counts=gap_counts)
    except (OSError, ValueError, OverflowError, RuntimeError, EOFError, ImportError, zipfile.BadZipFile, zlib.error):
        print("NOT VERIFIED (invalid, stale, incomplete, or changed PyPI evidence)")
        return 2
    summary = dict(commit=args.commit, image=args.image, original_sha256=ids[0], staged_sha256=ids[1],
                   archive_sha256=ids[2], receipt_sha256=sha256(receipt).hexdigest(), **counts)
    print(verdict + "; " + "; ".join(f"{name}={value}" for name, value in summary.items()))
    print(diagnostic_line(gap_counts))
    return 0 if verdict == "TUPLE AGREEMENT FOR SUPPLIED SNAPSHOT" else 2


if __name__ == "__main__":
    raise SystemExit(main())
