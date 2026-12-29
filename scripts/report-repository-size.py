"""Report local Git-object repository-size budgets; P0 advisory only."""

import argparse
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

MIB = 1024 * 1024
MAX_INT = 2**53 - 1
MAX_OBJECTS = 250_000
MAX_CONFIG = 64 * 1024
LIMITS = {
    "repository_warning_kb": 500_000,
    "repository_proposed_hold_kb": 5_000_000,
    "blob_warning_bytes": 10 * MIB,
    "blob_proposed_hold_bytes": 50 * MIB,
    "pr_warning_bytes": 25 * MIB,
    "pr_proposed_hold_bytes": 100 * MIB,
    "growth_7d_review_kb": 25_000,
    "growth_30d_review_kb": 100_000,
}
METRICS = {"repository_size", "new_blob", "pr_new_blobs", "growth_7d", "growth_30d"}
GIT_METRICS = {"new_blob", "pr_new_blobs"}
OID = re.compile(r"[0-9a-f]{40}\Z")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}\Z")
LFS = re.compile(
    rb"version https://git-lfs.github.com/spec/v1\noid sha256:[0-9a-f]{64}\n"
    rb"size (0|[1-9][0-9]{0,18})\n\Z"
)


class Unverified(ValueError):
    """Stable reason code; never include repository content or command stderr."""


def need(ok, reason):
    if not ok:
        raise Unverified(reason)


def integer(value, minimum=0):
    return type(value) is int and minimum <= value <= MAX_INT


def date(value):
    need(isinstance(value, str) and DATE.fullmatch(value), "invalid_date")
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise Unverified("invalid_date") from exc


def text(value):
    return (
        isinstance(value, str)
        and 1 <= len(value) <= 256
        and value.strip()
        and not any(ord(c) < 32 or ord(c) == 127 for c in value)
    )


def keys(obj, required, optional=()):
    return isinstance(obj, dict) and set(required) <= set(obj) <= set(required) | set(optional)


def unique(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, "duplicate_config_key")
        result[key] = value
    return result


def effective_limits(overrides):
    need(
        isinstance(overrides, dict)
        and overrides
        and set(overrides) <= set(LIMITS)
        and all(integer(v, 1) for v in overrides.values()),
        "invalid_limits",
    )
    limits = LIMITS | overrides
    for name in ("repository", "blob", "pr"):
        suffix = "kb" if name == "repository" else "bytes"
        need(
            limits[f"{name}_warning_{suffix}"] < limits[f"{name}_proposed_hold_{suffix}"],
            "invalid_limit_order",
        )
    return limits


def policy(config_path, repository_id, evaluated_on):
    config = {"schema_version": 1, "overrides": [], "exceptions": []}
    if config_path is not None:
        need(config_path.is_file() and config_path.stat().st_size <= MAX_CONFIG, "config_size")
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"), object_pairs_hook=unique)
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise Unverified("invalid_config_json") from exc
    need(keys(config, {"schema_version", "overrides", "exceptions"}), "invalid_config_schema")
    need(type(config["schema_version"]) is int and config["schema_version"] == 1, "config_version")
    need(
        all(
            isinstance(config[k], list) and len(config[k]) <= 100
            for k in ("overrides", "exceptions")
        ),
        "config_bounds",
    )
    limits = LIMITS.copy()
    override_status = "DEFAULT"
    seen = set()
    for row in config["overrides"]:
        need(
            keys(row, {"repository_id", "limits", "reason", "approved_by", "expires_on"})
            and integer(row["repository_id"], 1)
            and text(row["reason"])
            and text(row["approved_by"]),
            "invalid_override",
        )
        expiry = date(row["expires_on"])
        proposed = effective_limits(row["limits"])
        need(row["repository_id"] not in seen, "duplicate_override")
        seen.add(row["repository_id"])
        if row["repository_id"] == repository_id:
            if evaluated_on < expiry:
                limits = proposed
                override_status = "DECLARED_ACTIVE"
            else:
                override_status = "EXPIRED_DEFAULT_USED"
    exceptions = []
    seen = set()
    for row in config["exceptions"]:
        need(
            keys(
                row,
                {"repository_id", "metric", "ceiling", "reason", "approved_by", "expires_on"},
                {"base", "head"},
            )
            and integer(row["repository_id"], 1)
            and isinstance(row["metric"], str)
            and row["metric"] in METRICS
            and integer(row["ceiling"])
            and text(row["reason"])
            and text(row["approved_by"]),
            "invalid_exception",
        )
        expiry = date(row["expires_on"])
        is_git = row["metric"] in GIT_METRICS
        need(
            (
                is_git
                and all(
                    isinstance(row.get(k), str) and OID.fullmatch(row[k]) for k in ("base", "head")
                )
            )
            or (not is_git and "base" not in row and "head" not in row),
            "invalid_exception_scope",
        )
        identity = (row["repository_id"], row["metric"], row.get("base"), row.get("head"))
        need(identity not in seen, "duplicate_exception_scope")
        seen.add(identity)
        if row["repository_id"] == repository_id:
            exceptions.append((row, expiry))
    return limits, override_status, exceptions


