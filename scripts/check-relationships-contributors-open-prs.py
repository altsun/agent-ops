"""Disconnected candidate: fixed Relationships open PR scope verification.

No provider client or live entry point. A future reviewed fixed-profile caller
must enforce route authorization and the existing bounded read-only transport.
"""

REPO = "altsun/relationships"
RID = 1234370048
BASE = "main"
FILES = ("README.md",)
TARGET = "automation/contributors-readme"
MAX_OPEN = 30
MAX_COMPARE_COMMITS = 99
MAX_COMPARE_FILES = 299


class Hold(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Hold(reason)


def scope(ns, repo, identity, base, sha, files):
    need(repo == REPO and type(identity) is int and identity == RID
         and base == BASE and type(files) is tuple and files == FILES
         and ns["oid"](sha), "relationships_scope")


def stable_identity(ns, row):
    """Reported base SHA is metadata, not the current main fence."""
    need(type(row) is dict and ns["integer"](row.get("id"))
         and ns["integer"](row.get("number")) and row.get("state") == "open", "open_identity")
    head, base = row.get("head"), row.get("base")
    need(type(head) is dict and type(base) is dict and type(head.get("repo")) is dict
         and type(base.get("repo")) is dict and ns["integer"](head["repo"].get("id"))
         and type(base["repo"].get("id")) is int and base["repo"]["id"] == RID
         and type(head.get("ref")) is str and len(head["ref"]) <= 512
         and ns["file_identity"](head["ref"]) and ns["oid"](head.get("sha"))
         and base.get("ref") == BASE and ns["oid"](base.get("sha"))
         and base["sha"] != head["sha"], "open_identity")
    return (row["id"], row["number"], head["repo"]["id"], head["ref"],
            head["sha"], base["repo"]["id"], base["ref"], base["sha"])


def listing(ns, api):
    rows = ns["pages"](api, REPO, RID, "pulls", {"state": "open", "base": BASE,
                         "sort": "created", "direction": "asc"})
    need(type(rows) is list and len(rows) <= MAX_OPEN, "open_limit")
    observed = [stable_identity(ns, row) for row in rows]
    need(len({x[0] for x in observed}) == len(observed)
         and len({x[1] for x in observed}) == len(observed), "open_duplicate")
    need(all(x[3] != TARGET for x in observed), "automation_pr_exists")
    # Membership and all identity fields, independent of page ordering.
    return tuple(sorted(observed))


def namespace_conflict(path, enrolled):
    """Git file/directory namespace intersection, component-wise and casefolded."""
    first = tuple(part.casefold() for part in path.split("/"))
    second = tuple(part.casefold() for part in enrolled.split("/"))
    n = min(len(first), len(second))
    return first[:n] == second[:n]

def path_set(ns, rows, count):
    need(type(rows) is list and type(count) is int and 0 <= count <= 300
         and len(rows) == count, "path_count")
    # Existing exact case-fold uniqueness, legitimate rename/copy previous
    # path, status and current/previous README overlap checks.
    ns["check_open_paths"](rows, count, FILES)
    # Exact name equality is not sufficient: a stale PR adding
    # README.md/child conflicts with the enrolled README.md file.
    for row in rows:
        paths = (row["filename"], row.get("previous_filename"))
        need(not any(namespace_conflict(path, enrolled) for path in paths if path is not None
                     for enrolled in FILES), "open_pr_readme_namespace_overlap")
    return frozenset((row["filename"], row["status"], row.get("previous_filename")) for row in rows)


def compare_route(ns, current, head):
    need(ns["oid"](current) and ns["oid"](head) and current != head, "compare_route")
    return "/repos/" + REPO + "/compare/" + current + "..." + head + "?per_page=100&page=1"


def compare_old_base(ns, api, current, expected, pr_paths, count):
    """One bounded immutable comparison; do not interpret old base as current."""
    head, reported = expected[4], expected[7]
    need(reported != current and reported != head, "compare_identity")
    route = compare_route(ns, current, head)
    value, link = api.compare_verified(expected, route)
    need(not link and type(value) is dict
         and ("truncated" not in value or value["truncated"] is False), "compare_incomplete")
    base, merge = value.get("base_commit"), value.get("merge_base_commit")
    need(type(base) is dict and type(merge) is dict and ns["oid"](base.get("sha"))
         and ns["oid"](merge.get("sha")) and base["sha"] == current
         and merge["sha"] == reported and value.get("status") == "diverged", "compare_identity")
    ahead, behind, total = value.get("ahead_by"), value.get("behind_by"), value.get("total_commits")
    commits = value.get("commits")
    need(type(ahead) is int and type(behind) is int and type(total) is int
         and 0 < ahead <= MAX_COMPARE_COMMITS and behind > 0 and ahead == total
         and type(commits) is list and len(commits) == total, "compare_incomplete")
    need(all(type(c) is dict and ns["oid"](c.get("sha")) for c in commits), "compare_commit_identity")
    ids = tuple(c["sha"] for c in commits)
    need(len(set(ids)) == len(ids) and current not in ids and reported not in ids
         and ids[-1] == head, "compare_commit_identity")
    rows = value.get("files")
    need(type(rows) is list and len(rows) <= MAX_COMPARE_FILES and count <= MAX_COMPARE_FILES,
         "compare_file_cap")
    need(path_set(ns, rows, count) == pr_paths, "compare_path_mismatch")


def open_scope_relationships(ns, api, repo, identity, base, sha, files, check_branch=None):
    """Fixed trusted read-only candidate; no write, no live transport included.

    The caller supplies the already approved P2 branch absence check and
    performs the usual final provider metadata/root/base check independently.
    """
    scope(ns, repo, identity, base, sha, files)
    need(callable(check_branch), "branch_check_required")
    need(ns["current"](api, REPO, BASE) == sha, "current_base_drift")
    first = listing(ns, api)
    for expected in first:
        number = expected[1]
        detail_route = "/repos/" + REPO + "/pulls/" + str(number)
        detail, _ = api.request(detail_route)
        need(stable_identity(ns, detail) == expected, "open_detail_drift")
        count = detail.get("changed_files")
        need(type(count) is int and 0 <= count <= 300, "path_count")
        rows = ns["pages"](api, REPO, RID, "pulls/" + str(number) + "/files", {})
        pr_paths = path_set(ns, rows, count)
        if expected[7] != sha:
            compare_old_base(ns, api, sha, expected, pr_paths, count)
        # Retain the before/detail/post exact identity/count observations.
        after, _ = api.request(detail_route)
        need(stable_identity(ns, after) == expected
             and type(after.get("changed_files")) is int
             and after["changed_files"] == count, "open_post_drift")
    check_branch(api, REPO, BASE, sha)
    need(listing(ns, api) == first, "open_terminal_drift")
    need(ns["current"](api, REPO, BASE) == sha, "current_base_drift")
