"""Independent literal controls for typed identities and bounded page transport."""
from __future__ import annotations

import json
import sys
import types
from copy import deepcopy
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import bounded_remote as br
from check_remote import JOBS, PRS, RUNS, P, fixture, invoke
from remote_snapshot import GhReadOnly, Unknown, collect

HERE = Path(__file__).parent
PATH = PRS


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def typed_cases():
    # Equal-valued floats/booleans must not be accepted as stable numeric IDs.
    paths = [
        ((P + "/pulls/9", "number"), 9.0, "PR_NOT_VERIFIED_MERGED"),
        ((P + "/pulls/9", "head", "repo", "id"), 1.0, "PR_IDENTITY_MISMATCH"),
        ((P + "/pulls/9", "base", "repo", "id"), True, "PR_IDENTITY_MISMATCH"),
        ((RUNS, 0, "workflow_runs", 0, "workflow_id"), 42.0, "CI_RUN_IDENTITY_MISMATCH"),
        ((RUNS, 0, "workflow_runs", 0, "repository", "id"), True, "CI_RUN_IDENTITY_MISMATCH"),
        ((JOBS, 0, "jobs", 0, "run_id"), 71.0, "CI_JOB_IDENTITY_MISMATCH"),
        ((JOBS, 0, "jobs", 0, "run_attempt"), True, "CI_JOB_IDENTITY_MISMATCH"),
        ((JOBS, 0, "jobs", 0, "run_attempt"), 1.0, "CI_JOB_IDENTITY_MISMATCH"),
        ((PRS, 0, 0, "number"), 0, "OPEN_PR_IDENTITY_UNKNOWN"),
    ]
    for keys, value, reason in paths:
        data = fixture()
        current = data
        for key in keys[:-1]:
            current = current[key]
        current[keys[-1]] = value
        yield data, reason


def response(body, link=None, *, status="200 OK", extra=""):
    headers = "HTTP/2.0 " + status + "\r\nContent-Type: application/json\r\n"
    if link is not None:
        headers += "Link: " + link + "\r\n"
    headers += extra
    return headers.encode("ascii") + b"\r\n" + json.dumps(body).encode("ascii")


def link(page, *, route="/repos/synthetic/repo/pulls", host="api.github.com",
         query="state=open&per_page=100", relation="next"):
    return f'<https://{host}{route}?{query}&page={page}>; rel="{relation}"'


class Wire:
    """No subprocess or network: capture actual adapter argv and bounded payload."""
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, command, limit):
        check(command[:7] == ["gh", "api", "--hostname", "github.com", "--method", "GET", "-H"],
              "non-GET command")
        check("--include" in command and "--paginate" not in command
              and "--slurp" not in command, "unbounded invocation")
        endpoint = command[-1]
        split = urlsplit(endpoint)
        query = parse_qs(split.query)
        number = int(query["page"][0])
        check(split.path == "repos/synthetic/repo/pulls"
              and query == {"state": ["open"], "per_page": ["100"], "page": [str(number)]},
              "endpoint drift")
        check(number == len(self.calls) + 1, "page sequence")
        self.calls.append((number, limit))
        return (self.responses(number, limit) if callable(self.responses)
                else self.responses[number-1])


def read_case(responses, expected, calls, *, implementation=GhReadOnly):
    wire = Wire(responses)
    try:
        value = implementation(reader=wire).get(PATH, paginated=True)
    except Unknown as exc:
        value = str(exc)
    check(value == expected and len(wire.calls) == calls, "wire known answer")
    return wire


def page_controls():
    read_case([response([{"id": 1}])], [[{"id": 1}]], 1)
    read_case([response([{"id": 1}], link(2)), response([{"id": 2}])],
              [[{"id": 1}], [{"id": 2}]], 2)
    failures = [
        response([], link(3)),
        response([], link(2, route="/repos/other/repo/pulls")),
        response([], link(2, route="/repositories/1/pulls")),
        response([], link(2, host="example.invalid")),
        response([], link(2, query="state=open&per_page=100&per_page=100")),
        response([], link(2, query="state=closed&per_page=100")),
        response([], link(2) + ", " + link(2)),
        response([], link(2), extra="Link: " + link(2) + "\r\n"),
        response([], link(2, relation="prev")),
    ]
    for item in failures:
        read_case([item], "PAGINATION_LINK_UNKNOWN", 1)
    read_case([response([], status="302 Found")], "GITHUB_HEADER_UNKNOWN", 1)
    read_case([b"not-http"], "GITHUB_HEADER_UNKNOWN", 1)
    read_case(lambda _n, limit: b"x" * (limit + 1), "GITHUB_BYTE_LIMIT", 1)
    read_case(lambda n, _limit: response([], link(n + 1)), "PAGINATION_LIMIT", 20)
    # 900 KB per page reaches collection cap on fifth request. The requested
    # fifth cap is reduced by prior observed bytes; no sixth call.
    padded = "x" * 900000
    wire = read_case(lambda n, _limit: response([padded], link(n + 1)),
                     "GITHUB_BYTE_LIMIT", 5)
    check(wire.calls[-1][1] < br.MAX_PAGE_BYTES, "aggregate cap not reduced")
    return 16


