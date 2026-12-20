"""Reproduce the initial JSON Schemas and explicitly synthetic test fixtures.

The committed schemas are the wire authority. This helper is only an authoring tool;
runtime code never imports it. Review schema changes, not a second DTO contract.
"""

import json
from pathlib import Path


def obj(properties, required=None):
    return {"type": "object", "additionalProperties": False, "properties": properties,
            "required": list(properties) if required is None else required}


def enum(*values):
    return {"enum": list(values)}


def nullable(value):
    return {"anyOf": [value, {"type": "null"}]}


text = {"type": "string", "minLength": 1, "maxLength": 128,
        "pattern": r"^(?!(?:sk[_-]|gh[pousr]_|github_pat_|xox[baprs]-|AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|eyJ[A-Za-z0-9_-]*\.eyJ|ya29\.))(?=[A-Za-z0-9_.-]*[A-Za-z0-9])[A-Za-z0-9_.-]+(?![\s\S])"}
uuid = {"type": "string", "format": "uuid"}
timestamp = {"type": "string", "format": "date-time"}
tokens = nullable({"type": "integer", "minimum": 0, "maximum": 9007199254740991})
usage = obj({"semantics": enum("attempt_delta"), "input_tokens": tokens,
             "cached_input_tokens": tokens, "output_tokens": tokens,
             "reasoning_output_tokens": tokens,
             "quality": enum("reported", "derived", "unavailable", "invalid")})
usage["properties"]["cache_write_input_tokens"] = tokens
event = obj({
    "schema_version": {"const": 1}, "event_id": uuid,
    "event_kind": enum("model.request.finished", "session.started", "turn.stopped",
                       "session.ended", "session.interrupted"),
    "device_id": uuid, "project_id": uuid, "project_slug": text,
    "agent_provider": enum("codex", "deepseek_harness"),
    "model_provider": nullable(enum("openai", "deepseek")),
    **{key: nullable(text) for key in ["account_alias", "native_session_id", "native_turn_id",
       "native_agent_id", "native_attempt_id", "source_record_id"]},
    "source": enum("codex_native_hook", "normalized_import"),
    "adapter_version": text, "agent_version": nullable(text), "model": nullable(text),
    "observed_effort": nullable(enum("none", "minimal", "low", "medium", "high", "xhigh")),
    "billing_mode": enum("api_metered", "chatgpt_subscription", "unknown"),
    "billing_mode_source": enum("user_config", "unknown"),
    "status": enum("completed", "failed", "cancelled", "unknown"),
    "occurred_at": timestamp, "captured_at": timestamp,
    "time_source": enum("provider", "capture_clock"), "usage": nullable(usage),
    "config_revision": nullable({"type": "string", "pattern": "^sha256:[a-f0-9]{64}$"}),
    "task_id": nullable(text),
})
event["allOf"] = [{"if": {"properties": {"event_kind": {"not": {"const":
    "model.request.finished"}}}}, "then": {"properties": {"usage": {"type": "null"}}}}]
request = obj({"schema_version": {"const": 1}, "batch_id": uuid,
               "events": {"type": "array", "minItems": 1, "maxItems": 100,
                          "items": {"type": "object"}}})
# Events are validated individually to support per-event permanent rejects.
result = {"oneOf": [obj({"event_id": uuid, "status": enum("accepted", "duplicate")}),
    obj({"event_id": uuid, "status": enum("rejected"), "code": enum(
        "invalid_event", "event_id_conflict", "device_mismatch", "project_unregistered"),
        "retryable": {"type": "boolean"}})]}
response = obj({"schema_version": {"const": 1}, "batch_id": uuid,
                "received_at": timestamp,
                "results": {"type": "array", "maxItems": 100, "items": result}})
Path("schemas").mkdir(exist_ok=True)
for name, schema in [("telemetry-event", event), ("ingest-request", request),
                     ("ingest-response", response)]:
    schema = {"$schema": "http://json-schema.org/draft-07/schema#", **schema}
    Path(f"schemas/{name}.v1.schema.json").write_text(
        json.dumps(schema, indent=2) + "\n", encoding="utf-8")
fixture = {key: None for key in event["properties"]}
fixture.update(schema_version=1, event_id="1a90db91-0fb0-4908-8b29-57238bfeb714",
    event_kind="model.request.finished", device_id="54fb2bfb-d99a-48f3-a2e9-77d3ae21c04c",
    project_id="eb31aa79-d251-49ce-bf64-a265565a4dd7", project_slug="synthetic-project",
    agent_provider="codex", model_provider="openai", native_session_id="synthetic-session",
    source="normalized_import", adapter_version="0.1.0", model="synthetic-model",
    billing_mode="chatgpt_subscription", billing_mode_source="user_config", status="completed",
    occurred_at="2026-11-08T06:43:00Z", captured_at="2026-11-08T06:43:00Z",
    time_source="capture_clock", usage={"semantics": "attempt_delta", "input_tokens": 12000,
        "cached_input_tokens": 8000, "cache_write_input_tokens": 0, "output_tokens": 2500,
        "reasoning_output_tokens": None, "quality": "reported"})
Path("tests/fixtures").mkdir(parents=True, exist_ok=True)
Path("tests/fixtures/event.json").write_text(json.dumps({"synthetic": True,
    "description": "Canonical M1 fixture; NOT a verified native Codex payload",
    "event": fixture}, indent=2) + "\n", encoding="utf-8")
