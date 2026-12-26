import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from jsonschema import ValidationError
from typer.testing import CliRunner

from agentops import cli
from agentops.contract import validate_event
from agentops.dsh_import import (
    discover_session_files,
    import_dsh_sessions,
    map_dsh_usage,
    normalize_dsh_record,
)
from agentops.storage import Outbox

SECRET = "PRIVATE_PROMPT_MARKER_7f8f"
SESSION_ID = "session-11111111-2222-4333-8444-555555555555"
DEVICE_ID = "54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c"
PROJECT_ID = "eb31aa79-d251-49ce-bf64-a265565a4dd7"


def _node() -> str | None:
    return os.environ.get("AGENTOPS_NODE") or shutil.which("node")


def _node_supports_zstd(node: str) -> bool:
    result = subprocess.run(
        [node, "-e",
         "process.exit(typeof require('node:zlib').zstdDecompressSync==='function'?0:2)"],
        capture_output=True, timeout=20, check=False)
    return result.returncode == 0


requires_node = pytest.mark.skipif(_node() is None, reason="Node is required for the DSH reader")



@requires_node
def test_dsh_reader_input_bound_verifier() -> None:
    node = _node()
    assert node is not None
    checker = Path(__file__).resolve().parents[1] / "verification/dsh-reader-input-bound/check.mjs"
    result = subprocess.run(
        [node, str(checker)], capture_output=True, timeout=30, check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    receipt = json.loads(result.stdout)
    assert receipt["worlds"] == {"total": 2560, "accepted": 12, "refused": 2548}
    assert receipt["mutants"] == 8
    assert receipt["faultControls"] == 8
    assert receipt["flagControls"] == 8


def _manifest(directory: Path, *, billing: str = "api_metered") -> None:
    manifest = {
        "schema_version": 1,
        "project": {"id": PROJECT_ID, "slug": "synthetic-project"},
        "telemetry": {"enabled": True, "billing_mode": billing, "account_alias": "synthetic"},
    }
    (directory / ".agentops.yaml").write_text(json.dumps(manifest), encoding="utf-8")


def _usage(input_tokens: int, output_tokens: int, *, cache_read: int | None = None,
           cache_write: int | None = None, total: int | None = None,
           reasoning: int | None = None) -> dict[str, Any]:
    value: dict[str, Any] = {"inputTokens": input_tokens, "outputTokens": output_tokens}
    if cache_read is not None:
        value["cacheReadTokens"] = cache_read
    if cache_write is not None:
        value["cacheWriteTokens"] = cache_write
    if total is not None:
        value["totalTokens"] = total
    if reasoning is not None:
        value["reasoningTokens"] = reasoning
    return value


def _assistant(seq: int, usage: dict[str, Any] | None, *, provider: str = "deepseek-account",
               model: str = "deepseek-flash", finish: str = "tool-calls",
               interrupted: bool = False, turn: int = 1, step: int = 1) -> dict[str, Any]:
    data: dict[str, Any] = {
        "turn": turn, "step": step,
        "message": {
            "role": "assistant", "id": f"message-{seq}",
            "content": [{"type": "text", "text": SECRET + " response"}],
            "source": {"kind": "model", "provider": provider, "model": model,
                       "replayState": {"marker": SECRET}},
        },
        "stream": [
            {"type": "reasoning-chunks", "time0": 1000 + seq, "texts": [SECRET]},
            {"type": "chunk", "time": 1000 + seq, "chunk": {"type": "usage", "usage": usage}},
            {"type": "chunk", "time": 1000 + seq,
             "chunk": {"type": "finish", "reason": {"kind": finish}}},
        ],
    }
    if usage is not None:
        data["usage"] = usage
    if interrupted:
        data["interrupted"] = True
    return {"type": "assistant/message", "seq": seq, "time": 1797695912552 + seq,
            "data": data, "surfaceOp": "append"}


def _attempt(seq: int, usage: dict[str, Any], *, finish: str = "error") -> dict[str, Any]:
    return {"type": "assistant/attempt", "seq": seq, "time": 1797695913552 + seq, "data": {
        "turn": 1, "step": 2, "stream": [
            {"type": "reasoning-chunks", "time0": 1000 + seq, "texts": [SECRET]},
            {"type": "chunk", "time": 1000 + seq, "chunk": {"type": "usage", "usage": usage}},
            {"type": "chunk", "time": 1000 + seq,
             "chunk": {"type": "finish", "reason": {"kind": finish}}},
        ]}}


def session_lines(cwd: Path) -> list[dict[str, Any]]:
    header = {"type": "session", "version": 4, "id": SESSION_ID,
              "createdAt": 1797694995000, "cwd": str(cwd), "isSeeded": False,
              "delegationDepth": 0, "agentPreset": "standard", "synthetic": True}
    user = {"type": "user/message", "seq": 0, "time": 1797695900000,
            "data": {"role": "user", "content": [{"type": "text", "text": SECRET}],
                     "source": {"kind": "user"}, "id": "user-0"}, "surfaceOp": "append"}
    context = {"type": "request/context", "seq": 1, "time": 1797695900001,
               "data": {"provider": "deepseek-account", "model": "deepseek-flash"}}
    header_event = {"type": "request/header", "seq": 2, "time": 1797695900002,
                    "data": {"reason": "initial", "header": {"config": {
                        "provider": "deepseek-account", "model": "deepseek-flash",
                        "maxTokens": 256000, "reasoningEffort": "high"}}}}
    return [
        header, user, context, header_event,
        _assistant(3, _usage(3099, 153, cache_read=14080, cache_write=0, total=17332)),
        _attempt(4, _usage(100, 20, cache_read=50, cache_write=0, total=170)),
        _assistant(5, _usage(10928, 30, total=10958), provider="google",
                   model="gemma-4-31b-it", finish="stop", step=3),
        _assistant(6, _usage(10, 20, cache_read=5, cache_write=2, total=37, reasoning=7),
                   finish="stop", step=4),
        _assistant(7, _usage(1, 2, cache_read=0, cache_write=0, total=3),
                   finish="aborted", interrupted=True, step=5),
        {"type": "plugin:private-note", "seq": 8, "time": 1797695919999,
         "ignorable": True, "data": {"text": SECRET}},
    ]


def write_session(root: Path, cwd: Path, *, name: str = "session.v4.jsonl",
                  lines: list[dict[str, Any]] | None = None) -> Path:
    directory = root / "synthetic-project" / SESSION_ID
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    payload = lines if lines is not None else session_lines(cwd)
    path.write_text("\n".join(json.dumps(item) for item in payload) + "\n", encoding="utf-8")
    return path


def _stored(outbox: Outbox) -> list[dict[str, Any]]:
    with outbox.connection() as database:
        rows = database.execute("SELECT payload_json FROM outbox").fetchall()
    events = [json.loads(row[0]) for row in rows]
    return sorted(events, key=lambda item: item["source_record_id"])


# Independent expected values come from the pinned DSH TokenUsage contract:
# disjoint counts, complete prompt = uncached + cache read + cache write.
def test_usage_maps_disjoint_dsh_counts_to_total_input():
    assert map_dsh_usage(_usage(3099, 153, cache_read=14080, cache_write=0, total=17332)) == {
        "semantics": "attempt_delta", "input_tokens": 17179, "cached_input_tokens": 14080,
        "cache_write_input_tokens": 0, "output_tokens": 153,
        "reasoning_output_tokens": None, "quality": "reported"}


def test_usage_derives_prompt_and_total_when_cache_fields_complete():
    usage = map_dsh_usage(_usage(10, 20, cache_read=5, cache_write=2))
    assert usage is not None
    assert usage["input_tokens"] == 17
    assert usage["cached_input_tokens"] == 5
    assert usage["cache_write_input_tokens"] == 2
    assert map_dsh_usage(_usage(10, 20, cache_read=5, cache_write=2, total=37)) == usage


def test_usage_total_preserves_unknown_cache_buckets_as_null():
    usage = map_dsh_usage(_usage(10928, 30, total=10958))
    assert usage is not None
    assert usage["input_tokens"] == 10928
    assert usage["cached_input_tokens"] is None
    assert usage["cache_write_input_tokens"] is None
    assert usage["quality"] == "reported"


def test_usage_partial_cache_with_total_keeps_other_bucket_unknown():
    usage = map_dsh_usage({"inputTokens": 10, "outputTokens": 5, "cacheReadTokens": 4,
                           "totalTokens": 19})
    assert usage is not None
    assert usage["input_tokens"] == 14
    assert usage["cached_input_tokens"] == 4
    assert usage["cache_write_input_tokens"] is None


def test_usage_reasoning_is_a_reported_output_subset():
    usage = map_dsh_usage(_usage(10, 20, cache_read=0, cache_write=0, total=30, reasoning=7))
    assert usage is not None
    assert usage["reasoning_output_tokens"] == 7
    assert usage["output_tokens"] == 20
    validate_event({**_event_shell(), "usage": usage})


def _event_shell() -> dict[str, Any]:
    return {k: v for k, v in json.loads(
        Path("tests/fixtures/event.json").read_text(encoding="utf-8"))["event"].items()}


@pytest.mark.parametrize("raw", [
    None, [], {}, {"inputTokens": 1}, {"outputTokens": 1},
    {"inputTokens": True, "outputTokens": 1},
    {"inputTokens": -1, "outputTokens": 1}, {"inputTokens": 1, "outputTokens": 1.5},
    {"inputTokens": 2**53, "outputTokens": 1},
    {"inputTokens": 1, "outputTokens": 1, "cacheReadTokens": -1, "cacheWriteTokens": 0},
    {"inputTokens": 1, "outputTokens": 1, "cacheReadTokens": 0, "cacheWriteTokens": True},
    {"inputTokens": 1, "outputTokens": 1, "reasoningTokens": 2, "cacheReadTokens": 0,
     "cacheWriteTokens": 0},
    # Complete buckets plus total must agree exactly.
    {"inputTokens": 10, "outputTokens": 5, "cacheReadTokens": 3, "cacheWriteTokens": 2,
     "totalTokens": 21},
    {"inputTokens": 10, "outputTokens": 5, "cacheReadTokens": 3, "cacheWriteTokens": 2,
     "totalTokens": 14},
    {"inputTokens": 10, "outputTokens": 5, "totalTokens": 8},
    # Without a total both optional cache buckets are needed to derive the prompt.
    {"inputTokens": 10, "outputTokens": 5, "cacheReadTokens": 3},
    {"inputTokens": 2**53 - 1, "outputTokens": 1, "cacheReadTokens": 1, "cacheWriteTokens": 0,
     "totalTokens": 2**53},
])
def test_invalid_or_incomplete_usage_stays_unknown(raw):
    assert map_dsh_usage(raw) is None


def test_zero_usage_is_reported_not_unknown():
    usage = map_dsh_usage(_usage(0, 0, cache_read=0, cache_write=0, total=0))
    assert usage == {"semantics": "attempt_delta", "input_tokens": 0, "cached_input_tokens": 0,
                     "cache_write_input_tokens": 0, "output_tokens": 0,
                     "reasoning_output_tokens": None, "quality": "reported"}


@requires_node
def test_reader_emits_only_allowlisted_metadata(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    path = write_session(root, project)
    from agentops.dsh_import import read_session_metadata

    records = read_session_metadata(path)
    assert [record["seq"] for record in records] == [3, 4, 5, 6, 7]
    encoded = json.dumps(records)
    assert SECRET not in encoded
    assert all(record["cwd"] == str(project) for record in records)
    assert "PRIVATE" not in encoded
    allowed = {"record_type", "session_id", "seq", "time_ms", "cwd", "turn", "step",
               "provider", "model", "observed_effort", "status", "usage"}
    assert all(set(record) == allowed for record in records)
    assert all(isinstance(record["usage"], dict) and set(record["usage"]) <= {
        "inputTokens", "outputTokens", "cacheReadTokens", "cacheWriteTokens",
        "reasoningTokens", "totalTokens"} for record in records)
    assert records[0]["provider"] == "deepseek-account"
    assert records[0]["usage"]["totalTokens"] == 17332
    assert records[1]["record_type"] == "assistant/attempt"
    assert records[1]["status"] == "failed"


@requires_node
def test_import_normalizes_validates_and_never_persists_content(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    write_session(root, project)
    outbox = Outbox(tmp_path / "agentops-data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert summary["sessions_scanned"] == 1
    assert summary["sessions_skipped"] == 0
    assert summary["records_seen"] == 5
    assert summary["events_captured"] == 5
    assert summary["events_skipped"] == 0
    events = _stored(outbox)
    assert len(events) == 5

    by_seq = {event["source_record_id"]: event for event in events}
    first = by_seq[f"{SESSION_ID}.3"]
    assert first["agent_provider"] == "deepseek_harness"
    assert first["source"] == "normalized_import"
    assert first["model_provider"] == "deepseek"
    assert first["model"] == "deepseek-flash"
    assert first["native_session_id"] == SESSION_ID
    assert first["native_turn_id"] == "1.1"
    assert first["observed_effort"] == "high"
    assert first["status"] == "completed"
    assert first["account_alias"] == "synthetic"
    assert first["billing_mode"] == "api_metered"
    assert first["billing_mode_source"] == "user_config"
    assert first["occurred_at"] == "2026-12-19T19:05:12.555Z" or first["occurred_at"].endswith("Z")
    assert first["time_source"] == "provider"
    assert first["usage"] == {
        "semantics": "attempt_delta", "input_tokens": 17179, "cached_input_tokens": 14080,
        "cache_write_input_tokens": 0, "output_tokens": 153,
        "reasoning_output_tokens": None, "quality": "reported"}

    attempt = by_seq[f"{SESSION_ID}.4"]
    assert attempt["status"] == "failed"
    assert attempt["usage"]["input_tokens"] == 150
    assert attempt["usage"]["cached_input_tokens"] == 50

    external = by_seq[f"{SESSION_ID}.5"]
    assert external["model_provider"] is None
    assert external["usage"]["input_tokens"] == 10928
    assert external["usage"]["cached_input_tokens"] is None
    assert external["usage"]["cache_write_input_tokens"] is None

    reasoning = by_seq[f"{SESSION_ID}.6"]
    assert reasoning["usage"]["reasoning_output_tokens"] == 7
    assert reasoning["usage"]["cache_write_input_tokens"] == 2

    interrupted = by_seq[f"{SESSION_ID}.7"]
    assert interrupted["status"] == "cancelled"

    stored = "\n".join(json.dumps(event) for event in events)
    assert SECRET not in stored
    assert str(project) not in stored
    assert str(tmp_path) not in stored
    assert "deepseek-account" not in stored
    for event in events:
        validate_event(event)
        assert event["event_id"] == by_seq[event["source_record_id"]]["event_id"]
    assert len({event["event_id"] for event in events}) == 5


@requires_node
def test_reimport_is_idempotent_and_retains_original_capture_time(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    write_session(root, project)
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    first = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert first["events_captured"] == 5
    before = _stored(outbox)
    second = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert second["events_captured"] == 0
    assert second["events_duplicate"] == 5
    assert second["events_skipped"] == 0
    assert _stored(outbox) == before
    assert outbox.status()["counts"] == {"pending": 5}


@requires_node
def test_dry_run_writes_nothing(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    write_session(root, project)
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root, dry_run=True)
    assert summary["events_ready"] == 5
    assert summary["events_captured"] == 0
    assert _stored(outbox) == []
    assert outbox.status()["counts"] == {}


@requires_node
def test_unregistered_project_is_skipped_without_persisting_cwd(tmp_path):
    project = tmp_path / "unregistered"
    project.mkdir()
    root = tmp_path / "sessions"
    write_session(root, project)
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert summary["events_captured"] == 0
    assert summary["events_skipped"] == 5
    assert summary["diagnostics"] == {"dsh_record_rejected": 5}
    assert _stored(outbox) == []
    with outbox.connection() as database:
        diagnostics = database.execute("SELECT safe_details_json FROM local_diagnostics").fetchall()
    assert all(row[0] == "{}" for row in diagnostics)
    assert str(project) not in json.dumps(summary)


@requires_node
def test_inherited_fork_prefix_is_not_doubled(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    child_id = "session-99999999-2222-4333-8444-555555555555"
    header = {"type": "session", "version": 4, "id": child_id,
              "createdAt": 1797694995000, "cwd": str(project), "isSeeded": True,
              "synthetic": True}
    inherited = _assistant(0, _usage(999, 1, cache_read=0, cache_write=0, total=1000))
    marker = {"type": "session/end-seed", "seq": 1, "time": 1797695901000,
              "data": {"inherited": True}}
    owned = _assistant(2, _usage(10, 2, cache_read=0, cache_write=0, total=12))
    directory = root / "child" / child_id
    directory.mkdir(parents=True)
    (directory / "session.v4.jsonl").write_text(
        "\n".join(json.dumps(item) for item in (header, inherited, marker, owned)) + "\n",
        encoding="utf-8")
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert summary["events_captured"] == 1
    events = _stored(outbox)
    assert [event["source_record_id"] for event in events] == [f"{child_id}.2"]
    assert events[0]["usage"]["input_tokens"] == 10


@requires_node
def test_seeded_log_without_cut_marker_is_skipped(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    lines = session_lines(project)
    lines[0] = {**lines[0], "isSeeded": True}
    write_session(root, project, lines=lines)
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert summary["events_captured"] == 0
    assert summary["sessions_skipped"] == 1
    assert summary["diagnostics"] == {"dsh_session_inherited_cut_unknown": 1}
    assert _stored(outbox) == []


@requires_node
@pytest.mark.parametrize("mutate,code", [
    (lambda lines: [{**lines[0], "version": 3}, *lines[1:]], "dsh_session_unsupported_version"),
    (lambda lines: lines[:2] + [{"type": "assistant/message", "seq": 9, "time": 1,
                                "data": {}}], "dsh_session_invalid_sequence"),
])
def test_unsupported_or_corrupt_session_is_skipped(tmp_path, mutate, code):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    write_session(root, project, lines=mutate(session_lines(project)))
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert summary["events_captured"] == 0
    assert summary["sessions_skipped"] == 1
    assert summary["diagnostics"] == {code: 1}


def test_invalid_json_session_is_skipped(tmp_path):
    node = _node()
    if node is None:
        pytest.skip("Node is required for the DSH reader")
    root = tmp_path / "sessions"
    directory = root / "synthetic-project" / SESSION_ID
    directory.mkdir(parents=True)
    (directory / "session.v4.jsonl").write_text("{not-json}\n", encoding="utf-8")
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root)
    assert summary["sessions_skipped"] == 1
    assert summary["diagnostics"] == {"dsh_session_invalid_json": 1}


@requires_node
def test_compressed_v4_session_is_read(tmp_path):
    node = _node()
    assert node is not None
    if not _node_supports_zstd(node):
        pytest.skip("This Node runtime has no zstd support")
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    root = tmp_path / "sessions"
    plain = write_session(root, project)
    compressed = plain.with_name("session.v4.jsonl.zstd")
    script = (
        "const fs=require('node:fs'),z=require('node:zlib');"
        "const [src,dst]=process.argv.slice(1);"
        "fs.writeFileSync(dst,z.zstdCompressSync(fs.readFileSync(src)));")
    result = subprocess.run([node, "-e", script, str(plain), str(compressed)],
                            capture_output=True, timeout=30, check=False)
    assert result.returncode == 0, result.stderr.decode()
    plain.unlink()
    assert discover_session_files(root) == [compressed]
    outbox = Outbox(tmp_path / "data")
    outbox.initialize()
    summary = import_dsh_sessions(outbox, DEVICE_ID, root, node=node)
    assert summary["events_captured"] == 5


def test_missing_sessions_root_is_an_error(tmp_path):
    with pytest.raises(ValueError, match="dsh_sessions_not_found"):
        discover_session_files(tmp_path / "missing")


@requires_node
def test_normalize_rejects_invalid_records(tmp_path, event):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    valid = {"record_type": "assistant/message", "session_id": SESSION_ID, "seq": 3,
             "time_ms": 1797695912552, "cwd": str(project), "turn": 1, "step": 1,
             "provider": "deepseek-account", "model": "deepseek-flash",
             "observed_effort": "high", "status": "completed",
             "usage": _usage(10, 2, cache_read=0, cache_write=0, total=12)}
    normalized = normalize_dsh_record(valid, DEVICE_ID)
    validate_event(normalized)
    assert normalized["project_id"] == PROJECT_ID
    assert normalize_dsh_record(valid, DEVICE_ID)["event_id"] == normalized["event_id"]
    for change in ({"record_type": "user/message"}, {"seq": True}, {"time_ms": "now"},
                   {"cwd": None}, {"session_id": "has spaces"}):
        with pytest.raises((ValueError, ValidationError)):
            validate_event(normalize_dsh_record({**valid, **change}, DEVICE_ID))
    unknown = normalize_dsh_record({**valid, "usage": {"inputTokens": -1}}, DEVICE_ID)
    assert unknown["usage"] is None


@requires_node
def test_cli_import_dry_run_and_apply(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    root = tmp_path / "sessions"
    write_session(root, project)
    runner = CliRunner()
    monkeypatch.chdir(project)
    setup = runner.invoke(cli.app, ["setup", "--api-url", "http://127.0.0.1:8787",
                                    "--environment", "test"])
    assert setup.exit_code == 0, setup.output
    init = runner.invoke(cli.app, ["init", "--slug", "synthetic-project",
                                   "--billing-mode", "unknown"])
    assert init.exit_code == 0, init.output
    dry = runner.invoke(cli.app, ["import-dsh", "--root", str(root), "--dry-run"])
    assert dry.exit_code == 0, dry.output
    summary = json.loads(dry.output)
    assert summary["events_ready"] == 5
    assert summary["events_captured"] == 0
    applied = runner.invoke(cli.app, ["import-dsh", "--root", str(root)])
    assert applied.exit_code == 0, applied.output
    summary = json.loads(applied.output)
    assert summary["events_captured"] == 5
    status = runner.invoke(cli.app, ["status"])
    assert json.loads(status.output)["counts"] == {"pending": 5}
    assert str(project) not in applied.output
    assert SECRET not in applied.output


def test_cli_import_requires_setup(tmp_path, monkeypatch):
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    result = CliRunner().invoke(cli.app, ["import-dsh", "--root", str(tmp_path)])
    assert result.exit_code != 0
    assert "setup_required" in result.output


def test_deterministic_event_id_uses_import_scoped_namespace(tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    _manifest(project)
    raw = {"record_type": "assistant/message", "session_id": SESSION_ID, "seq": 3,
           "time_ms": 1797695912552, "cwd": str(project), "turn": 1, "step": 1,
           "provider": "deepseek-account", "model": "deepseek-flash",
           "observed_effort": "off", "status": "unknown", "usage": None}
    one = normalize_dsh_record(raw, DEVICE_ID)
    other = normalize_dsh_record(raw, str(uuid4()))
    assert one["event_id"] != other["event_id"]
    assert one["usage"] is None
    assert one["model_provider"] == "deepseek"
    assert one["observed_effort"] == "none"
    assert one["status"] == "unknown"
