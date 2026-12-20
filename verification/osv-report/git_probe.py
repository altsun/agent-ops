"""Offline research only. Input domain: prevalidated synthetic evidence."""
from hashlib import sha256
import re

REPO = "https://example.invalid/synthetic/demo"
PIN = ("PyPI", "demo", "1.2")
UNKNOWN = None


def classify(span, inventory, registry, builds, graph):
    """One Git selector. No authority to change scanner coverage."""
    if not inventory or set(inventory) != set(registry) or set(builds) != set(inventory):
        return UNKNOWN
    if set(span) != {"type", "repo", "events"} or span["type"] != "GIT" or span["repo"] != REPO:
        return UNKNOWN
    events = span["events"]
    if len(events) != 2 or set(events[0]) != {"introduced"} or set(events[1]) != {"fixed"}:
        return UNKNOWN
    intro, fix = events[0]["introduced"], events[1]["fixed"]
    commits = set()
    for filename, digest in inventory.items():
        if registry[filename] != (*PIN, digest):
            return UNKNOWN
        # A separate, trusted synthetic build record and local toy rebuild.
        repo, revision, subject = builds[filename]
        if repo != REPO or subject != digest or revision not in graph:
            return UNKNOWN
        rebuilt = filename.encode() + b"\0" + graph[revision][1]
        if sha256(rebuilt).hexdigest() != digest:
            return UNKNOWN
        commits.add(revision)
    if len(commits) != 1 or intro not in graph or fix not in graph or intro == fix:
        return UNKNOWN
    return membership(intro, fix, commits.pop(), graph)


def membership(intro, fix, revision, graph):
    """Shared restricted interval over authenticated, topologically ordered parents."""
    if intro == fix or not {intro, fix, revision} <= graph.keys():
        return UNKNOWN
    # Graph from an isolated fixture, in topological order. Require complete parents.
    ancestors = {}
    for node, (parents, _) in graph.items():
        if not re.fullmatch("[0-9a-f]{40}", node) or not set(parents) <= ancestors.keys():
            return UNKNOWN
        ancestors[node] = {node}.union(*(ancestors[p] for p in parents))
    if intro not in ancestors[fix]:
        return UNKNOWN
    lineage = ancestors[revision]
    return intro in lineage and fix not in lineage


def shadow(git_result, other_gap, existing_hit):
    # Separate axes. Preserve observed hits even if evidence is incomplete.
    return existing_hit or git_result is True, other_gap or git_result is None
