"""Offline synthetic rule-discovery comparison; no vendor execution or file probing."""
import hashlib
import json
import re
import sys

LIMIT = 262144
MAX_RULES = 256
SHA = re.compile(r"sha256:[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
PART = re.compile(r"[A-Za-z0-9_.-]{1,96}\Z")
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
ANCHORS = {"AGENTS.md", "Agents.md", "AGENT.md", "CLAUDE.md", "Claude.md", "CLAUDE.local.md"}
BIND = {"catalog_commit", "manifest_hash", "config_revision", "lock_hash", "snapshot_hash", "renderer_version"}
FIELDS = {"path", "ignored", "link", "body_hash", "frontmatter", "always", "globs", "description"}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def fingerprint(value):
    # Same canonical JSON fingerprint as agentops.catalog.fingerprint.
    return "sha256:" + hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                                 separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "duplicate_key")
        result[key] = value
    return result


def shape(value, fields):
    require(type(value) is dict and set(value) == fields, "unknown_or_missing_field")


def path_parts(value, root=False):
    require(type(value) is str and 0 < len(value) <= 512, "unsafe_path")
    if root and value == ".":
        return ()
    parts = value.split("/")
    require(len(parts) <= 24 and all(PART.fullmatch(p) and p not in (".", "..") and
                                   not p.endswith(".") and p.split(".")[0].upper() not in RESERVED
                                   for p in parts), "unsafe_path")
    return tuple(parts)



def validate_topology(files, directories=()):
    """One conservative ASCII, case-unambiguous project-relative tree.

    File leaves and directory prefixes cannot alias; case-only alternatives
    are rejected rather than guessing platform semantics. Separate logical
    inventories invoke this independently.
    """
    nodes = {}
    for parts, leaf in [(p, "file") for p in files] + [(p, "directory") for p in directories]:
        for depth in range(1, len(parts) + 1):
            spelling = parts[:depth]
            key = tuple(p.lower() for p in spelling)
            kind = leaf if depth == len(parts) else "directory"
            previous = nodes.get(key)
            require(previous is None or previous[0] == spelling, "duplicate_or_case_collision")
            require(previous is None or previous[1] == kind, "file_directory_conflict")
            require(previous is None or kind != "file", "duplicate_or_case_collision")
            nodes[key] = (spelling, kind)


def binding(value):
    shape(value, BIND)
    require(type(value["catalog_commit"]) is str and COMMIT.fullmatch(value["catalog_commit"]), "catalog_commit")
    require(all(type(value[k]) is str and SHA.fullmatch(value[k]) for k in
                ("manifest_hash", "config_revision", "lock_hash", "snapshot_hash")), "binding_hash")
    require(value["renderer_version"] == "0.1.0", "unsupported_renderer")



def catalog_binding(manifest, lock, snapshot):
    """Derive a binding from already-parsed synthetic catalog records; no filesystem reads."""
    shape(snapshot, {"schema_version", "catalog_commit", "profile", "config_revision",
                     "renderer_version", "unreproducible", "files", "skills"})
    shape(lock, (set(snapshot) - {"files"}) | {"managed_outputs"})
    require(type(snapshot["schema_version"]) is int and snapshot["schema_version"] == 1 and
            snapshot["unreproducible"] is False, "catalog_snapshot")
    require(type(snapshot["files"]) is dict and "AGENTS.md" in snapshot["files"] and
            all(type(v) is str for v in snapshot["files"].values()), "catalog_files")
    require(all(fingerprint(lock[k]) == fingerprint(snapshot[k]) for k in set(snapshot) - {"files"}), "catalog_lock")
    require(fingerprint({k: snapshot[k] for k in ("profile", "files", "renderer_version")}) ==
            snapshot["config_revision"], "snapshot_content_hash_mismatch")
    require(lock["managed_outputs"] == [
        {"path": path, "mode": "section" if path == "AGENTS.md" else "file", "content_hash": fingerprint(content)}
        for path, content in sorted(snapshot["files"].items())], "managed_content_hash_mismatch")
    require(type(manifest) is dict and type(manifest.get("schema_version")) is int and manifest["schema_version"] == 1
            and type(manifest.get("catalog")) is dict and manifest["catalog"].get("ref") == snapshot["catalog_commit"]
            and manifest["catalog"].get("profile", "default") == snapshot["profile"], "manifest_binding")
    validate_topology([path_parts(path) for path in snapshot["files"]])
    result = {"catalog_commit":snapshot["catalog_commit"], "manifest_hash":fingerprint(manifest),
              "config_revision":snapshot["config_revision"], "lock_hash":fingerprint(lock),
              "snapshot_hash":fingerprint(snapshot), "renderer_version":snapshot["renderer_version"]}
    binding(result)
    return result


def parse_record(x):
    shape(x, FIELDS)
    parts = path_parts(x["path"])
    require(all(type(x[k]) is bool for k in ("ignored", "link", "always", "globs", "description")), "invalid_boolean")
    require(x["link"] is False, "symlink_or_junction")
    require(type(x["body_hash"]) is str and SHA.fullmatch(x["body_hash"]), "body_hash")
    require(type(x["frontmatter"]) is str and x["frontmatter"] in ("absent", "valid", "unknown"), "frontmatter")
    require(x["frontmatter"] == "valid" or not any(x[k] for k in ("always", "globs", "description")), "frontmatter_inconsistent")
    return parts


