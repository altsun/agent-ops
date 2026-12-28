"""Local audit-only release projection; no Codex process, provider call or real data."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import types
from itertools import product
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from agentops import callback_probe as probe  # noqa: E402
from agentops import capture  # noqa: E402
from agentops import otlp_preview as otlp  # noqa: E402


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def identity_guard(source_dir: Path):
    expected = {
        "179-exec_events.rs": "0b6e38080a37b698b8d8911da58d2f6a4f2f99ba",
        "180-exec_events.rs": "3922a50f3d3c25979f5d4a7ee342242e3aab0f87",
        "179-event_processor_with_jsonl_output.rs": "738319bc2e6ca03880f180362e82adfdcdd674ff",
        "180-event_processor_with_jsonl_output.rs": "9dcf07e690f5f72399f5ab08ed382e882227c93b",
        "179-event_processor_with_jsonl_output_tests.rs": "9b725a59a032efb695e7a92e1640824e9c337ea5",  # noqa: E501
        "180-event_processor_with_jsonl_output_tests.rs": "e9e6117f624ac0b4738c235a4dc37bd74393a6c3",  # noqa: E501
        "179-model_request.rs": "1d180594d22f275af798c0e698cdbe50c355d864",
        "180-model_request.rs": "1d180594d22f275af798c0e698cdbe50c355d864",
    }

    def blob_id(b):
        return hashlib.sha1(
            b"blob " + str(len(b)).encode() + b"\0" + b, usedforsecurity=False
        ).hexdigest()

    def read_verified(path, sha):
        require(path.is_file() and not path.is_symlink(), "not a regular source file")
        with path.open("rb") as stream:
            b = stream.read(65537)
        require(len(b) <= 65536 and blob_id(b) == sha, "blob mismatch")
        return b

    payloads = {}
    with tempfile.TemporaryDirectory(prefix="codex0180-source-controls-") as temp:
        for name, sha in expected.items():
            b = read_verified(source_dir / name, sha)
            altered = Path(temp) / name
            altered.write_bytes(b + b"\0")
            try:
                read_verified(altered, sha)
            except RuntimeError as error:
                require(str(error) == "blob mismatch", "unrelated altered-source refusal")
            else:
                raise RuntimeError(name + " altered blob admitted")
            payloads[name] = b
    old = payloads["179-exec_events.rs"].decode("utf8")
    new = payloads["180-exec_events.rs"].decode("utf8")

    def usage(x):
        return x.split("pub struct Usage {", 1)[1].split("}", 1)[0]

    require(usage(old) == usage(new), "turn aggregate usage changed")
    require(
        payloads["179-model_request.rs"] == payloads["180-model_request.rs"],
        "hook source changed",
    )
    require(
        "pub progress: Option<String>" in new and "pub progress: Option<String>" not in old,
        "progress source mismatch",
    )
    print(
        "PASS exact 8 official blob identities and 8 altered-byte controls, "
        "unchanged turn Usage and ModelRequest source, "
        "explicit new progress field"
    )


USAGE = {
    "input_tokens": 19,
    "cached_input_tokens": 2,
    "cache_write_input_tokens": 1,
    "output_tokens": 7,
    "reasoning_output_tokens": 3,
}
START = {"type": "thread.started", "thread_id": "synthetic-thread"}
TURN = {"type": "turn.started"}
DONE = {"type": "turn.completed", "usage": USAGE}
ITEM = {
    "id": "item_0",
    "type": "mcp_tool_call",
    "server": "synthetic",
    "tool": "task",
    "arguments": {"value": "AUDIT_PRIVATE_CANARY"},
    "result": None,
    "error": None,
    "status": "in_progress",
}
UPDATE = {"type": "item.updated", "item": {**ITEM, "progress": "AUDIT_PRIVATE_CANARY"}}
TERMINAL = {
    "type": "item.completed",
    "item": {
        **ITEM,
        "status": "completed",
        "result": {"content": [], "meta": None, "structured_content": None},
    },
}
FRAMES = (
    [],
    [{"type": "item.started", "item": ITEM}, UPDATE, TERMINAL],
    [UPDATE, UPDATE, TERMINAL],
    [TERMINAL, UPDATE],
)
ENDS = [
    ([DONE], True),
    ([], False),
    ([{"type": "turn.failed", "error": {"message": "AUDIT_PRIVATE_CANARY"}}], False),
    ([DONE, DONE], False),
    ([START, DONE], False),
]


def probe_counts(subject):
    fp = fn = 0
    worlds = 0
    for frame, (end, allow) in product(FRAMES, ENDS):
        wire = b"\n".join(json.dumps(x).encode() for x in [START, TURN, *frame, *end])
        with patch.object(subject, "_capture_cli_stdout", return_value=wire) as mocked:
            try:
                out = subject.run_cli("NOT_EXECUTED_SYNTHETIC", 0.1)
                admitted = True
                require(out == ("synthetic-thread", USAGE), "misprojected diagnostic summary")
                require("AUDIT_PRIVATE_CANARY" not in repr(out), "diagnostic leak")
            except subject.ProbeError:
                admitted = False
            require(mocked.call_count == 1, "not isolated")
        fp += int(admitted and not allow)
        fn += int(allow and not admitted)
        worlds += 1
    return worlds, fp, fn


def attrs(mapping):
    return [
        {"key": k, "value": {"stringValue": str(v)} if type(v) is str else {"intValue": str(v)}}
        for k, v in mapping.items()
    ]


ID = {
    "codex.session.id": "synthetic-session",
    "codex.turn.id": "synthetic-turn",
    "codex.attempt.id": "synthetic-attempt",
    "gen_ai.provider.name": "openai",
    "gen_ai.response.model": "synthetic-model",
}
COUNTS = {
    "gen_ai.usage.input_tokens": 19,
    "gen_ai.usage.output_tokens": 7,
    "gen_ai.usage.input_tokens.cache_read": 2,
    "gen_ai.usage.input_tokens.cache_write": 1,
    "gen_ai.usage.output_tokens.reasoning": 3,
}
RESOURCE_CASES = (
    {},
    {"deployment.team.name": "AUDIT_PRIVATE_CANARY"},
    ID,
    {**ID, "codex.session.id": "synthetic-other"},
    {"gen_ai.response.model": "synthetic-other", "deployment.team.name": "AUDIT_PRIVATE_CANARY"},
    {"gen_ai.provider.name": "deepseek"},
)


def resource_counts(subject):
    fp = fn = worlds = 0
    shapes = (
        ID,
        {},
        {k: v for k, v in ID.items() if k != "gen_ai.response.model"},
        {k: v for k, v in ID.items() if k != "gen_ai.provider.name"},
    )
    for identity, extra in product(shapes, RESOURCE_CASES):
        complete = identity == ID
        span = {"attributes": attrs({**COUNTS, **identity})}
        payload = {
            "resourceSpans": [
                {"resource": {"attributes": attrs(extra)}, "scopeSpans": [{"spans": [span]}]}
            ]
        }
        try:
            result = subject.reconcile([], payload)
            actual = len(result["observations"])
            allow = actual == 1
            require(actual in (0, 1), "multiplicity")
            if allow and complete:
                require(
                    result["eligible_total_input_tokens"] == 19
                    and result["eligible_total_output_tokens"] == 7,
                    "wrong usage",
                )
                require(
                    result["observations"][0].key
                    == ("synthetic-session", "synthetic-turn", "synthetic-attempt"),
                    "wrong identity",
                )
                observation = result["observations"][0]
                require(
                    (observation.model_provider, observation.model)
                    == ("openai", "synthetic-model"),
                    "wrong model/provider",
                )
                require(
                    (
                        observation.cached_input_tokens,
                        observation.cache_write_input_tokens,
                        observation.reasoning_output_tokens,
                    )
                    == (2, 1, 3),
                    "wrong breakdown",
                )
            require("AUDIT_PRIVATE_CANARY" not in repr(result), "resource leak")
        except ValueError:
            allow = False
        fp += int(allow and not complete)
        fn += int(complete and not allow)
        worlds += 1
    return worlds, fp, fn


def callback_counts():
    worlds = fp = fn = 0
    with tempfile.TemporaryDirectory(prefix="codex0180-audit-") as temp:
        root = Path(temp)
        home = root / "home"
        home.mkdir()
        project = root / "project"
        project.mkdir()
        ev = json.loads((ROOT / "tests/fixtures/event.json").read_text("utf8"))["event"]
        (project / ".agentops.yaml").write_text(
            f"schema_version: 1\nproject:\n  id: {ev['project_id']}\n  slug: audit-synthetic\n",
            encoding="utf8",
        )
        raw = json.loads((ROOT / "tests/fixtures/codex-post-model-request.json").read_text("utf8"))[
            "payload"
        ]
        (home / "config.toml").write_text(
            'model = "synthetic-usage-probe"\nmodel_provider = "openai"\n', encoding="utf8"
        )
        with patch.dict(os.environ, {"CODEX_HOME": str(home)}):
            for request, attempt, usage in product(
                ("synthetic-request", None), (1, 2, None), (raw["token_usage"], None)
            ):
                item = {
                    **raw,
                    "cwd": str(project),
                    "session_id": "synthetic-session",
                    "turn_id": "synthetic-turn",
                    "request_id": request,
                    "attempt_number": attempt,
                    "token_usage": usage,
                    "observed_effort": "high",
                    "service_tier": "synthetic-tier",
                    "progress": "AUDIT_PRIVATE_CANARY",
                }
                result = capture.normalize_native(item, ev["device_id"])
                want = f"{request}.{attempt}" if request and attempt else None
                got = result["native_attempt_id"]
                fp += int(got is not None and want is None)
                fn += int(got is None and want is not None)
                require(got == want, "identity differs")
                require(
                    result["observed_effort"] is None and "service_tier" not in result,
                    "unproven metadata attributed",
                )
                require((result["usage"] is not None) == (usage is not None), "null usage lost")
                require(
                    "AUDIT_PRIVATE_CANARY" not in repr(result) and str(project) not in repr(result),
                    "raw metadata leak",
                )
                worlds += 1
    return worlds, fp, fn


def mutant(module, old, new):
    source = Path(module.__file__).read_text("utf8")
    require(source.count(old) == 1, "mutant source site mismatch")
    m = types.ModuleType(module.__name__ + "_audit_mutant")
    m.__file__ = module.__file__
    sys.modules[m.__name__] = m
    exec(compile(source.replace(old, new), m.__file__, "exec"), m.__dict__)
    return m


def main():
    if not __debug__:
        raise RuntimeError("verification requires assertions enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--official-source-dir",
        type=Path,
        help="Offline directory of eight exact source blobs; never fetched by this verifier",
    )
    args = parser.parse_args()
    if args.official_source_dir is None:
        print("NOT RUN official source-byte guard; synthetic projection only")
    else:
        identity_guard(args.official_source_dir)
    for label, got, want in [
        ("actual diagnostic parser", probe_counts(probe), (20, 0, 0)),
        ("actual OTLP resource boundary", resource_counts(otlp), (24, 0, 0)),
        ("actual hook projection", callback_counts(), (12, 0, 0)),
    ]:
        require(got == want, (label, got, want))
        print("PASS", label, "worlds/FP/FN", got)
    pm = mutant(
        probe,
        'elif event.get("type") == "turn.completed":',
        'elif event.get("type") in ("turn.completed", "item.updated"):',
    )
    # Wrong diagnostic classification, detected by independently labeled terminal worlds.
    try:
        bad = probe_counts(pm)[1:] != (0, 0)
    except RuntimeError as error:
        require(
            str(error) == "misprojected diagnostic summary", "unrelated diagnostic mutation failure"
        )
        bad = True
    require(bad, "diagnostic mutant survived")
    rm = mutant(
        otlp,
        'attrs, ambiguous = _attributes(span.get("attributes", []))',
        'attrs, ambiguous = _attributes(span.get("attributes", []) + '
        'resource.get("resource", {}).get("attributes", []))',
    )
    try:
        bad = resource_counts(rm)[1:] != (0, 0)
    except RuntimeError as error:
        require(
            str(error) in {"wrong identity", "wrong usage", "wrong model/provider"},
            "unrelated resource mutation failure",
        )
        bad = True
    require(bad, "resource mutant survived")
    mm = mutant(
        otlp,
        "model = _field(own, MODEL_ATTRIBUTES)",
        "model = _field(own, MODEL_ATTRIBUTES)\n"
        "            model = _attributes(resource.get('resource', {}).get('attributes', []))"
        "[0].get('gen_ai.response.model', model)",
    )
    try:
        bad = resource_counts(mm)[1:] != (0, 0)
    except RuntimeError as error:
        require(str(error) == "wrong model/provider", "unrelated metadata mutation failure")
        bad = True
    require(bad, "model override mutant survived")
    print("PASS 3 actual source mutants detected; no provider/CLI/real data")


if __name__ == "__main__":
    main()
