"""Explicit public REST GET or offline single-run replay. No credentials."""
import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from http.client import HTTPException
from urllib.parse import parse_qsl, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

import collector as c
from collector import need

ROOT = "https://api.github.com/repos/altsun/agent-ops/actions/runs/"
REPO = 1450053763
RUN = "id workflow_id head_sha event created_at run_attempt run_started_at status conclusion updated_at"
JOB = "id run_id head_sha status conclusion started_at completed_at"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise c.EvidenceError("redirect")


def decode(raw):
    need(len(raw) <= c.MAX_JSON_BYTES, "size limit")
    return json.loads(raw, object_pairs_hook=c.exact_keys)


def get(url):
    request = Request(url, headers={"Accept": "application/vnd.github+json",
                                    "Cache-Control": "no-cache"}, method="GET")
    with build_opener(NoRedirect).open(request, timeout=20) as response:
        need(response.status == 200, "unexpected HTTP status")
        return decode(response.read(c.MAX_JSON_BYTES + 1)), ",".join(
            response.headers.get_all("Link", []))


def more(link, base, page):
    if not link:
        return False
    seen = set()
    for part in link.split(","):
        match = re.fullmatch(r'\s*<([^>]+)>;\s*rel="(first|prev|next|last)"\s*', part)
        need(match is not None, "invalid Link")
        url, rel = match.groups()
        need(rel not in seen, "duplicate relation")
        seen.add(rel)
        if rel == "next":
            need(url.partition("?")[0] == base and "#" not in url and
                 sorted(parse_qsl(urlsplit(url).query, strict_parsing=True)) ==
                 [("page", str(page + 1)), ("per_page", "100")], "off-scope next")
    return "next" in seen


def pick(row, fields):
    return {k: row[k] for k in fields.split()}


def run(row):
    need(c.number(row["repository"]["id"]) == REPO, "repository mismatch")
    need(row["status"] == "completed" and row["conclusion"], "unfinished run")
    c.stamp(row["updated_at"])
    return dict(pick(row, RUN), repository_id=REPO)


def project(item, kind):
    if kind == "jobs":
        need(item["conclusion"] in {
            "success", "failure", "cancelled", "timed_out", "action_required",
            "skipped", "neutral", "stale", "startup_failure"
        }, "unknown job conclusion")
        job = pick(item, JOB)
        if "run_attempt" in item:
            job["run_attempt"] = c.number(item["run_attempt"])
        return job
    return dict(pick(item, "id expired"), digest=item.get("digest"),
                workflow_run=pick(item["workflow_run"], "id repository_id head_sha"))


def capture(rid, fetch=get):
    base = ROOT + str(c.number(rid))
    budget = 600

    def read(url):
        nonlocal budget
        budget -= 1
        need(budget >= 0, "request limit")
        return fetch(url)

    def pages(endpoint, kind):
        result = []
        for i in range(1, 501):
            data, link = read(f"{endpoint}?per_page=100&page={i}")
            nxt = more(link, endpoint, i)
            rows = data[kind]
            need(type(rows) is list and len(rows) <= 100, "invalid page")
            result.append(dict(cursor="first" if i == 1 else str(i),
                               next=str(i + 1) if nxt else None, total=data["total_count"],
                               items=[project(x, kind) for x in rows]))
            if not nxt:
                return result
        raise c.EvidenceError("page limit")

    tip = run(read(base)[0])
    need(tip["id"] == rid and c.number(tip["run_attempt"]) <= 50, "wrong run or limit")
    attempts, streams = [], {}
    for i in range(1, tip["run_attempt"] + 1):
        path = f"{base}/attempts/{i}"
        attempt = run(read(path)[0])
        need(attempt["run_attempt"] == i, "wrong attempt endpoint")
        attempts.append(attempt)
        streams[f"jobs:{rid}:{i}"] = pages(path + "/jobs", "jobs")
    streams[f"artifacts:{rid}"] = pages(base + "/artifacts", "artifacts")
    receipt = dict(format="actions-single-v1", tip=tip, attempts=attempts,
                   streams=streams, recheck=run(read(base)[0]))
    replay(receipt, rid)
    return receipt


def same(left, right):
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def replay(receipt, rid):
    tip = receipt["tip"]
    need(receipt["format"] == "actions-single-v1" and same(tip, receipt["recheck"]),
         "unstable snapshot")
    attempts = receipt["attempts"]
    need(c.number(tip["id"]) == c.number(rid) and tip["repository_id"] == REPO,
         "scope mismatch")
    need(0 < len(attempts) == c.number(tip["run_attempt"]) <= 50 and
         same(attempts[-1], tip), "attempt history mismatch")
    for i, a in enumerate(attempts, 1):
        need(c.number(a["repository_id"]) == REPO and a["run_attempt"] == i and a["conclusion"],
             "attempt scope mismatch")
        c.stamp(a["updated_at"])
    streams = dict(receipt["streams"])
    need("runs:0" not in streams, "unexpected cohort")
    for key, pages in streams.items():
        for page in pages:
            need(type(page["items"]) is list, "invalid items")
            if key.startswith("jobs:"):
                for item in page["items"]:
                    project(item, "jobs")
    # Private conversion only. Never export an invented GitHub list response.
    start = tip["created_at"]
    stop = (datetime.fromisoformat(start) + timedelta(seconds=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
    streams["runs:0"] = [dict(cursor="first", next=None, total=1, items=[tip])]
    report = c.collect(dict(schema_version=1, repository_id=REPO, created_from=start,
                            created_before=stop, run_partitions=[{"from": start, "before": stop}],
                            attempts=attempts, streams=streams, review_prs=[]))
    report["scope"] = {"single_run": rid}
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["capture", "replay"])
    parser.add_argument("run_id", type=int)
    args = parser.parse_args()
    try:
        if args.mode == "capture":
            result = capture(args.run_id)
        else:
            result = replay(decode(sys.stdin.buffer.read(c.MAX_JSON_BYTES + 1)), args.run_id)
        output = json.dumps(result, sort_keys=True)
        need(len(output) <= c.MAX_JSON_BYTES, "output limit")
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError,
            RecursionError, OverflowError, IndexError) as error:
        reason = str(error) if isinstance(error, c.EvidenceError) else "request or input failure"
        print(json.dumps(dict(status="incomplete", reason=reason)), file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
