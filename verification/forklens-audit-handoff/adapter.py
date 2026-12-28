"""Offline, read-only ForkLens handoff verification; no Agent Ops runtime integration."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

MAX_SOURCE = 256 * 1024
MAX_HANDOFF = 4 * 1024
MAX_PLAN = 16 * 1024
MAX_AUDIT = 16 * 1024
MAX_SAFE_INT = (1 << 53) - 1
HANDOFF_SCHEMA = "forklens.audit-handoff.v1"
RECEIPT_SCHEMA = "agent-ops.forklens-handoff-review.v1"
LIMITS = "Public observed comparison only; no full history or file census guarantee."
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?")
REPO = re.compile(r"[A-Za-z0-9._-]{1,100}")
STAMP = re.compile(
    r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?Z"
)
FILE_STATUSES = {"added", "removed", "modified", "renamed", "copied", "changed", "unchanged"}


class Refusal(Exception):
    """Fixed category only; never embed input or OS exception text."""


PUBLIC_REASONS = frozenset(
    {kind + "_" + suffix for kind in ("SOURCE", "HANDOFF")
     for suffix in ("SIZE", "DUPLICATE", "NUMBER", "JSON", "CANONICAL")}
    | {"HANDOFF_SCHEMA", "HANDOFF_DIGEST", "HANDOFF_IDENTITY", "HANDOFF_ORDER",
       "SOURCE_SCHEMA", "SOURCE_TIMESTAMP", "SOURCE_IDENTITY", "SOURCE_COUNTS",
       "SOURCE_PREVIEW", "SOURCE_PAGINATION", "SOURCE_COMMIT", "SOURCE_ENDPOINT",
       "SOURCE_FILES", "SOURCE_SCOPE", "SOURCE_DIGEST_MISMATCH", "SOURCE_IDENTITY_MISMATCH",
       "EXPECTED_SHAPE", "EXPECTED_MISMATCH", "EXPECTED_ARGUMENTS", "PLAN_SIZE",
       "PLAN_BINDING", "AUDIT_SIZE", "AUDIT_BINDING", "ARGUMENTS", "LOCAL_PATH",
       "LOCAL_SIZE", "LOCAL_CHANGED", "LOCAL_INPUT_UNAVAILABLE", "INTERNAL"}
)


def refusal_text(error):
    code = error.args[0] if type(error) is Refusal and len(error.args) == 1 else None
    if type(code) is not str or code not in PUBLIC_REASONS:
        code = "INTERNAL"
    return "HOLD: ForkLens handoff refused (" + code + ")."


def require(condition, reason):
    if not condition:
        raise Refusal(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def shape(value, *fields):
    return type(value) is dict and set(value) == set(fields)


def integer(value, low=0, high=MAX_SAFE_INT):
    return type(value) is int and low <= value <= high


def matches(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


def canonical_bytes(value):
    # ForkLens JSON.stringify(value, null, 2) + LF, with U+2028/U+2029
    # escaped. A lone UTF-16 surrogate is escaped by well-formed JS
    # JSON.stringify; reproduce that without exposing or dropping bytes.
    text = json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)
    text = re.sub(r"[\ud800-\udfff\u2028\u2029]", lambda m: "\\u%04x" % ord(m[0]), text)
    return (text + "\n").encode("utf-8", errors="strict")


def _parse(data, cap, kind):
    require(type(data) is bytes and 0 < len(data) <= cap, kind + "_SIZE")

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, kind + "_DUPLICATE")
            result[key] = value
        return result

    def invalid_number(_value):
        raise Refusal(kind + "_NUMBER")

    try:
        value = json.loads(data.decode("utf-8", errors="strict"), object_pairs_hook=pairs,
                           parse_float=invalid_number, parse_constant=invalid_number)
    except Refusal:
        raise
    except (UnicodeError, ValueError, RecursionError):
        raise Refusal(kind + "_JSON") from None
    try:
        require(canonical_bytes(value) == data, kind + "_CANONICAL")
    except (UnicodeError, ValueError, RecursionError):
        raise Refusal(kind + "_CANONICAL") from None
    return value


def identity(value):
    if not shape(value, "repository", "id", "sha"):
        return False
    repository = value["repository"]
    if type(repository) is not str or repository.count("/") != 1:
        return False
    owner, name = repository.split("/")
    return (matches(OWNER, owner) and "--" not in owner and matches(REPO, name)
            and name not in (".", "..") and integer(value["id"], 1)
            and matches(SHA, value["sha"]))


def ordered_identity(value):
    return {key: value[key] for key in ("repository", "id", "sha")}


def distinct(base, head):
    return (base["id"] != head["id"] and base["repository"].lower() != head["repository"].lower()
            and base["sha"] != head["sha"])


def manifest(value):
    require(shape(value, "schema", "sourceDigest", "base", "head")
            and value["schema"] == HANDOFF_SCHEMA, "HANDOFF_SCHEMA")
    require(matches(DIGEST, value["sourceDigest"]), "HANDOFF_DIGEST")
    require(identity(value["base"]) and identity(value["head"])
            and distinct(value["base"], value["head"]), "HANDOFF_IDENTITY")
    # UI manifest uses this portable fixed order, unlike source byte
    # identity (where exact caller-selected bytes are separately hashed).
    ordered = {"schema": HANDOFF_SCHEMA, "sourceDigest": value["sourceDigest"],
               "base": ordered_identity(value["base"]), "head": ordered_identity(value["head"])}
    require(canonical_bytes(value) == canonical_bytes(ordered), "HANDOFF_ORDER")
    return ordered


def utf16_length(value):
    return len(value.encode("utf-16-le", errors="surrogatepass")) // 2


def branch(value):
    if type(value) is not str or not value or utf16_length(value) > 255:
        return False
    if (value == "@" or value.startswith("-") or value.endswith(".")
            or ".." in value or "@{" in value
            or any(ord(c) <= 32 or ord(c) == 127 or c in "~^:?*\\[" for c in value)
            or any(not part or part.startswith(".") or part.endswith(".lock")
                   for part in value.split("/"))):
        return False
    # encodeURIComponent in the JS contract refuses lone surrogates.
    try:
        value.encode("utf-8", errors="strict")
    except UnicodeError:
        return False
    return True


def source_identity(value):
    if not shape(value, "repository", "id", "kind", "ref", "sha"):
        return False
    if not identity(ordered_identity(value)):
        return False
    if value["kind"] == "sha":
        return value["ref"] == value["sha"]
    return value["kind"] in ("default", "branch") and branch(value["ref"])


def instant(value, *, milliseconds):
    match = STAMP.fullmatch(value) if type(value) is str else None
    if not match:
        return False
    y, m, d, h, minute, second = map(int, match.groups()[:6])
    fraction = match[7]
    if milliseconds and (fraction is None or len(fraction) != 3):
        return False
    # Validate proleptic Gregorian date independently, including year 0000
    # (Python datetime would reject it, but ForkLens UTC v1 admits it).
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    days = (31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    return 1 <= m <= 12 and 1 <= d <= days[m - 1] and h < 24 and minute < 60 and second < 60


def bounded_string(value, low, high):
    return type(value) is str and low <= utf16_length(value) <= high


def validate_source(report):
    require(shape(report, "observedAt", "lastPageAt", "base", "head", "status", "ahead", "behind",
                  "totalCommits", "commitPreview", "files", "limits"), "SOURCE_SCHEMA")
    require(instant(report["observedAt"], milliseconds=True)
            and instant(report["lastPageAt"], milliseconds=True)
            and report["observedAt"] <= report["lastPageAt"], "SOURCE_TIMESTAMP")
    base, head = report["base"], report["head"]
    require(source_identity(base) and source_identity(head) and distinct(base, head), "SOURCE_IDENTITY")
    ahead, behind = report["ahead"], report["behind"]
    require(integer(ahead, 1) and integer(behind)
            and integer(report["totalCommits"], 1) and report["totalCommits"] == ahead
            and report["status"] == ("diverged" if behind else "ahead"), "SOURCE_COUNTS")
    commits = report["commitPreview"]
    require(shape(commits, "loaded", "limit", "completeWithinReportedTotal", "pinned", "pages",
                  "paginationBlocked", "commits"), "SOURCE_PREVIEW")
    require(commits["pinned"] is True and commits["paginationBlocked"] is False
            and integer(commits["limit"], 100, 100), "SOURCE_PREVIEW")
    pages, loaded = commits["pages"], commits["loaded"]
    require(integer(pages, 1, 5) and integer(loaded, 1, min(ahead, pages * 20))
            and loaded > (pages - 1) * 20
            and (pages == 1 or loaded == min(ahead, pages * 20))
            and commits["completeWithinReportedTotal"] is (loaded == ahead), "SOURCE_PAGINATION")
    rows = commits["commits"]
    require(type(rows) is list and len(rows) == loaded, "SOURCE_COMMIT")
    shas = []
    for row in rows:
        require(shape(row, "sha", "subject", "author", "date") and matches(SHA, row["sha"])
                and (row["subject"] is None or bounded_string(row["subject"], 1, 300))
                and bounded_string(row["author"], 0, 80)
                and (row["date"] is None or instant(row["date"], milliseconds=False)), "SOURCE_COMMIT")
        shas.append(row["sha"])
    require(len(set(shas)) == loaded and base["sha"] not in shas
            and (shas[-1] == head["sha"] if loaded == ahead else head["sha"] not in shas)
            and head["sha"] not in shas[:-1], "SOURCE_ENDPOINT")
    files = report["files"]
    if files is not None:
        require(shape(files, "returned", "limit", "exhaustive", "preview")
                and integer(files["returned"], 0, 300) and integer(files["limit"], 30, 30)
                and files["exhaustive"] is False and type(files["preview"]) is list
                and len(files["preview"]) == min(files["returned"], 30), "SOURCE_FILES")
        names = set()
        for row in files["preview"]:
            require(shape(row, "filename", "status", "additions", "deletions")
                    and bounded_string(row["filename"], 1, 300)
                    and row["filename"] not in names and type(row["status"]) is str
                    and row["status"] in FILE_STATUSES
                    and integer(row["additions"]) and integer(row["deletions"]), "SOURCE_FILES")
            names.add(row["filename"])
    require(report["limits"] == LIMITS, "SOURCE_SCOPE")


AUTHORITY = {"scope": "offline_review_only", "readiness": "HOLD", "checkout": False, "fetch": False,
             "integrate": False, "push": False, "merge": False, "deploy": False, "install": False,
             "telemetry": False, "remote_write": False}
# Existing ForkLens audit-v1 descriptor constants, not Agent Ops claims.
FORKLENS_EVIDENCE = {"identity": "caller_expected_match", "provider": "not_reverified",
                    "lineage": "reported_only", "ci": "not_assessed", "security": "not_assessed",
                    "billing": "not_applicable", "mergeability": "not_assessed"}
STEPS = [
    "Reverify current source repository identities, direct lineage and immutable commits with separately approved read-only access.",
    "Obtain separate approval for an isolated, disposable local integration workspace; preserve all existing user branches and work.",
    "Inspect proposed changes and conflicts without running repository code or hooks; treat conflict-free preview as no safety guarantee.",
    "Review evidence and cleanup, then request separate approval for any actual integration or remote write.",
]


def reconstruct(report, source_digest):
    """Byte-compatible with exact ForkLens P3 plan/audit v1, no provider work."""
    base, head = map(ordered_identity, (report["base"], report["head"]))
    c, f = report["commitPreview"], report["files"]
    complete = c["completeWithinReportedTotal"]
    returned, shown = (None, None) if f is None else (f["returned"], len(f["preview"]))
    plan = {
        "mode": "preview-only", "readiness": "HOLD",
        "authority": "No checkout, fetch, integration, push, merge or deployment authority.",
        "provenance": "Caller-supplied digest and exact expected identities matched the exported report; independent provider identity and lineage not reverified.",
        "exportSha256": source_digest, "observedAt": report["observedAt"], "lastPageAt": report["lastPageAt"],
        "base": base, "head": head,
        "reported": {"status": report["status"], "ahead": report["ahead"], "behind": report["behind"],
                     "loadedCommits": c["loaded"], "partialCommitPreview": not complete,
                     "returnedFiles": returned, "shownFiles": shown, "exhaustiveFiles": False},
        "steps": STEPS,
    }
    plan_bytes = canonical_bytes(plan)
    comparison = {
        "base": base, "head": head, "status": report["status"], "ahead": report["ahead"],
        "behind": report["behind"], "total_commits": report["totalCommits"],
        "commit_preview": {"loaded": c["loaded"], "pages": c["pages"], "limit": 100,
                           "coverage": "all_reported_commits_returned" if complete else "partial_preview"},
        "file_preview": {"returned": returned, "shown": shown, "limit": 30, "exhaustive": False,
                         "coverage": "unavailable" if f is None else "returned_first_page_preview"},
    }
    audit = {
        "schema_version": 1, "artifact_type": "forklens.audit.v1",
        "provenance": {"source_contract": "forklens.pinned-comparison.v0.4",
                       "source": "caller_selected_public_export", "export_sha256": source_digest,
                       "hold_plan_sha256": digest(plan_bytes), "observed_at": report["observedAt"],
                       "last_page_at": report["lastPageAt"]},
        "comparison": comparison, "authority": AUTHORITY, "evidence": FORKLENS_EVIDENCE,
    }
    return plan_bytes, canonical_bytes(audit), comparison


def validate(source, handoff, *, expected=None, plan=None, audit=None):
    declared = manifest(_parse(handoff, MAX_HANDOFF, "HANDOFF"))
    report = _parse(source, MAX_SOURCE, "SOURCE")
    source_digest = digest(source)
    require(declared["sourceDigest"] == source_digest, "SOURCE_DIGEST_MISMATCH")
    validate_source(report)
    require(all(declared[side] == ordered_identity(report[side]) for side in ("base", "head")),
            "SOURCE_IDENTITY_MISMATCH")
    expectation = "manifest_claim_only"
    if expected is not None:
        require(shape(expected, "sourceDigest", "base", "head")
                and matches(DIGEST, expected["sourceDigest"])
                and identity(expected["base"]) and identity(expected["head"])
                and distinct(expected["base"], expected["head"]), "EXPECTED_SHAPE")
        require(expected["sourceDigest"] == source_digest
                and all(expected[side] == declared[side] for side in ("base", "head")),
                "EXPECTED_MISMATCH")
        expectation = "caller_expected_match"
    plan_bytes, audit_bytes, comparison = reconstruct(report, source_digest)
    if plan is not None:
        require(type(plan) is bytes and 0 < len(plan) <= MAX_PLAN, "PLAN_SIZE")
        require(plan == plan_bytes, "PLAN_BINDING")
    if audit is not None:
        require(type(audit) is bytes and 0 < len(audit) <= MAX_AUDIT, "AUDIT_SIZE")
        require(audit == audit_bytes, "AUDIT_BINDING")
    # Do not echo even declared repository names, branch names, dates or IDs.
    # The artifact digests bind these inputs without claiming they are public.
    review = {key: comparison[key] for key in ("status", "ahead", "behind", "total_commits",
                                              "commit_preview", "file_preview")}
    return {
        "schema": RECEIPT_SCHEMA, "readiness": "HOLD",
        "source_sha256": source_digest, "handoff_sha256": digest(handoff),
        "plan_sha256": digest(plan_bytes), "audit_sha256": digest(audit_bytes),
        "binding": {"source": "manifest_source_exact", "expected": expectation,
                    "plan": "provided_exact_match" if plan is not None else "reconstructed_only",
                    "audit": "provided_exact_match" if audit is not None else "reconstructed_only"},
        "comparison": review, "authority": dict(AUTHORITY),
        "evidence": {"provider": "not_reverified", "lineage": "reported_only",
                     "public_access": "not_reverified", "ci": "not_assessed", "security": "not_assessed",
                     "billing": "not_applicable", "mergeability": "not_assessed"},
    }


def read_selected(path, cap):
    # Caller must deliberately choose a stable local file. No network-share
    # syntax, linked paths, directories or special files. No writes. This is
    # bounded identity/size checking, not race-free filesystem provenance.
    try:
        require(type(path) is str and bool(path) and not path.startswith(("\\\\", "//")), "LOCAL_PATH")
        require(not re.search(r"(?:^|[\\/])\.\.(?:[\\/]|$)", path), "LOCAL_PATH")
        target = Path(path)
        require(target.is_absolute(), "LOCAL_PATH")
        if os.name == "nt":
            require(re.match(r"^[A-Za-z]:[\\/]", path) is not None and ":" not in path[2:], "LOCAL_PATH")
        # Check ancestor links/reparse points before resolving descendants;
        # avoid following a selected local link to an unselected location.
        reparse = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        for ancestor in reversed(target.parents):
            parent_info = ancestor.lstat()
            require(stat.S_ISDIR(parent_info.st_mode) and not stat.S_ISLNK(parent_info.st_mode)
                    and not (getattr(parent_info, "st_file_attributes", 0) & reparse), "LOCAL_PATH")
        info = target.lstat()
        require(not (getattr(info, "st_file_attributes", 0) & reparse), "LOCAL_PATH")
        require(str(target.resolve(strict=True)) == str(target), "LOCAL_PATH")
        require(stat.S_ISREG(info.st_mode) and not stat.S_ISLNK(info.st_mode), "LOCAL_PATH")
        require(info.st_size <= cap, "LOCAL_SIZE")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        fd = os.open(target, flags)
        try:
            opened = os.fstat(fd)
            require(stat.S_ISREG(opened.st_mode) and (opened.st_dev, opened.st_ino) ==
                    (info.st_dev, info.st_ino), "LOCAL_CHANGED")
            require(opened.st_size <= cap, "LOCAL_SIZE")
            parts = bytearray()
            while len(parts) <= cap:
                chunk = os.read(fd, min(65536, cap + 1 - len(parts)))
                if not chunk:
                    break
                parts.extend(chunk)
            require(len(parts) <= cap, "LOCAL_SIZE")
            final = os.fstat(fd)
            require(len(parts) == opened.st_size == final.st_size
                    and opened.st_mtime_ns == final.st_mtime_ns, "LOCAL_CHANGED")
            return bytes(parts)
        finally:
            os.close(fd)
    except Refusal:
        raise
    except (OSError, ValueError, RuntimeError):
        raise Refusal("LOCAL_INPUT_UNAVAILABLE") from None


class QuietParser(argparse.ArgumentParser):
    def error(self, _message):
        raise Refusal("ARGUMENTS")


def parse_arguments(argv):
    parser = QuietParser(description="Offline ForkLens handoff review; always HOLD", allow_abbrev=False)
    parser.add_argument("--source", required=True)
    parser.add_argument("--handoff", required=True)
    parser.add_argument("--plan")
    parser.add_argument("--audit")
    parser.add_argument("--expected-digest")
    for side in ("base", "head"):
        for field in ("repository", "id", "sha"):
            parser.add_argument("--expected-" + side + "-" + field)
    args = parser.parse_args(argv)
    fields = [args.expected_digest]
    for side in ("base", "head"):
        fields.extend(getattr(args, "expected_" + side + "_" + field) for field in ("repository", "id", "sha"))
    expected = None
    if any(value is not None for value in fields):
        require(all(value is not None for value in fields), "EXPECTED_ARGUMENTS")
        expected = {"sourceDigest": args.expected_digest}
        for side in ("base", "head"):
            identifier = getattr(args, "expected_" + side + "_id")
            require(bool(re.fullmatch(r"[1-9][0-9]{0,15}", identifier)), "EXPECTED_ARGUMENTS")
            expected[side] = {"repository": getattr(args, "expected_" + side + "_repository"),
                              "id": int(identifier), "sha": getattr(args, "expected_" + side + "_sha")}
    return args, expected


def main(argv=None):
    try:
        args, expected = parse_arguments(argv)
        source = read_selected(args.source, MAX_SOURCE)
        handoff = read_selected(args.handoff, MAX_HANDOFF)
        plan = read_selected(args.plan, MAX_PLAN) if args.plan is not None else None
        audit = read_selected(args.audit, MAX_AUDIT) if args.audit is not None else None
        result = validate(source, handoff, expected=expected, plan=plan, audit=audit)
        sys.stdout.buffer.write(canonical_bytes(result))
        return 0
    except Exception as error:
        # Fixed allowlist: even an unexpected Refusal cannot forward its text.
        print(refusal_text(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
