"""Disconnected read-only contributors plan replay; synthetic GET transcript only."""
import ast
import base64
import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".github/workflows/contributors-readme.yml"
SOURCE_SHA = "a36d264a58cfb8f33610bed376a641c63ffcecb1789e3692036e12f7f6b16799"
SOURCE_BLOB = "86653ca430f0d792d247169bb8cb61863900aadd"
INPUT_LIMIT = 8 * 1024 * 1024
READ_LIMIT = 180
ALLOWED = frozenset(("altsun/forklens", "altsun/manga-reader", "altsun/relationships", "altsun/dependency-updater", "altsun/phi-calculator"))
PURE = frozenset(("need", "integer", "oid", "blob", "exact_json", "pages", "census", "render",
                  "acknowledged", "prior_generated", "update", "tree_blobs", "readme", "current",
                  "file_identity", "check_open_paths"))
CONSTANTS = frozenset(("OWNER_ID", "REPOS", "START", "END", "ACK", "BRANCH", "MAX_PAGES", "LOGIN", "OID", "STAMP"))


class Hold(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Hold(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def shape(value, keys):
    need(type(value) is dict and set(value) == set(keys), "fixture_shape")


def load_pure(raw):
    """Only exact pinned source; compile an explicit pure-function subset, not the writer."""
    need(type(raw) is bytes and digest(raw) == SOURCE_SHA, "pinned_source_mismatch")
    need(hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest() == SOURCE_BLOB,
         "pinned_blob_mismatch")
    text = raw.decode("utf-8")
    mark = "          python3 - <<'PY'\n"
    need(text.count(mark) == 1, "writer_source_shape")
    lines = text.split(mark)[1].splitlines()
    need(lines[-1] == "          PY" and all(not line or line.startswith("          ") for line in lines[:-1]),
         "writer_source_shape")
    parsed = ast.parse("\n".join(line[10:] if line else "" for line in lines[:-1]))
    selected = []
    found = set()
    for node in parsed.body:
        name = None
        if isinstance(node, ast.FunctionDef) and node.name in PURE:
            name = node.name
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in CONSTANTS:
            name = node.targets[0].id
        if name is not None:
            need(name not in found, "duplicate_pure_symbol")
            found.add(name)
            selected.append(node)
    need(found == PURE | CONSTANTS, "missing_pure_symbol")
    # Only the explicit pinned definitions; no imports, writer reconcile/main,
    # HTTP client or GraphQL mutation are present in this module.
    ns = {"__builtins__": __builtins__, "Hold": Hold, "base64": base64, "re": re, "json": json,
          "hashlib": hashlib, "datetime": datetime, "urlencode": urlencode,
          "urlsplit": urlsplit, "parse_qs": parse_qs}
    exec(compile(ast.Module(body=selected, type_ignores=[]), "<pinned pure contributor functions>", "exec"), ns)
    need(not any(key in ns for key in ("GitHub", "reconcile", "main", "graphql_call", "Request", "build_opener")),
         "writer_symbol_loaded")
    return ns


class FixtureReads:
    """Exact offline GET observations, one-use order, no filesystem/API transport."""
    def __init__(self, entries, repo):
        need(type(entries) is list and 0 < len(entries) <= READ_LIMIT, "fixture_read_limit")
        self.entries = entries
        self.repo = repo
        self.count = 0

    def request(self, route, method="GET", body=None, missing=False):
        need(method == "GET" and body is None and type(missing) is bool, "non_read_request")
        need(type(route) is str and route.startswith("/repos/" + self.repo + "/") or route == "/repos/" + self.repo,
             "route_scope")
        need(self.count < len(self.entries), "missing_observation")
        e = self.entries[self.count]
        shape(e, ("route", "status", "value", "link"))
        need(route == e["route"] and type(e["status"]) is int and type(e["link"]) is str, "observation_identity")
        self.count += 1
        if e["status"] == 404:
            need(missing and e["value"] is None and not e["link"], "missing_observation_identity")
            return None, ""
        need(e["status"] == 200, "observation_status")
        need(len(canonical(e["value"])) <= INPUT_LIMIT and len(e["link"]) <= 16384, "observation_size")
        return e["value"], e["link"]

    def finish(self):
        need(self.count == len(self.entries), "extra_observation")


def open_identity(ns, row, identity, base, sha):
    """Exact stable competing PR identity, not merely its mutable number."""
    need(type(row) is dict and ns["integer"](row.get("id")) and ns["integer"](row.get("number"))
         and row.get("state") == "open", "open_pr_identity")
    head, target = row.get("head"), row.get("base")
    need(type(head) is dict and type(target) is dict and type(head.get("repo")) is dict
         and type(target.get("repo")) is dict and ns["integer"](head["repo"].get("id"))
         and type(target["repo"].get("id")) is int and target["repo"]["id"] == identity
         and type(head.get("ref")) is str and len(head["ref"]) <= 512
         and ns["file_identity"](head["ref"]) and ns["oid"](head.get("sha"))
         and target.get("ref") == base and ns["oid"](target.get("sha")) and target["sha"] == sha,
         "open_pr_identity")
    return (row["id"], row["number"], head["repo"]["id"], head["ref"], head["sha"],
            target["repo"]["id"], target["ref"], target["sha"])


def open_scope(ns, api, repo, identity, base, sha, files, check_branch=None):
    rows = ns["pages"](api, repo, identity, "pulls", {"state":"open","base":base,"sort":"created","direction":"asc"})
    need(len(rows) <= 30, "open_pr_limit")
    ids, numbers = set(), set()
    for row in rows:
        expected = open_identity(ns, row, identity, base, sha)
        uid, n = expected[:2]
        need(uid not in ids and n not in numbers, "duplicate_open_pr_identity")
        ids.add(uid)
        numbers.add(n)
        need(row["head"]["ref"] != ns["BRANCH"], "automation_pr_exists")
        detail, _ = api.request(f"/repos/{repo}/pulls/{n}")
        need(open_identity(ns, detail, identity, base, sha) == expected, "open_pr_identity_drift")
        count = detail.get("changed_files")
        need(type(count) is int and 0 <= count <= 300, "open_pr_file_scope_unverified")
        paths = ns["pages"](api, repo, identity, f"pulls/{n}/files", {})
        ns["check_open_paths"](paths, count, files)
        after, _ = api.request(f"/repos/{repo}/pulls/{n}")
        need(open_identity(ns, after, identity, base, sha) == expected and
             type(after.get("changed_files")) is int and after["changed_files"] == count,
             "open_pr_post_files_drift")
    if check_branch is None:
        existing, _ = api.request(f"/repos/{repo}/git/ref/heads/{ns['BRANCH']}", missing=True)
        need(existing is None, "automation_branch_exists")
    else:
        check_branch(api, repo, base, sha)


def plan(value, ns):
    shape(value, ("schema", "evidence", "repository", "event", "ref", "sha", "reads"))
    repo = value["repository"]
    need(value["schema"] == "contributors-planner-synthetic-v1" and value["evidence"] == "synthetic_only"
         and type(repo) is str and repo in ALLOWED, "planner_scope")
    identity, base, fork, files = ns["REPOS"][repo]
    sha = value["sha"]
    need(value["event"] in ("schedule", "workflow_dispatch")
         and (repo != "altsun/phi-calculator" or value["event"] == "workflow_dispatch")
         and value["ref"] == "refs/heads/"+base
         and ns["oid"](sha), "caller_scope")
    api = FixtureReads(value["reads"], repo)
    return plan_from_reader(ns, repo, identity, base, fork, files, sha, api)


def plan_from_reader(ns, repo, identity, base, fork, files, sha, api, *,
                     evidence="SYNTHETIC_ONLY", provider_calls=False, check_branch=None,
                     relationships_open_scope=None):
    """Shared read-only core; external reader must independently enforce scope."""
    need(relationships_open_scope is None or (repo=="altsun/relationships"
         and callable(relationships_open_scope)), "relationships_open_scope")
    meta, _ = api.request(f"/repos/{repo}")
    need(type(meta) is dict and meta.get("full_name") == repo and type(meta.get("id")) is int
         and meta["id"] == identity and meta.get("private") is False and meta.get("archived") is False
         and meta.get("disabled") is False and meta.get("fork") is fork and meta.get("default_branch") == base
         and type(meta.get("owner")) is dict and type(meta["owner"].get("id")) is int
         and meta["owner"]["id"] == ns["OWNER_ID"], "repository_scope")
    need(ns["current"](api, repo, base) == sha, "base_drift")
    q = {"state":"closed","base":base,"sort":"created","direction":"asc"}
    first = ns["census"](ns["pages"](api, repo, identity, "pulls", q), identity, base)
    second = ns["census"](ns["pages"](api, repo, identity, "pulls", q), identity, base)
    need(first == second, "census_drift")
    need(bool(first[1]), "empty_contributor_set")
    changes = {}
    originals = {}
    blobs = ns["tree_blobs"](api, repo, sha, files)
    for path in files:
        raw = ns["readme"](api, repo, path, sha, blobs[path])
        pending = ns["acknowledged"](raw, first[1])
        ns["prior_generated"](raw, repo, first[1])
        new = ns["update"](raw, ns["render"](repo, pending))
        originals[path] = raw
        if new != raw:
            changes[path] = new
    need(ns["current"](api, repo, base) == sha, "base_drift")
    if changes:
        scope_check = open_scope if relationships_open_scope is None else relationships_open_scope
        scope_check(ns, api, repo, identity, base, sha, files, check_branch)
        need(ns["current"](api, repo, base) == sha, "base_drift")
    api.finish()
    # Only digests and counts leave the synthetic planner, never author IDs,
    # contributor names, README text, paths outside fixed public README names.
    receipt = {"schema":"contributors-planner-receipt-v1", "evidence":evidence,
               "status":"PROPOSAL_ONLY" if changes else "NO_CHANGE",
               "source_blob":SOURCE_BLOB, "repository":repo, "repository_id":identity,
               "base":sha, "closed_count":len(first[0]), "eligible_contributors":len(first[1]),
               "census_sha256":digest(canonical(first[0])), "read_count":api.count,
               "changes":[{"path":p,"old_blob":blobs[p],"new_blob":ns["blob"](new),
                           "old_sha256":digest(originals[p]),"new_sha256":digest(new)}
                          for p,new in sorted(changes.items())],
               "writer_authority":False, "actual_provider_calls":provider_calls,
               "runtime_schedule":False, "live_transport_verified":False}
    receipt["plan_sha256"] = digest(canonical(receipt))
    return receipt, originals, changes


def main():
    try:
        raw = sys.stdin.buffer.read(INPUT_LIMIT + 1)
        need(0 < len(raw) <= INPUT_LIMIT, "input_size")
        ns = load_pure(SOURCE.read_bytes())
        value = ns["exact_json"](raw)
        receipt, _, _ = plan(value, ns)
        print(json.dumps(receipt, sort_keys=True, separators=(",", ":")))
        return 0
    except (OSError, ValueError, TypeError, KeyError, AttributeError, UnicodeError, RecursionError, OverflowError):
        print('{"status":"HOLD","reason":"invalid_or_incomplete_synthetic_plan","writer_authority":false}')
        return 1


if __name__ == "__main__":
    sys.exit(main())