def global_budget_controls():
    seen = []
    def small(command, limit):
        check(command[-1] == P and "--include" not in command, "single GET identity")
        seen.append(limit)
        return b"{}"
    client = GhReadOnly(reader=small)
    for _ in range(128):
        check(client.get(P) == {}, "single GET positive")
    try:
        client.get(P)
    except Unknown as exc:
        check(str(exc) == "GITHUB_REQUEST_LIMIT" and len(seen) == 128, "observation cap")
    else:
        raise AssertionError("observation cap accepted")
    seen.clear()
    full = b'"' + b"x" * (1024 * 1024 - 2) + b'"'
    def large(_command, limit):
        seen.append(limit)
        return full
    client = GhReadOnly(reader=large)
    for _ in range(16):
        client.get(P)
    try:
        client.get(P)
    except Unknown as exc:
        check(str(exc) == "GITHUB_BYTE_LIMIT" and len(seen) == 16, "total byte cap")
    else:
        raise AssertionError("total byte cap accepted")
    return 2


class MultiClient:
    def __init__(self, data):
        self.data = data

    def get(self, path, *, paginated=False):
        check(paginated == (path == PRS or "/runs?" in path or "/jobs?" in path),
              "multi collection path")
        if path not in self.data:
            raise Unknown("GITHUB_READ_FAILED")
        return deepcopy(self.data[path])


def collisions(implementation=collect):
    data = fixture()
    duplicate = deepcopy(data[PRS][0][0])
    duplicate["id"] = 12
    data[PRS][0].append(duplicate)
    result = invoke(data, implementation=implementation)
    check(not result["remote_observed"] and result["reason"] == "OPEN_PR_NUMBER_COLLISION",
          "open PR number collision")
    run_path = RUNS.replace("/42/", "/43/")
    job_path = JOBS.replace("/71/", "/72/")
    for same_run in (True, False):
        data = fixture()
        data[run_path] = deepcopy(data[RUNS])
        run = data[run_path][0]["workflow_runs"][0]
        run["workflow_id"] = 43
        if not same_run:
            run["id"] = 72
            data[job_path] = deepcopy(data[JOBS])
            for job in data[job_path][0]["jobs"]:
                job["run_id"] = 72
        result = implementation(MultiClient(data), "synthetic/repo", 9, "main", "topic",
                                {42: ("linux", "windows"), 43: ("linux", "windows")})
        check(not result["remote_observed"] and result["reason"] == "CI_IDENTITY_COLLISION",
              "cross-workflow ID collision")
    for requirements in ({n: ("linux",) for n in range(1, 10)},
                         {42: tuple("job-" + str(n) for n in range(33))}):
        result = invoke(fixture(), requirements=requirements, implementation=implementation)
        check(not result["remote_observed"] and result["reason"] == "CI_POLICY_LIMIT",
              "declared CI bound")
    return 5


def global_mutations():
    source = (HERE / "remote_snapshot.py").read_text(encoding="utf-8")
    anchor = 'self.calls < MAX_GETS, "GITHUB_REQUEST_LIMIT"'
    check(source.count(anchor) == 1, "global request mutation selector")
    mod = types.ModuleType("global_request_mutant")
    exec(compile(source.replace(anchor, 'True, "GITHUB_REQUEST_LIMIT"'), "mutant", "exec"),
         mod.__dict__)
    client = mod.GhReadOnly(reader=lambda _command, _limit: b"{}")
    for _ in range(129):
        check(client.get(P) == {}, "request cap omission witness")
    anchor = ('len(run_ids) == len(set(run_ids))\n'
              '            and len(all_job_ids) == len(set(all_job_ids))')
    check(source.count(anchor) == 1, "collision mutation selector")
    mod = types.ModuleType("global_collision_mutant")
    exec(compile(source.replace(anchor, "True"), "mutant", "exec"), mod.__dict__)
    data = fixture()
    second = RUNS.replace("/42/", "/43/")
    data[second] = deepcopy(data[RUNS])
    data[second][0]["workflow_runs"][0]["workflow_id"] = 43
    check(mod.collect(MultiClient(data), "synthetic/repo", 9, "main", "topic",
                      {42: ("linux", "windows"), 43: ("linux", "windows")})["remote_observed"],
          "cross-workflow collision omission witness")
    return 2