def selector(x):
    if x["frontmatter"] != "valid":
        return "UNKNOWN"
    if x["always"]:
        return "ALWAYS"
    if x["globs"]:
        return "FILE_MATCH"
    if x["description"]:
        return "RELEVANCE"
    return "MANUAL"


def classify(parts, cwd, x, surface):
    if surface == "cursor-legacy":
        return "UNKNOWN", "UNKNOWN"
    if surface == "grok-tui":
        if x["ignored"]:
            return "NOT_DISCOVERED", "NONE"
        if parts[-1] in ANCHORS and parts[:-1] == cwd[:len(parts)-1]:
            return "FULL", "ALWAYS"
        if len(parts) >= 3 and parts[:-3] == cwd[:len(parts)-3] and parts[-2] == "rules":
            family = parts[-3]
            if family in (".grok", ".cursor", ".claude") and parts[-1].endswith(".md"):
                return "FULL", "ALWAYS"
            if family == ".cursor" and parts[-1].endswith(".mdc"):
                a = selector(x)
                if a == "ALWAYS":
                    return "FULL", "ALWAYS"
                if a in ("FILE_MATCH", "RELEVANCE"):
                    return "POINTER", "UNKNOWN"
                if a == "MANUAL":
                    return "NOT_DISCOVERED", "NONE"
                return "UNKNOWN", "UNKNOWN"
        return "NOT_DISCOVERED", "NONE"
    # Desktop docs only establish root .cursor/rules MDC (including subfolders).
    # Gitignore handling and AGENTS.md scope parity are not documented here.
    if parts[:2] == (".cursor", "rules") and len(parts) >= 3:
        if parts[-1].endswith(".md"):
            return "NOT_DISCOVERED", "NONE"
        if parts[-1].endswith(".mdc") and not x["ignored"]:
            a = selector(x)
            return ("RULE", a) if a != "UNKNOWN" else ("UNKNOWN", "UNKNOWN")
    return "UNKNOWN", "UNKNOWN"


def preview(raw):
    require(type(raw) is bytes and 0 < len(raw) <= LIMIT, "input_size")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid_json")))
    shape(data, {"schema", "evidence", "expected_binding", "observed_binding", "cwd", "rules", "versions"})
    require(data["schema"] == "agentops-grok-synthetic-v1" and data["evidence"] == "synthetic_only", "unsupported_receipt")
    binding(data["expected_binding"])
    binding(data["observed_binding"])
    require(data["expected_binding"] == data["observed_binding"], "binding_drift")
    cwd = path_parts(data["cwd"], root=True)
    shape(data["versions"], {"grok-tui", "grok-desktop", "cursor-legacy"})
    require(data["versions"] == {"grok-tui": "2.0.31", "grok-desktop": "unknown", "cursor-legacy": "unknown"}, "unsupported_version")
    require(type(data["rules"]) is list and len(data["rules"]) <= MAX_RULES, "rule_count")
    records = []
    file_parts = []
    for item in data["rules"]:
        parts = parse_record(item)
        file_parts.append(parts)
        tui = classify(parts, cwd, item, "grok-tui")
        desktop = classify(parts, cwd, item, "grok-desktop")
        losses = []
        if tui != desktop:
            losses.append("surface_difference")
        if tui[0] == "POINTER":
            losses.append("no_autoattach_claim")
        if tui[0] == "FULL" and parts[-3:-1] in ((".cursor", "rules"), (".claude", "rules")) and parts[-1].endswith(".md") and item["frontmatter"] != "absent":
            losses.append("compat_frontmatter_stripped")
        if "UNKNOWN" in tui + desktop:
            losses.append("unknown_semantics")
        records.append({"path_id": fingerprint(item["path"]), "record_id": fingerprint(item), "body_hash": item["body_hash"],
                        "tui": list(tui), "desktop": list(desktop), "cursor_legacy": ["UNKNOWN", "UNKNOWN"],
                        "losses": losses})
    validate_topology(file_parts, [cwd])
    counts = {}
    for r in records:
        counts[r["body_hash"]] = counts.get(r["body_hash"], 0) + 1
    for r in records:
        if counts[r["body_hash"]] > 1:
            r["losses"].append("possible_duplicate_content")
        r["losses"].sort()
    # No raw paths, full manifests, prompts, endpoint or vendor response.
    for r in records:
        del r["body_hash"]
    records.sort(key=lambda x: x["path_id"])
    receipt = {"schema": "agentops-grok-synthetic-receipt-v1", "evidence": "SYNTHETIC_DOCUMENTED_PREDICTION",
               "binding": data["observed_binding"], "cwd_id": fingerprint(data["cwd"]),
               "rules": records, "runtime_discovery": "NOT_RUN", "activation_verified": False,
               "global_scope": "UNKNOWN", "distribution_changed": False, "rollback": "REOBSERVE_EXACT_BINDING",
               "binding_authenticated": False}
    receipt["receipt_hash"] = fingerprint(receipt)
    return receipt


def main():
    try:
        receipt = preview(sys.stdin.buffer.read(LIMIT + 1))
    except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
        # Do not echo arbitrary input or exception text.
        print(json.dumps({"status": "HOLD", "reason": "invalid_or_unbound_synthetic_input"}))
        return 1
    print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
