"""Inactive, synthetic-only admission contract for public main-push SAST."""
import json
import re
import sys

IMAGE = "semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8"
RULES_SHA256 = "34c9a94ead819ce606ba3e7811ff6cc81ab5d131458d327af1b141261529f357"
RULE_IDS = {"browser-raw-html", "browser-dynamic-code", "python-shell-true",
            "python-tls-verify-false", "python-unsafe-yaml"}
RULE_LANG = {"browser-raw-html": {"javascript","typescript"},
             "browser-dynamic-code": {"javascript","typescript"},
             "python-shell-true": {"python"},
             "python-tls-verify-false": {"python"},
             "python-unsafe-yaml": {"python"}}
SENSITIVE_TOKENS = {"secret","secrets","credential","credentials","token","tokens",
                    "password","passwords","apikey","privatekey"}
POLICY_PATHS = (".github/workflows/main-sast-advisory.yml",)
PROFILES = {
    "altsun/agent-ops": ("src/", "services/api/src/"),
    "altsun/forklens": ("src/",),
    "altsun/dependency-updater": ("js/",),
    "altsun/retry-policy-core": ("src/altsun_retry_policy/",),
    "altsun/trolailamnguoi-mirror": ("tools/",),
    "altsun/relationships": ("apps/api/src/", "apps/web/src/"),
}
LANG = {".py": "python", ".js": "javascript", ".mjs": "javascript",
        ".cjs": "javascript", ".jsx": "javascript", ".ts": "typescript",
        ".tsx": "typescript"}
DENIED = {"data", "backup", "backups", "exports", "archive", "archives", "notes",
          "medical", "hospital", "hospital-visits", "fixtures", "test", "tests",
          "node_modules", "vendor", "dist", "build", "secrets", "credentials"}
SEGMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
MAX_FILES, MAX_FILE, MAX_TOTAL = 512, 2*1024*1024, 32*1024*1024
MAX_RECORDS, MAX_INPUT = 4096, 1024*1024


