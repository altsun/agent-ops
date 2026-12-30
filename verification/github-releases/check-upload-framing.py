"""Bounded, independent request framing oracle for the synthetic release server only."""
from __future__ import annotations

import hashlib
import inspect
import io
import sys
import tempfile
import textwrap
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check as release_checks


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


class TracedBody(io.BytesIO):
    def __init__(self, payload, trace):
        super().__init__(payload)
        self.trace = trace

    def read(self, size=-1):
        data = super().read(size)
        self.trace.append(("read", size, len(data)))
        return data


def observe(handler_type, status, payload, declared=None):
    trace = []
    state = release_checks.FakeGitHubState()
    old = {"name": "prior"}
    record = {"id": 1, "assets": [old], "tag_name": "synthetic"}
    if status != 404:
        state.releases["synthetic"] = record
    handler = object.__new__(handler_type)
    handler.server = types.SimpleNamespace(state=state)
    chosen = "prior" if status == 422 else "new"
    path = "/repos/altsun/agent-ops/releases/1/assets"
    handler.path = path + "?name=" + chosen
    handler.headers = {"Content-Length": str(len(payload)) if declared is None else declared}
    handler.rfile = TracedBody(payload, trace)
    handler._send = lambda code, value: trace.append(("send", code))
    error = None
    try:
        handler.do_POST()
    except release_checks.VerificationError as exc:
        error = str(exc)
    except ValueError:
        error = "invalid_integer"
    return trace, error, state.requests, record["assets"]


def mismatches(handler_type):
    failures = []
    # Literal truth table: nonexistent release -> 404, duplicate name -> 422,
    # new asset on existing release -> 201. In all nine complete framed request
    # worlds, exactly one read completes before the first response.
    for status in (404, 422, 201):
        for payload in (b"", b"abc", b"x" * 1048576):
            trace, error, requests, assets = observe(handler_type, status, payload)
            expected_assets = [{"name": "prior"}]
            if status == 201:
                expected_assets += [{"name": "new", "size": len(payload),
                                     "digest": "sha256:" + hashlib.sha256(payload).hexdigest(),
                                     "state": "uploaded"}]
            if (trace != [("read", len(payload), len(payload)), ("send", status)]
                    or error is not None
                    or requests != [("POST", "/repos/altsun/agent-ops/releases/1/assets")]
                    or assets != expected_assets):
                failures.append((status, len(payload)))
    return failures


def check_invalid_lengths(handler_type):
    for supplied, body, expected, trace_expected in (
        ("-1", b"abc", "synthetic_upload_length", []),
        ("1048577", b"abc", "synthetic_upload_length", []),
        ("not-a-length", b"abc", "invalid_integer", []),
        ("4", b"abc", "synthetic_upload_truncated", [("read", 4, 3)]),
    ):
        trace, error, requests, assets = observe(handler_type, 201, body, supplied)
        require(error == expected and trace == trace_expected
                and requests == [("POST", "/repos/altsun/agent-ops/releases/1/assets")]
                and assets == [{"name": "prior"}], "invalid_framing_control:" + expected)


def mutate_handler(name, late):
    handler_type = release_checks.FakeGitHubHandler
    source = textwrap.dedent(inspect.getsource(handler_type.do_POST))
    read = "        data = self._body(max_bytes=1024 * 1024)\n"
    append = '        release["assets"].append(\n'
    require(source.count(read) == source.count(append) == 1, "mutant_anchor")
    if late:
        source = source.replace(read, "", 1).replace(append, read + append, 1)
    else:
        source = source.replace(read, read + read, 1)
    namespace = dict(vars(release_checks))
    exec(compile(source, "<synthetic-" + name + ">", "exec"), namespace)
    return type(name, (handler_type,), {"do_POST": namespace["do_POST"]})


def check_loopback():
    source = (release_checks.ROOT / "scripts/release_publication.py").read_text(encoding="utf-8")
    mutant = release_checks._load_module_from_source(
        "framing_identity_mutant",
        release_checks._mutate(source,
            'require(identity(value) == release_id, "release_identity_changed")',
            'require(identity(value) > 0, "release_identity_changed")', "release-identity"))
    with tempfile.TemporaryDirectory(prefix="agentops-upload-framing-") as tmp:
        plan, asset_dir = release_checks._http_plan(Path(tmp))
        for _ in range(8):
            with release_checks.FakeGitHubServer() as fake:
                fake.state.replace_after_create = True
                client = mutant.GitHubReleaseClient("altsun/agent-ops", "synthetic-token", fake.url)
                try:
                    mutant.publish_release(client, plan, asset_dir)
                except mutant.PublicationError as error:
                    require(error.reason == "api_http_404", "wrong_draft_reason:" + error.reason)
                    require(fake.state.writes() == [
                        ("POST", "/repos/altsun/agent-ops/releases"),
                        ("POST", "/repos/altsun/agent-ops/releases/1/assets"),
                    ], "wrong_draft_writes")
                else:
                    raise ValueError("identity_mutant_survived")


def main():
    require(not mismatches(release_checks.FakeGitHubHandler), "actual_framing_oracle")
    check_invalid_lengths(release_checks.FakeGitHubHandler)
    late = mismatches(mutate_handler("late_read", True))
    double = mismatches(mutate_handler("double_read", False))
    require(late == [(status, size) for status in (404, 422) for size in (0, 3, 1048576)],
            "late_read_mutation_witness")
    # A second read may falsely report truncation; even an empty second read is
    # an ordering/count violation. All nine worlds must expose the defect.
    require(double == [(status, size) for status in (404, 422, 201)
                       for size in (0, 3, 1048576)], "double_read_mutation_witness")
    check_loopback()
    print("PASS upload framing: 9 literal worlds FP=0 FN=0; 4 invalid length controls; "
          "2/2 source mutants (6/9 mismatches); 8/8 loopback exact 404, two POSTs, no PATCH")


if __name__ == "__main__":
    main()