def actual_capture():
    def command(code):
        return [sys.executable, "-I", "-B", "-c", code]
    check(br.bounded_capture(command('print("synthetic")'), 64).strip() == b"synthetic",
          "capture positive")
    for code, limit, expected in (
        ('print("x"*4096)', 64, "GITHUB_BYTE_LIMIT"),
        ('raise SystemExit(9)', 64, "GITHUB_READ_FAILED"),
    ):
        try:
            br.bounded_capture(command(code), limit)
        except br.ReadHold as exc:
            check(str(exc) == expected, "capture failure reason")
        else:
            raise AssertionError("capture unsafe acceptance")
    old = br.READ_SECONDS
    br.READ_SECONDS = 0.1
    try:
        try:
            br.bounded_capture(command("import time;time.sleep(3)"), 64)
        except br.ReadHold as exc:
            check(str(exc) == "GITHUB_READ_TIMEOUT", "capture timeout reason")
        else:
            raise AssertionError("capture timeout accepted")
    finally:
        br.READ_SECONDS = old
    return 4


def typed_mutation():
    source = (HERE / "remote_snapshot.py").read_text(encoding="utf-8")
    old = "type(value) is int and value > 0 and type(expected) is int and value == expected"
    check(source.count(old) == 1, "typed mutation selector")
    mutant = types.ModuleType("typed_id_mutant")
    exec(compile(source.replace(old, "value == expected"), "typed_id_mutant", "exec"),
         mutant.__dict__)
    cases = list(typed_cases())[:8]
    for data, _reason in cases:
        check(invoke(data, implementation=mutant.collect)["remote_observed"],
              "numeric equality mutant not exposed")
    return 8


def page_mutations():
    source = (HERE / "bounded_remote.py").read_text(encoding="utf-8")
    variants = [
        ("range(1, MAX_PAGES + 1)", "range(1, MAX_PAGES + 2)", "page-cap"),
        ('relation == "next" and index == page + 1', 'relation == "next"', "next-index"),
        ('parsed.path == "/" + route', "True", "route"),
        ('if len(result[0]) > limit:', "if False:", "capture-cap"),
    ]
    for old, new, name in variants:
        check(source.count(old) == 1, "page mutation selector")
        mod = types.ModuleType("page_mutant")
        exec(compile(source.replace(old, new), "page_mutant", "exec"), mod.__dict__)
        if name == "capture-cap":
            value = mod.bounded_capture([sys.executable, "-I", "-B", "-c", 'print("x"*512)'], 64)
            check(len(value) > 64, "capture cap mutant survived")
            continue
        calls = []
        def read(path, _limit, calls=calls, name=name):
            index = int(parse_qs(urlsplit(path).query)["page"][0])
            calls.append(index)
            if name == "page-cap":
                return response([], link(index + 1))
            if index == 1:
                if name == "next-index":
                    return response([], link(3))
                return response([], link(2, route="/repos/other/repo/pulls"))
            return response([])
        if name == "page-cap":
            try:
                mod.explicit_pages(PATH, read, json.loads)
            except mod.ReadHold as exc:
                check(str(exc) == "PAGINATION_LIMIT" and len(calls) == 21,
                      "page cap mutation witness")
            else:
                raise AssertionError("unexpected mutant terminal")
        else:
            check(mod.explicit_pages(PATH, read, json.loads) == [[], []] and len(calls) == 2,
                  "link mutation witness")
    return len(variants)


def main():
    typed = 0
    for data, reason in typed_cases():
        result = invoke(data)
        check(not result["remote_observed"] and result["reason"] == reason, "typed known answer")
        typed += 1
    for field, value in (("id", 1.0), ("archived", 0), ("disabled", 0)):
        data = fixture()
        change = {**data[P], field: value}
        result = invoke(data, changed=(P, change))
        check(not result["remote_observed"] and result["reason"] == "REPOSITORY_SCOPE_CHANGED",
              "typed reobservation")
        typed += 1
    print(json.dumps({
        "typed_controls": typed, "page_controls": page_controls(),
        "actual_capture_controls": actual_capture(),
        "global_budget_controls": global_budget_controls(),
        "collision_controls": collisions(), "global_mutants_killed": global_mutations(),
        "typed_omission_witnesses": typed_mutation(),
        "page_mutants_killed": page_mutations(), "FP": 0, "FN": 0,
        "actual_github_calls": 0, "live_authority": False,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