def source_language(repo, path):
    if type(path) is not str or not any(path.startswith(root) for root in PROFILES[repo]):
        return None
    parts = path.split("/")
    if len(parts) > 16 or any(not SEGMENT.fullmatch(p) or p.endswith(".") for p in parts):
        return None
    if any(p.split(".")[0].upper() in {"CON","PRN","AUX","NUL",*("COM"+str(n) for n in range(1,10)),*("LPT"+str(n) for n in range(1,10))} for p in parts):
        return None
    if any(p.lower() in DENIED for p in parts[:-1]):
        return None
    for part in parts:
        tokens = re.split(r"[^A-Za-z0-9]+", re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", part))
        lower = [t.lower() for t in tokens]
        if SENSITIVE_TOKENS.intersection(lower) or any(lower[i:i+2] in (["api","key"],["private","key"]) for i in range(len(lower)-1)):
            return None
    return LANG.get("." + parts[-1].rsplit(".", 1)[-1]) if "." in parts[-1] else None


def consistent_topology(paths):
    """Validate every prefix spelling and leaf/ancestor conflict."""
    canonical, leaves, parents = {}, set(), set()
    for path in paths:
        parts = path.split("/")
        if any(not part or part in (".","..") for part in parts):
            return False
        prefixes = ["/".join(parts[:i]) for i in range(1,len(parts)+1)]
        for prefix in prefixes:
            folded = prefix.casefold()
            if folded in canonical and canonical[folded] != prefix:
                return False
            canonical[folded] = prefix
        full = prefixes[-1].casefold()
        ancestor = {p.casefold() for p in prefixes[:-1]}
        if full in leaves or full in parents or ancestor & leaves:
            return False
        leaves.add(full)
        parents.update(ancestor)
    return True


def result(status, reason, files=0, total=0, languages=()):
    return {"status": status, "reason": reason, "files": files, "bytes": total,
            "languages": sorted(set(languages)), "scope": "synthetic-admission-only",
            "scan_executed": False, "authority": False}


def admitted(data):
    fields = {"scope", "repository", "owner", "event", "ref", "default_branch",
              "public", "fork", "archived", "head", "checkout", "permissions",
              "runner", "changes_complete", "tree_complete", "changed", "inventory"}
    if type(data) is not dict or set(data) != fields or data["scope"] != "synthetic":
        return result("UNKNOWN", "schema")
    repo = data["repository"]
    if type(repo) is not str or repo not in PROFILES:
        return result("HOLD", "profile_not_enrolled")
    if not (data["owner"] == "altsun" and data["event"] == "push"
            and data["ref"] == "refs/heads/main" and data["default_branch"] == "main"
            and data["public"] is True and data["fork"] is False and data["archived"] is False):
        return result("HOLD", "event_scope")
    if data["permissions"] != {"contents": "read"} or data["runner"] != "github-hosted-ubuntu":
        return result("HOLD", "execution_scope")
    if not all(type(data[k]) is str and SHA.fullmatch(data[k]) for k in ("head", "checkout")) or data["head"] != data["checkout"]:
        return result("UNKNOWN", "revision_binding")
    if data["changes_complete"] is not True or data["tree_complete"] is not True:
        return result("UNKNOWN", "incomplete_inventory")
    changed, inventory = data["changed"], data["inventory"]
    if type(changed) is not list or type(inventory) is not list or len(changed)>MAX_RECORDS or len(inventory)>MAX_RECORDS:
        return result("UNKNOWN", "inventory_bound")
    if any(type(p) is not str for p in changed):
        return result("UNKNOWN", "changed_schema")
    if not any(p in POLICY_PATHS or source_language(repo,p) for p in changed):
        return result("NOT_APPLICABLE", "outside_profile_paths")
    selected, total, langs, topology = [], 0, [], []
    for row in inventory:
        if type(row) is not dict or set(row) != {"path", "mode", "type", "size"} or type(row["path"]) is not str:
            return result("UNKNOWN", "inventory_schema")
        path = row["path"]
        if any(path.casefold().startswith(root.casefold()) or path.casefold() == root.rstrip("/").casefold() for root in PROFILES[repo]):
            topology.append(path)
        lang = source_language(repo, path)
        if lang is None:
            continue
        if row["mode"] not in ("100644","100755") or row["type"] != "blob":
            return result("HOLD", "non_regular_source")
        if type(row["size"]) is not int or not 0 < row["size"] <= MAX_FILE:
            return result("HOLD", "source_size")
        selected.append(path)
        total += row["size"]
        langs.append(lang)
        if len(selected)>MAX_FILES or total>MAX_TOTAL:
            return result("HOLD", "source_budget")
    if not consistent_topology(topology):
        return result("UNKNOWN", "inconsistent_source_topology")
    if not selected:
        return result("UNKNOWN", "no_applicable_source")
    return result("PROPOSED", "bounded_profile", len(selected), total, langs)


def receipt_summary(repo, expected, receipt):
    """Synthetic normalized receipt profile; not a live scanner adapter."""
    unknown = {"status": "NOT_VERIFIED", "counts": {}, "files": 0}
    if type(repo) is not str or repo not in PROFILES or type(expected) is not list or not 0 < len(expected) <= MAX_FILES:
        return unknown
    if any(not source_language(repo,p) for p in expected) or not consistent_topology(expected):
        return unknown
    if type(receipt) is not dict or set(receipt) != {"scanned", "errors", "findings"}:
        return unknown
    if receipt["errors"] != [] or type(receipt["scanned"]) is not list:
        return unknown
    scanned = receipt["scanned"]
    if any(type(p) is not str for p in scanned) or sorted(scanned) != sorted(expected):
        return unknown
    findings = receipt["findings"]
    if type(findings) is not list or len(findings)>4096:
        return unknown
    counts = {}
    for f in findings:
        if type(f) is not dict or set(f) != {"rule", "path", "line"}:
            return unknown
        if type(f["rule"]) is not str or f["path"] not in expected:
            return unknown
        if source_language(repo, f["path"]) not in RULE_LANG.get(f["rule"], set()):
            return unknown
        if type(f["line"]) is not int or not 0 < f["line"] <= MAX_FILE:
            return unknown
        counts[f["rule"]] = counts.get(f["rule"],0)+1
    return {"status":"SYNTHETIC_RECEIPT_COMPLETE", "counts":counts, "files":len(expected)}


def caller_text(repo):
    """Non-runnable caller sketch; immutable central commit is not assigned."""
    roots = PROFILES[repo]
    paths = "\n".join("      - '" + root + "**'" for root in roots)
    return f"""# INACTIVE SKETCH ONLY; do not install as a workflow.
name: Main SAST advisory
on:
  push:
    branches: [main]
    paths:
{paths}
      - '.github/workflows/main-sast-advisory.yml'
permissions:
  contents: read
jobs:
  advisory:
    if: >-
      github.repository == '{repo}' &&
      github.repository_owner == 'altsun' &&
      github.ref == 'refs/heads/main' &&
      github.event.repository.default_branch == 'main' &&
      github.event.repository.private == false &&
      github.event.repository.fork == false &&
      github.event.repository.archived == false
    uses: altsun/agent-ops/.github/workflows/main-sast-advisory.yml@REVIEWED_CENTRAL_COMMIT_REQUIRED
"""


def unique(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate")
        out[key] = value
    return out


def main():
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT+1)
        if not raw or len(raw)>MAX_INPUT:
            raise ValueError("bound")
        data = json.loads(raw, object_pairs_hook=unique,
                          parse_constant=lambda _: (_ for _ in ()).throw(ValueError("constant")))
        r = admitted(data)
    except (ValueError, UnicodeError, RecursionError):
        r = result("UNKNOWN", "input")
    print(json.dumps(r, sort_keys=True, separators=(",",":")))
    return 0 if r["status"] in ("PROPOSED","NOT_APPLICABLE") else 2


if __name__ == "__main__":
    raise SystemExit(main())
