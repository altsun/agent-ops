"""Build and score an offline historical reviewer benchmark; never dispatch a review."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path, PurePosixPath, PureWindowsPath
from tempfile import TemporaryDirectory

from deepseek_review_pilot import (
    GUIDANCE,
    MAX_CALLS,
    MAX_INPUT_BYTES,
    REPOS,
    PilotError,
    canonical,
    exact,
    plan,
    read_json,
    require,
    safe_path,
    valid_sha,
    valid_text,
    validate_findings,
)
from score_deepseek_review_pilot import BASELINE_STATES, MODEL_STATES, VERDICTS, paths, score

REVIEWERS = ("codex", "coderabbit")
MAX_GIT_METADATA_BYTES = 32_768
MAX_GIT_BLOB_BYTES = 65_536
HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def identity(row):
    return row["repo"], row["pr"], row["head_sha"]


def pr_url(row):
    return f'https://github.com/{row["repo"]}/pull/{row["pr"]}'


def source_url(value, row):
    return isinstance(value, str) and bool(re.fullmatch(
        re.escape(pr_url(row)) + r"(?:#(?:issuecomment-|pullrequestreview-|discussion_r)\d+)?",
        value,
    ))


def context_ref(value):
    exact(value, "path", "first", "last")
    require(safe_path(value["path"]), "invalid context path")
    first, last = value["first"], value["last"]
    require(type(first) is int and type(last) is int and 1 <= first <= last <= 100000,
            "invalid context range")


def inventory(data):
    exact(data, "version", "cases")
    require(type(data["version"]) is int and data["version"] == 1, "invalid inventory version")
    rows = data["cases"]
    require(isinstance(rows, list) and len(rows) <= MAX_CALLS, "too many candidates")
    seen = set()
    for row in rows:
        exact(row, "repo", "pr", "head_sha", "base_sha", "public", "closed", "kind",
              "pr_url", "visibility_url", "context", "baselines", "known_findings")
        repo, pr, sha = identity(row)
        require(isinstance(repo, str) and repo in REPOS, "repository not allowlisted")
        require(type(pr) is int and 0 < pr <= 2**31 - 1, "invalid PR")
        require(valid_sha(sha) and valid_sha(row["base_sha"]) and sha != row["base_sha"],
                "invalid immutable refs")
        require((repo, pr) not in seen, "duplicate PR")
        seen.add((repo, pr))
        require(type(row["public"]) is bool and type(row["closed"]) is bool,
                "invalid visibility/state flags")
        require(row["kind"] in ("behavior", "dependency-only"), "invalid case type")
        require(row["pr_url"] == pr_url(row)
                and row["visibility_url"] == f"https://github.com/{repo}",
                "invalid PR provenance")
        if row["context"] is not None:
            exact(row["context"], "requirement", "verification")
            for ref in row["context"].values():
                context_ref(ref)
        exact(row["baselines"], *REVIEWERS)
        for reviewer in REVIEWERS:
            ref = row["baselines"][reviewer]
            exact(ref, "status", "head_sha", "receipt_url", "scope", "scope_url", "paths")
            require(ref["status"] in BASELINE_STATES, "invalid baseline state")
            require(valid_sha(ref["head_sha"]) or (
                ref["head_sha"] is None and ref["status"] != "complete"), "invalid baseline SHA")
            require(ref["receipt_url"] is None or source_url(ref["receipt_url"], row),
                    "invalid review receipt URL")
            require(ref["scope"] in ("unknown", "selected", "attested"), "invalid scope state")
            require(ref["scope_url"] is None or source_url(ref["scope_url"], row),
                    "invalid scope source URL")
            coverage = paths(ref["paths"])
            if ref["status"] == "complete":
                require(ref["receipt_url"] is not None, "complete receipt needs source")
            if ref["scope"] == "unknown":
                require(not coverage, "unknown scope cannot claim paths")
            else:
                require(ref["status"] == "complete" and coverage and ref["scope_url"] is not None,
                        "known scope needs complete receipt and source")
        known = row["known_findings"]
        require(isinstance(known, list) and len(known) <= 100, "invalid known findings")
        keys = set()
        for finding in known:
            exact(finding, "reviewer", "head_sha", "key", "path", "line", "url", "evidence")
            require(finding["reviewer"] in REVIEWERS and finding["head_sha"] == sha,
                    "known finding not at benchmark head")
            key = finding["key"]
            require(isinstance(key, str) and re.fullmatch(r"[a-z0-9-]{1,80}", key)
                    and key not in keys, "invalid known finding key")
            keys.add(key)
            require(safe_path(finding["path"]) and type(finding["line"]) is int
                    and finding["line"] > 0, "invalid known finding location")
            require(source_url(finding["url"], row) and valid_text(finding["evidence"], 1000),
                    "known finding lacks evidence")
    return rows


def eligibility(row):
    """Only an attested same-head comparison may proceed to source verification."""
    if not row["public"] or not row["closed"] or row["kind"] != "behavior":
        return "ineligible-pr"
    refs = [row["baselines"][name] for name in REVIEWERS]
    if any(ref["status"] != "complete" or ref["head_sha"] != row["head_sha"] for ref in refs):
        return "baseline-not-at-head"
    if any(ref["scope"] != "attested" for ref in refs):
        return "baseline-scope-unattested"
    if not set(refs[0]["paths"]) & set(refs[1]["paths"]):
        return "no-common-coverage"
    if row["context"] is None:
        return "missing-pinned-context"
    return None


def bounded_command(command, env, max_bytes, timeout=30):
    # A single caller owns this pipe. Killing the immediate child does not
    # close an inherited writer in a descendant. Never block reading EOF.
    require(type(max_bytes) is int and 0 <= max_bytes <= MAX_GIT_BLOB_BYTES,
            "invalid local git byte budget")
    require(type(timeout) in (int, float) and 0 < timeout <= 300,
            "invalid local git time budget")
    deadline = time.monotonic() + timeout
    child = subprocess.Popen(
        command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, bufsize=0,
    )
    stream = child.stdout
    output = bytearray()
    try:
        require(stream is not None, "local git stdout unavailable")
        try:
            # Python 3.12+ supports nonblocking stdout pipes on Windows and POSIX.
            os.set_blocking(stream.fileno(), False)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    chunk = stream.read(min(8192, max_bytes - len(output) + 1))
                except BlockingIOError:
                    chunk = None
                if chunk is None:
                    time.sleep(min(0.01, remaining))
                    continue
                if not chunk:
                    break
                if len(chunk) > max_bytes - len(output):
                    raise PilotError("local git output exceeds limit")
                output.extend(chunk)
        except PilotError:
            raise
        except (OSError, ValueError) as exc:
            raise PilotError("local git stdout unavailable") from exc
        code = child.wait(timeout=max(0.0, deadline - time.monotonic()))
        if time.monotonic() > deadline:
            raise subprocess.TimeoutExpired(command, timeout)
        require(code == 0, "local git object or command unavailable")
        return bytes(output)
    finally:
        output.clear()
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass
        if child.poll() is None:
            try:
                child.kill()
                child.wait(timeout=1)
            except (OSError, subprocess.TimeoutExpired):
                pass


def git_executable(source):
    """Select only an explicit absolute PATH entry, never an implicit cwd."""
    windows = os.name == "nt"
    name = "git.exe" if windows else "git"
    for field in source.get("PATH", "").split(os.pathsep):
        directory = Path(field.strip('"') if windows else field)
        if not directory.is_absolute() or (windows and directory.anchor.startswith("\\\\")):
            continue
        try:
            candidate = (directory / name).resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if (candidate.is_file() and os.access(candidate, os.X_OK)
                and os.pathsep not in str(candidate.parent)
                and (not windows or (candidate.suffix.casefold() == ".exe"
                                     and not candidate.anchor.startswith("\\\\")))):
            return candidate
    raise PilotError("absolute local Git executable unavailable")


def git_environment(source, executable, windows, object_directory=None):
    """Explicit bootstrap and fixed Git restrictions; no ambient user tokens/config."""
    path_type = PureWindowsPath if windows else PurePosixPath
    path = path_type(str(executable))
    require(path.is_absolute() and (not windows or not path.anchor.startswith("\\\\")),
            "Git executable must be absolute and local")
    separator = ";" if windows else ":"
    require(separator not in str(path.parent), "Git executable parent contains PATH separator")
    if windows:
        system_root = path_type(source.get("SYSTEMROOT", ""))
        require(system_root.is_absolute() and not system_root.anchor.startswith("\\\\"),
                "Windows system root required")
        require(separator not in str(system_root), "Windows system root contains PATH separator")
        env = {"SYSTEMROOT": str(system_root), "WINDIR": str(system_root),
               "PATH": str(path.parent) + ";" + str(system_root / "System32")}
        null = "NUL"
    else:
        env = {"PATH": str(path.parent) + ":/usr/bin:/bin"}
        null = "/dev/null"
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=null, GIT_ATTR_NOSYSTEM="1",
               GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0")
    if object_directory is not None:
        objects = path_type(str(object_directory))
        require(objects.is_absolute() and (not windows or not objects.anchor.startswith("\\\\")),
                "Git object directory must be absolute and local")
        env["GIT_OBJECT_DIRECTORY"] = str(objects)
    return env


def git(repo, *args, max_bytes=MAX_GIT_METADATA_BYTES, object_directory=None):
    # Do not allow lazy fetch, external transport, replace refs, or external diff drivers.
    executable = git_executable(os.environ)
    env = git_environment(os.environ, executable, os.name == "nt", object_directory)
    return bounded_command(
        [str(executable), "--no-replace-objects", "--literal-pathspecs", "-c",
         f"core.attributesFile={os.devnull}", "-C", str(repo), *args],
        env, max_bytes,
    )


def git_text(repo, *args, **limits):
    return git(repo, *args, **limits).decode("utf-8", errors="strict")


@contextmanager
def isolated_renderer(source):
    raw = git_text(source, "rev-parse", "--path-format=absolute", "--git-path", "objects")
    objects = Path(raw.removesuffix("\n"))
    require(objects.is_absolute() and objects.is_dir(), "local Git object directory unavailable")
    # A fresh bare metadata directory reads the pinned objects without inheriting
    # checkout, index, attributes, grafts, or repository-local diff settings.
    with TemporaryDirectory(prefix="agentops-diff-") as directory:
        repo = Path(directory)
        git(repo, "init", "--quiet", "--bare", "--template=", "--object-format=sha1")

        def read(*args, **limits):
            return git_text(repo, *args, object_directory=objects, **limits)

        yield read


def added_lines(patch):
    anchors = []
    new_line = None
    for line in patch.removesuffix("\n").split("\n"):
        match = HUNK.match(line)
        if match:
            new_line = int(match.group(1))
        elif new_line is not None:
            if line.startswith("+"):
                anchors.append(new_line)
                new_line += 1
            elif line.startswith(" "):
                new_line += 1
            elif not line.startswith(("-", "\\")):
                raise PilotError("unsupported patch content")
    require(anchors and anchors == sorted(set(anchors)), "no unique added-line anchors")
    return anchors


def regular_blob_id(read, sha, path, *, optional=False):
    entry = read("ls-tree", "-z", sha, "--", path)
    if not entry and optional:
        return None
    header, _, name = entry.partition("\t")
    mode, _, oid = header.rpartition(" blob ")
    require(name == path + "\0" and mode in ("100644", "100755") and valid_sha(oid),
            "non-regular or missing source")
    size = read("cat-file", "-s", oid, max_bytes=32).strip()
    require(size.isascii() and size.isdecimal() and int(size) <= MAX_GIT_BLOB_BYTES,
            "source blob exceeds limit")
    return oid


def git_source_lines(source):
    # Git line ranges count LF only. Remove CR only as part of a CRLF terminator.
    terminated = source.split("\n")
    tail = terminated.pop()
    lines = [line.removesuffix("\r") for line in terminated]
    return [*lines, tail] if tail else lines


def read_context(read, head, ref):
    oid = regular_blob_id(read, head, ref["path"])
    source = read("cat-file", "blob", oid, max_bytes=MAX_GIT_BLOB_BYTES)
    lines = git_source_lines(source)
    require(ref["last"] <= len(lines), "context outside pinned source")
    value = "\n".join(lines[ref["first"] - 1:ref["last"]])
    require(valid_text(value, 3000), "missing or oversized context")
    return value


def validate_known_anchors(findings, changes):
    anchors = {(change["path"], line) for change in changes for line in change["new_lines"]}
    require(all((finding["path"], finding["line"]) in anchors for finding in findings),
            "known finding not at pinned changed line")


PATCH_CONTEXT_FLAGS = ("--unified=3", "--inter-hunk-context=0")


def model_request(row, root):
    repo = root / row["repo"]
    require(repo.is_dir(), "local repository unavailable")
    with isolated_renderer(repo) as read:
        return pinned_request(row, read)


def render_pinned_changes(row, read):
    base, head = row["base_sha"], row["head_sha"]
    for sha in (base, head):
        require(read("cat-file", "-t", sha).strip() == "commit", "not a commit")
    require(read("merge-base", "--all", base, head).strip() == base,
            "base is not the unique pinned merge base")
    flags = ("--no-ext-diff", "--no-textconv", "--no-renames", "--no-color", "--no-relative",
             "--ignore-submodules=none", "--diff-algorithm=myers", "--no-indent-heuristic",
             "--full-index")
    raw_paths = read("diff", *flags, "--name-only", "-z", base, head, "--")
    changed = sorted(raw_paths.rstrip("\0").split("\0"))
    require(1 <= len(changed) <= 25 and all(safe_path(p) for p in changed), "unsupported changes")
    changes = []
    remaining = MAX_INPUT_BYTES
    for path in changed:
        regular_blob_id(read, base, path, optional=True)
        regular_blob_id(read, head, path)
        patch = read("-c", "diff.suppressBlankEmpty=false", "diff", *flags, *PATCH_CONTEXT_FLAGS,
                     "--src-prefix=a/", "--dst-prefix=b/", base, head, "--", path,
                     max_bytes=remaining)
        remaining -= len(patch.encode("utf-8"))
        changes.append({"path": path, "diff": patch, "new_lines": added_lines(patch)})
    return changes


def pinned_request(row, read):
    changes = render_pinned_changes(row, read)
    changed = {change["path"] for change in changes}
    for ref in row["baselines"].values():
        require(set(ref["paths"]) <= changed, "coverage outside pinned diff")
    validate_known_anchors(row["known_findings"], changes)
    # Only source-side fields enter the model request. No baseline receipts or labels.
    case = {k: row[k] for k in ("repo", "pr", "head_sha", "public", "closed", "kind")}
    for field in ("requirement", "verification"):
        case[field] = read_context(read, row["head_sha"], row["context"][field])
    case["changes"] = changes
    preview = plan({"version": 1, "budget_microusd": 0, "cases": [case]})
    return {"guidance": GUIDANCE, "review": preview["envelope"]["requests"][0]}


def prepare(rows, root=None):
    requests, excluded = {}, Counter()
    for row in rows:
        reason = eligibility(row)
        if reason is None:
            if root is None:
                reason = "source-not-verified"
            else:
                try:
                    requests[identity(row)] = model_request(row, root)
                except (PilotError, OSError, UnicodeError, subprocess.TimeoutExpired):
                    reason = "source-or-payload-unverified"
        if reason:
            excluded[reason] += 1
    return requests, excluded


def observations(data, rows):
    exact(data, "version", "inventory_sha256", "observations")
    require(type(data["version"]) is int and data["version"] == 1, "invalid observations version")
    require(data["inventory_sha256"] == digest({"version": 1, "cases": rows}),
            "observation inventory digest mismatch")
    entries = data["observations"]
    require(isinstance(entries, list) and len(entries) <= MAX_CALLS, "too many observations")
    expected = {(r["repo"], r["pr"]) for r in rows}
    result = {}
    for obs in entries:
        exact(obs, "repo", "pr", "head_sha", "request_sha256", "origin", "model", "run_evidence",
              "status", "findings", "judgments")
        repo, pr, sha = identity(obs)
        require(isinstance(repo, str) and type(pr) is int and (repo, pr) in expected
                and valid_sha(sha), "unknown observation identity")
        require((repo, pr) not in result, "duplicate observation")
        require(isinstance(obs["request_sha256"], str)
                and re.fullmatch(r"[0-9a-f]{64}", obs["request_sha256"]), "invalid request digest")
        require(obs["origin"] in ("observed", "synthetic", "offline-fake-only"), "unknown origin")
        require(obs["status"] in MODEL_STATES, "invalid model status")
        require(valid_text(obs["model"], 100) and valid_text(obs["run_evidence"], 500),
                "missing observation provenance")
        if obs["status"] != "complete":
            require(obs["findings"] is None and obs["judgments"] is None,
                    "incomplete output cannot claim findings")
        result[(repo, pr)] = obs
    return result


def adjudicate(row, request, obs):
    if obs is None or obs["origin"] != "observed":
        return None, "no-observed-model-result"
    if identity(obs) != identity(row) or obs["request_sha256"] != digest(request):
        return None, "stale-model-result"
    if obs["status"] != "complete":
        return None, "deepseek-inconclusive"
    # A declared observed run is a human attestation, not a cryptographic provider receipt.
    if not obs["model"].lower().startswith("deepseek"):
        return None, "wrong-model"
    try:
        validate_known_anchors(row["known_findings"], request["review"]["changes"])
        validate_findings(obs["findings"], request["review"])
        judgments = obs["judgments"]
        require(isinstance(judgments, list) and len(judgments) == len(obs["findings"]),
                "incomplete adjudication")
        known = {f["key"] for f in row["known_findings"]}
        out = []
        for finding, judgment in zip(obs["findings"], judgments, strict=True):
            exact(judgment, "finding_sha256", "key", "verdict", "evidence")
            require(judgment["finding_sha256"] == digest(finding), "judgment not bound to finding")
            key, verdict = judgment["key"], judgment["verdict"]
            require(isinstance(key, str) and bool(re.fullmatch(r"[a-z0-9-]{1,80}", key)),
                    "invalid root-cause key")
            require(verdict in VERDICTS and verdict != "unjudged", "unjudged finding")
            require(not (verdict == "new" and key in known), "known issue declared new")
            require(valid_text(judgment["evidence"], 500), "missing adjudication evidence")
            out.append({"key": key, "path": finding["path"], "verdict": verdict,
                        "evidence": judgment["evidence"]})
        require(len({f["key"] for f in out}) == len(out), "duplicate root-cause key")
    except (PilotError, TypeError, KeyError):
        return None, "invalid-or-unjudged-findings"
    result = {k: row[k] for k in ("repo", "pr", "head_sha")}
    for name in REVIEWERS:
        result[name] = {k: row["baselines"][name][k] for k in ("status", "head_sha", "paths")}
    result["deepseek"] = {"status": "complete", "head_sha": row["head_sha"], "findings": out}
    return result, None


def evaluate(rows, root, observed):
    requests, excluded = prepare(rows, root)
    ledger = []
    for row in rows:
        key = identity(row)
        if key not in requests:
            continue
        result, reason = adjudicate(row, requests[key], observed.get(key[:2]))
        if reason:
            excluded[reason] += 1
        else:
            ledger.append(result)
    report = score({"version": 1, "cases": ledger})
    report["excluded_prs_by_reason"] = dict(excluded + Counter(report["excluded_prs_by_reason"]))
    require(report["scored_prs"] + sum(report["excluded_prs_by_reason"].values()) == len(rows),
            "candidate accounting mismatch")
    return {"candidate_prs": len(rows), "prepared_prs": len(requests),
            "inventory_sha256": digest({"version": 1, "cases": rows}), **report}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("command", choices=("audit", "prepare", "score"))
    parser.add_argument("inventory", type=Path)
    parser.add_argument("--checkout-root", type=Path)
    parser.add_argument("--observations", type=Path)
    args = parser.parse_args()
    try:
        require(args.command == "score" or args.observations is None, "unexpected observations")
        rows = inventory(read_json(args.inventory))
        if args.command == "score":
            observed = observations(read_json(args.observations), rows) if args.observations else {}
            output = evaluate(rows, args.checkout_root, observed)
        else:
            requests, excluded = prepare(rows, args.checkout_root)
            if args.command == "prepare":
                # Strict model-only output. Audit separately; never include answers or receipts.
                output = {"version": 1, "requests": list(requests.values())}
            else:
                output = {"candidate_prs": len(rows), "prepared_prs": len(requests),
                          "inventory_sha256": digest({"version": 1, "cases": rows}),
                          "excluded_prs_by_reason": dict(excluded)}
        print(json.dumps(output, indent=2, sort_keys=True))
        return 0
    except (ValueError, OSError, TypeError, KeyError, RecursionError) as exc:
        print(f"benchmark refused: {exc}" if isinstance(exc, PilotError)
              else "benchmark refused: invalid or unreadable input", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