def level(value, warning, hold):
    if value >= hold:
        return "PROPOSED_HOLD"
    if value >= warning:
        return "WARNING"
    return "WITHIN_THRESHOLD"


def metric(value, warning, hold, unit, name, exceptions, evaluated_on, base, head):
    if value is None:
        return {"value": None, "unit": unit, "status": "UNVERIFIED", "exception": "NONE"}
    status = level(value, warning, hold)
    exception = "NONE"
    for row, expiry in exceptions:
        if row["metric"] != name or (
            name in GIT_METRICS and (row["base"], row["head"]) != (base, head)
        ):
            continue
        if evaluated_on >= expiry:
            exception = "EXPIRED"
        elif value > row["ceiling"]:
            exception = "CEILING_EXCEEDED"
        else:
            exception = "DECLARED_APPLICABLE"
    return {"value": value, "unit": unit, "status": status, "exception": exception}


class Git:
    def __init__(self, repo):
        self.repo = repo.resolve(strict=True)
        # Read-only local metadata; never inherit Git overrides or allow a remote transport.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(
            {
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_GLOBAL": os.devnull,
                "GIT_ATTR_NOSYSTEM": "1",
                "GIT_NO_REPLACE_OBJECTS": "1",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_ALLOW_PROTOCOL": "",
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_OPTIONAL_LOCKS": "0",
                "LC_ALL": "C",
                "LANG": "C",
            }
        )

    def call(self, *args, data=None, allowed=(0,), reason="git_query_failed"):
        try:
            p = subprocess.run(
                ["git", "-C", str(self.repo), *args],
                input=data,
                env=self.env,
                capture_output=True,
                timeout=120,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise Unverified(reason) from exc
        need(p.returncode in allowed, reason)
        return p

    def out(self, *args, **kwargs):
        return self.call(*args, **kwargs).stdout

    def setup(self):
        bare = self.out("rev-parse", "--is-bare-repository").strip() == b"true"
        root = self.out("rev-parse", "--absolute-git-dir" if bare else "--show-toplevel")
        need(Path(os.fsdecode(root.rstrip(b"\r\n"))).resolve() == self.repo, "not_repository_root")
        need(
            self.out("rev-parse", "--show-object-format").strip() == b"sha1",
            "unsupported_object_format",
        )
        need(
            self.out("rev-parse", "--is-shallow-repository").strip() == b"false", "shallow_history"
        )
        need(
            self.call(
                "config",
                "--get-regexp",
                r"^(extensions\.partialclone|remote\..*\.promisor)$",
                allowed=(0, 1),
            ).returncode
            == 1,
            "partial_history",
        )
        for path in ("info/grafts", "objects/info/alternates"):
            location = Path(os.fsdecode(self.out("rev-parse", "--git-path", path).strip()))
            if not location.is_absolute():
                location = self.repo / location
            need(not location.exists(), "alternate_or_grafted_history")
        need(not self.out("for-each-ref", "--format=%(refname)", "refs/replace"), "replace_refs")

    def graph(self, commit):
        need(isinstance(commit, str) and OID.fullmatch(commit), "invalid_commit_id")
        need(
            self.out("cat-file", "-t", commit, reason="missing_commit").strip() == b"commit",
            "not_commit",
        )
        rows = (
            self.out(
                "rev-list",
                "--objects",
                "--no-object-names",
                "--missing=print",
                commit,
                reason="incomplete_history",
            )
            .decode("ascii")
            .splitlines()
        )
        need(
            0 < len(rows) <= MAX_OBJECTS and all(OID.fullmatch(x) for x in rows),
            "incomplete_or_oversized_history",
        )
        return set(rows)

    def inventory(self, oids):
        need(0 < len(oids) <= MAX_OBJECTS, "object_limit")
        ordered = sorted(oids)
        lines = (
            self.out(
                "cat-file",
                "--batch-check=%(objectname) %(objecttype) %(objectsize)",
                data=("\n".join(ordered) + "\n").encode(),
                reason="object_inventory",
            )
            .decode("ascii")
            .splitlines()
        )
        need(len(lines) == len(ordered), "object_inventory")
        result = {}
        for expected, line in zip(ordered, lines, strict=True):
            fields = line.split(" ")
            need(
                len(fields) == 3
                and fields[0] == expected
                and fields[1] in {"blob", "tree", "commit", "tag"}
                and fields[2].isascii()
                and fields[2].isdecimal(),
                "missing_or_invalid_object",
            )
            size = int(fields[2])
            need(integer(size), "object_size_range")
            result[expected] = (fields[1], size)
        return result

    def lfs_count(self, blobs):
        # Only bounded small objects, in memory, never emit content or object IDs.
        small = sorted((oid, size) for oid, size in blobs.items() if size <= 1024)
        if not small:
            return 0
        raw = self.out(
            "cat-file",
            "--batch",
            data=("\n".join(oid for oid, _ in small) + "\n").encode(),
            reason="pointer_inspection",
        )
        at = 0
        count = 0
        for oid, size in small:
            header = f"{oid} blob {size}\n".encode()
            need(raw[at : at + len(header)] == header, "pointer_framing")
            at += len(header)
            data = raw[at : at + size]
            need(len(data) == size and raw[at + size : at + size + 1] == b"\n", "pointer_framing")
            at += size + 1
            if LFS.fullmatch(data):
                count += 1
        need(at == len(raw), "pointer_framing")
        return count


def report(args):
    evaluated = date(args.as_of)
    need(integer(args.repository_id, 1), "invalid_repository_id")
    need(
        args.github_reported_size_kb is None or integer(args.github_reported_size_kb),
        "invalid_reported_size",
    )
    need(
        all(isinstance(x, str) and OID.fullmatch(x) for x in (args.base, args.head)),
        "invalid_commit_id",
    )
    limits, override, exceptions = policy(args.config, args.repository_id, evaluated)
    common = {
        "schema_version": 1,
        "mode": "WARNING_ONLY",
        "blocking_authority": False,
        "repository_id": args.repository_id,
        "base": args.base,
        "head": args.head,
        "evaluated_on": args.as_of,
        "archive_state": args.archived,
        "override": override,
        "limits": limits,
    }
    if args.archived == "true":
        return common | {"status": "ARCHIVED_NOT_EVALUATED", "metrics": {}}
    g = Git(args.repo)
    g.setup()
    base_oids, head_oids = g.graph(args.base), g.graph(args.head)
    inventory = g.inventory(base_oids | head_oids)
    new = {oid: inventory[oid][1] for oid in head_oids - base_oids if inventory[oid][0] == "blob"}
    total = sum(new.values())
    need(integer(total), "aggregate_size_range")

    def measured(value, prefix, unit, name):
        return metric(
            value,
            limits[f"{prefix}_warning_{unit}"],
            limits[f"{prefix}_proposed_hold_{unit}"],
            unit,
            name,
            exceptions,
            evaluated,
            args.base,
            args.head,
        )

    metrics = {
        "repository_size": measured(
            args.github_reported_size_kb, "repository", "kb", "repository_size"
        ),
        "new_blob": measured(max(new.values(), default=0), "blob", "bytes", "new_blob"),
        "pr_new_blobs": measured(total, "pr", "bytes", "pr_new_blobs"),
        "growth_7d": {
            "value": None,
            "unit": "kb",
            "status": "UNVERIFIED",
            "reason": "P1_COMPARABLE_HISTORY_NOT_IMPLEMENTED",
        },
        "growth_30d": {
            "value": None,
            "unit": "kb",
            "status": "UNVERIFIED",
            "reason": "P1_COMPARABLE_HISTORY_NOT_IMPLEMENTED",
        },
    }
    return common | {
        "status": "UNVERIFIED_SCOPE" if args.archived == "unknown" else "LOCAL_BLOBS_REPORTED",
        "metrics": metrics,
        "unique_new_blobs": len(new),
        "lfs_canonical_pointer_blobs": g.lfs_count(new),
        "base_objects": len(base_oids),
        "head_objects": len(head_oids),
        "lfs_external_content_verified": False,
        "reported_repository_size_source": "CALLER_DECLARED_GITHUB_KB"
        if args.github_reported_size_kb is not None
        else None,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--base", required=True, help="exact 40-hex commit, not a ref name")
    p.add_argument("--head", required=True, help="exact 40-hex commit, not a ref name")
    p.add_argument("--repository-id", type=int, required=True)
    p.add_argument("--archived", choices=("true", "false", "unknown"), required=True)
    p.add_argument(
        "--as-of",
        required=True,
        help="explicit UTC evaluation date YYYY-MM-DD; not authenticated time",
    )
    p.add_argument("--github-reported-size-kb", type=int)
    p.add_argument("--config", type=Path)
    args = p.parse_args()
    try:
        result = report(args)
    except (Unverified, OSError, UnicodeError) as exc:
        reason = str(exc) if isinstance(exc, Unverified) else "local_io_or_encoding"
        print(
            json.dumps(
                {
                    "status": "UNVERIFIED",
                    "reason": reason,
                    "mode": "WARNING_ONLY",
                    "blocking_authority": False,
                },
                sort_keys=True,
            )
        )
        return 2
    print(json.dumps(result, sort_keys=True))
    return 2 if result["status"] == "UNVERIFIED_SCOPE" else 0


if __name__ == "__main__":
    raise SystemExit(main())
