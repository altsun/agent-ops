"""Independent known-answer oracle for the inactive synthetic redaction boundary."""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import io
import json
import sys
import types
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "projection.py"
SCHEMA = HERE.parents[1] / "schemas/prototypes/harness-redaction-preview.v1.schema.json"
CANARY = "INVENTED-CANARY-ONLY-NEVER-A-REAL-SECRET"
CANARY_TWO = "INVENTED-SECOND-CANARY-NOT-REAL"
SURFACES = ("local_capture", "diagnostic", "error_summary", "persistence")


@dataclass(frozen=True)
class Case:
    name: str
    raw: object
    surface: object
    code: str
    expected: bytes | None


def encoded(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("ascii")


def known(harness: str, status: str, surface: str, redacted: bool) -> bytes:
    # Literal known answer independent of the implementation field lists.
    return encoded({
        "contract_version": 1, "evidence": "synthetic_only",
        "surface": surface, "harness": harness, "status": status,
        "event_kind": "model.request.finished",
        "http_status": 200,
        "usage": {"input_tokens": 17, "cached_input_tokens": None, "output_tokens": 3},
        "redaction": "omitted_sensitive" if redacted else "none",
    })


def minimal(surface: str, harness: str = "codex", status: str = "completed",
            redacted: bool = False) -> bytes:
    return encoded({
        "contract_version": 1, "evidence": "synthetic_only", "surface": surface,
        "harness": harness, "status": status,
        "redaction": "omitted_sensitive" if redacted else "none",
    })


def base_record(harness: str, status: str) -> dict:
    return {
        "harness": harness, "status": status, "event_kind": "model.request.finished",
        "http_status": 200,
        "usage": {"input_tokens": 17, "cached_input_tokens": None, "output_tokens": 3},
    }


def bounded_cases() -> list[Case]:
    cases = []
    for surface in SURFACES:
        for harness in ("codex", "deepseek_harness"):
            for status in ("completed", "failed", "cancelled", "unknown"):
                root = base_record(harness, status)
                clean, redacted = known(harness, status, surface, False), known(
                    harness, status, surface, True
                )
                variants = [
                    ("clean", root, "projected", clean),
                    ("root_private", {
                        **root, "authorization": {"nested": [CANARY, CANARY_TWO, CANARY]},
                        "response": CANARY, "path": CANARY_TWO, "native_session_id": CANARY,
                    }, "projected", redacted),
                    ("nested_private", {
                        **root, "usage": {**root["usage"], "credentials": [CANARY_TWO, CANARY]},
                    }, "projected", redacted),
                    ("private_subtree", {
                        **root, "prompt": {CANARY: [{"unknown": CANARY_TWO}, CANARY]},
                        "user_id": CANARY,
                    }, "projected", redacted),
                    ("unknown_root", {**root, CANARY: CANARY_TWO}, "unknown_field", None),
                    ("unknown_nested", {
                        **root, "usage": {**root["usage"], "unlisted": CANARY},
                    }, "unknown_field", None),
                    ("private_case_variant", {**root, "Authorization": CANARY},
                     "unknown_field", None),
                    ("bad_status", {**root, "status": CANARY}, "invalid_field", None),
                    ("bad_harness", {**root, "harness": CANARY}, "unsupported_harness", None),
                    ("bool_count", {
                        **root, "usage": {**root["usage"], "input_tokens": True},
                    }, "invalid_field", None),
                    ("float_count", {
                        **root, "usage": {**root["usage"], "input_tokens": 17.0},
                    }, "invalid_field", None),
                    ("bad_event", {**root, "event_kind": CANARY}, "invalid_field", None),
                ]
                for label, document, code, answer in variants:
                    cases.append(Case(
                        f"{surface}/{harness}/{status}/{label}", encoded(document),
                        surface, code, answer,
                    ))
    return cases


def individual_cases() -> list[Case]:
    surface = "diagnostic"
    root = {"harness": "codex", "status": "completed"}
    good, hidden = minimal(surface), minimal(surface, redacted=True)

    def outcome(name, value, code, expected=None, *, raw=False, selected=surface):
        return Case(name, value if raw else encoded(value), selected, code, expected)

    deep8 = CANARY
    for _ in range(7):
        deep8 = [deep8]
    # Root at depth 0; prompt list at 1, final leaf at 8.
    pad = {"harness": "codex", "status": "completed", "prompt": ""}
    pad_bytes = 4096 - len(encoded(pad))
    max_record = {
        "harness": "deepseek_harness", "status": "cancelled",
        "event_kind": "model.request.finished", "http_status": 599,
        "usage": {
            "input_tokens": 9007199254740991, "cached_input_tokens": 9007199254740991,
            "output_tokens": 9007199254740991, "reasoning_output_tokens": 9007199254740991,
            "cache_write_input_tokens": 9007199254740991,
        },
    }
    max_expected = encoded({
        **max_record, "contract_version": 1, "evidence": "synthetic_only",
        "surface": "error_summary", "redaction": "omitted_sensitive",
    })
    null_expected = encoded({
        **json.loads(good), "http_status": None, "usage": None,
    })
    zero_expected = encoded({
        **json.loads(good), "http_status": 100, "usage": {"input_tokens": 0},
    })

    class NeverRender:
        def __repr__(self):
            raise RuntimeError(CANARY)

        def __str__(self):
            raise RuntimeError(CANARY_TWO)

    return [
        outcome("minimal", root, "projected", good),
        outcome("root_canary", {**root, "prompt": CANARY}, "projected", hidden),
        outcome("null_unknown_counts", {**root, "http_status": None, "usage": None},
                "projected", null_expected),
        outcome("zero_boundary", {**root, "http_status": 100, "usage": {"input_tokens": 0}},
                "projected", zero_expected),
        outcome("max_record", {**max_record, "credential": CANARY}, "projected", max_expected,
                selected="error_summary"),
        outcome("oversized_count", {**root, "usage": {"input_tokens": 9007199254740992}},
                "invalid_field"),
        outcome("negative_count", {**root, "usage": {"input_tokens": -1}}, "invalid_field"),
        outcome("nested_count", {**root, "usage": {"input_tokens": [CANARY]}}, "invalid_field"),
        outcome("string_count", {**root, "usage": {"input_tokens": CANARY}}, "invalid_field"),
        outcome("empty_usage", {**root, "usage": {}}, "invalid_field"),
        outcome("only_private_usage", {**root, "usage": {"secret": CANARY}}, "invalid_field"),
        outcome("http_below", {**root, "http_status": 99}, "invalid_field"),
        outcome("http_above", {**root, "http_status": 600}, "invalid_field"),
        outcome("http_bool", {**root, "http_status": True}, "invalid_field"),
        outcome("http_float", {**root, "http_status": 200.0}, "invalid_field"),
        outcome("http_canary", {**root, "http_status": CANARY}, "invalid_field"),
        outcome("status_missing", {"harness": "codex"}, "invalid_field"),
        outcome("harness_missing", {"status": "completed"}, "unsupported_harness"),
        outcome("unsupported_harness", {**root, "harness": "unverified_harness"},
                "unsupported_harness"),
        outcome("unsupported_surface", root, "unsupported_surface", selected=CANARY),
        outcome("surface_object", root, "unsupported_surface", selected=NeverRender()),
        outcome("wrong_raw_type", NeverRender(), "invalid_input", raw=True),
        outcome("text_not_bytes", CANARY, "invalid_input", raw=True),
        outcome("root_array", [CANARY], "invalid_input"),
        outcome("root_null", None, "invalid_input"),
        outcome("malformed_json", b'{"prompt": "' + CANARY.encode() + b'"', "invalid_input",
                raw=True),
        outcome("invalid_utf8", b"\xff" + CANARY.encode(), "invalid_input", raw=True),
        outcome("duplicate_root", b'{"harness":"codex","status":"failed","status":"completed"}',
                "invalid_input", raw=True),
        outcome("duplicate_private", b'{"harness":"codex","status":"completed",'
                b'"prompt":{"x":1,"x":2}}', "invalid_input", raw=True),
        outcome("nonfinite", b'{"harness":"codex","status":"completed","prompt":NaN}',
                "invalid_input", raw=True),
        outcome("overflow_float", b'{"harness":"codex","status":"completed","prompt":1e999}',
                "invalid_input", raw=True),
        outcome("oversized_integer", b'{"harness":"codex","status":"completed",'
                b'"prompt":12345678901234567890}', "invalid_input", raw=True),
        outcome("surrogate", b'{"harness":"codex","status":"completed","prompt":"\\ud800"}',
                "invalid_input", raw=True),
        outcome("exact_byte_limit", {**pad, "prompt": "z" * pad_bytes}, "projected", hidden),
        outcome("over_byte_limit", {**pad, "prompt": "z" * (pad_bytes + 1)}, "input_limit"),
        outcome("exact_depth", {**root, "prompt": deep8}, "projected", hidden),
        outcome("over_depth", {**root, "prompt": [deep8]}, "input_limit"),
        outcome("exact_nodes", {**root, "prompt": [CANARY] + [0] * 120}, "projected", hidden),
        # Use small tokens to isolate node count from the byte cap.
        outcome("over_nodes", {**root, "prompt": [0] * 122}, "input_limit"),
    ]


def vocabulary_controls() -> list[Case]:
    # Literal policy vocabulary, not introspection of the implementation lists.
    # One known-answer root and nested witness for each declared omitted field.
    fields = (
        "secret", "password", "credential", "credentials", "api_key", "token",
        "authorization", "authorization_header", "headers", "prompt", "response",
        "transcript", "message", "error", "raw_error", "url", "endpoint", "path",
        "cwd", "user_id", "account_id", "account_alias", "device_id", "project_id",
        "project_slug", "event_id", "session_id", "request_id", "trace_id",
        "native_session_id", "native_turn_id", "native_agent_id", "native_attempt_id",
        "source_record_id", "model", "agent_version", "adapter_version",
    )
    cases = []
    root = {"harness": "codex", "status": "completed"}
    surface = "diagnostic"
    hidden = minimal(surface, redacted=True)
    nested_answer = encoded({
        **json.loads(hidden), "usage": {"input_tokens": 0},
    })
    for name in fields:
        cases.append(Case(
            "private-root-" + name, encoded({**root, name: CANARY}),
            surface, "projected", hidden,
        ))
        cases.append(Case(
            "private-nested-" + name,
            encoded({**root, "usage": {"input_tokens": 0, name: [CANARY, CANARY_TWO]}}),
            surface, "projected", nested_answer,
        ))
    for event_kind in ("session.started", "turn.stopped", "session.ended", "session.interrupted"):
        cases.append(Case(
            "event-kind-" + event_kind, encoded({**root, "event_kind": event_kind}),
            surface, "projected", encoded({
                **json.loads(minimal(surface)), "event_kind": event_kind,
            }),
        ))
    return cases


def load(source: str, name: str):
    module = types.ModuleType(name)
    module.__file__ = str(SOURCE)
    sys.modules[name] = module
    try:
        exec(compile(source, str(SOURCE), "exec"), module.__dict__)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module


def observe(module, case: Case):
    capture = []
    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        result = module.project(case.raw, case.surface)
        code = module.emit(case.raw, case.surface, capture.append)
    expected_writes = [] if case.expected is None else [case.expected]
    leaked = any(
        secret.encode() in item
        for secret in (CANARY, CANARY_TWO)
        for item in ([result.payload] if isinstance(result.payload, bytes) else []) +
        [value for value in capture if isinstance(value, bytes)]
    )
    exact = (
        result.code == code == case.code and result.payload == case.expected
        and capture == expected_writes and stdout.getvalue() == stderr.getvalue() == ""
    )
    return exact, leaked, result, capture, code


def require(condition: bool, code: str):
    if not condition:
        raise SystemExit(code)


def faults(module):
    writes = []
    raw = encoded({"harness": "codex", "status": "failed", "raw_error": CANARY})
    expected = minimal("error_summary", status="failed", redacted=True)

    def before(_payload):
        raise RuntimeError(CANARY_TWO)

    def after(payload):
        writes.append(payload)
        raise RuntimeError(CANARY_TWO)

    stdout, stderr = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        first = module.emit(raw, "error_summary", before)
        second = module.emit(raw, "error_summary", after)
        original = module.project

        def unexpected(*_args):
            raise RuntimeError(CANARY_TWO)

        module.project = unexpected
        try:
            third = module.emit(raw, "error_summary", writes.append)
        finally:
            module.project = original
    return (
        first == second == "sink_unconfirmed" and third == "projection_failed"
        and writes == [expected] and stdout.getvalue() == stderr.getvalue() == ""
    )


def mutations(source: str, cases: list[Case]):
    by_name = {case.name: case for case in cases}
    root = "local_capture/codex/completed/"
    # Specific source mutation and witness pairs. All are executable synthetic
    # copies, never edits to the source under verification.
    specs = [
        ("root-redaction", 'out["redaction"] = "omitted_sensitive" if redacted else "none"',
         'out["redaction"] = "omitted_sensitive" if redacted else "none"\n'
         '    out.update({key: value[key] for key in PRIVATE if key in value})',
         "root_canary"),
        ("nested-redaction",
         'if key in PRIVATE:\n            redacted = True\n            continue',
         'if key in PRIVATE:\n            redacted = True\n'
         '            out[key] = item\n            continue',
         root + "nested_private"),
        ("root-unknown", 'if set(value) - ROOT_FIELDS - PRIVATE:\n'
         '        return Projection("unknown_field")',
         'if set(value) - ROOT_FIELDS - PRIVATE:\n        pass', root + "unknown_root"),
        ("nested-unknown", 'if key not in COUNTS:\n            return None, False, "unknown_field"',
         'if key not in COUNTS:\n            continue', root + "unknown_nested"),
        ("literal-status", 'if not _member(value.get("status"), STATUSES):',
         'if False:', root + "bad_status"),
        ("bool-as-int", 'return type(value) is int and low <= value <= high',
         'return isinstance(value, int) and low <= value <= high', root + "bool_count"),
        ("over-redact", 'out["http_status"] = http_status',
         'out["http_status"] = None', root + "clean"),
        ("bypassed-sink", 'sink(result.payload)', 'sink(raw)', root + "root_private"),
        ("duplicate-key", 'if key in result:\n            raise ValueError("duplicate_key")',
         'if key in result:\n            pass', "duplicate_root"),
        ("byte-limit", 'if len(raw) > MAX_INPUT:', 'if False:', "over_byte_limit"),
        ("depth-limit", 'if depth > MAX_DEPTH or nodes > MAX_NODES:',
         'if nodes > MAX_NODES:', "over_depth"),
        ("node-limit", 'if depth > MAX_DEPTH or nodes > MAX_NODES:',
         'if depth > MAX_DEPTH:', "over_nodes"),
        ("unsupported-surface", 'if not _member(surface, SURFACES):',
         'if False:', "unsupported_surface"),
        ("sink-fault-status", 'return "sink_unconfirmed"', 'return "projected"', None),
        ("projection-fault-status", 'return "projection_failed"', 'return "projected"', None),
    ]
    killed = 0
    for label, before, after, witness in specs:
        require(source.count(before) == 1, f"mutation_anchor_{label}")
        mutated = load(source.replace(before, after), "synthetic_mutant_" + label.replace("-", "_"))
        if witness is None:
            detected = not faults(mutated)
        else:
            exact, leaked, _result, _writes, _code = observe(mutated, by_name[witness])
            detected = not exact
            if label in ("root-redaction", "nested-redaction", "bypassed-sink"):
                require(leaked, f"mutation_leak_not_witnessed_{label}")
        # A reason-specific contract mismatch (not an exception/crash) is required.
        require(detected, f"surviving_mutant_{label}")
        killed += 1
    return killed


def check_schema(payloads: list[bytes]):
    from jsonschema import Draft7Validator

    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    Draft7Validator.check_schema(schema)
    validator = Draft7Validator(schema)
    for payload in payloads:
        require(validator.is_valid(json.loads(payload)), "schema_positive_refused")
    standard = json.loads(minimal("diagnostic"))
    bad = [
        {**standard, "extra": CANARY},
        {**standard, "surface": CANARY},
        {**standard, "harness": CANARY},
        {**standard, "status": CANARY},
        {**standard, "evidence": "production"},
        {**standard, "redaction": CANARY},
        {**standard, "http_status": True},
        {**standard, "http_status": 600},
        {**standard, "usage": {"input_tokens": True}},
        {**standard, "usage": {"input_tokens": 9007199254740992}},
        {**standard, "usage": {"input_tokens": 1, "prompt": CANARY}},
        {**standard, "usage": {}},
        {key: val for key, val in standard.items() if key != "status"},
    ]
    for value in bad:
        require(not validator.is_valid(value), "schema_negative_accepted")
    return len(bad)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--schema", action="store_true")
    args = parser.parse_args()
    source = SOURCE.read_text(encoding="utf-8")
    module = load(source, "synthetic_projection")
    bounded, controls = bounded_cases(), individual_cases() + vocabulary_controls()
    cases = bounded + controls
    wrong, fp, fn, leakage = 0, 0, 0, 0
    payloads = []
    reasons = set()
    for case in cases:
        exact, leaked, result, _writes, _code = observe(module, case)
        leakage += int(leaked)
        if not exact:
            wrong += 1
            # Privacy-detector convention: FP = known benign/refined positive
            # wrongly refused/altered; FN = invalid case not exactly suppressed.
            fp += int(case.expected is not None)
            fn += int(case.expected is None)
        if result.payload is not None:
            payloads.append(result.payload)
        reasons.add(case.code)
    require(not (wrong or fp or fn or leakage), "known_answer_or_sink_mismatch")
    require(faults(module), "fault_boundary_mismatch")
    killed = mutations(source, cases)

    schema_negative = check_schema(payloads) if args.schema else None
    max_payload = max(len(p) for p in payloads)
    # Literal field maxima: max_record has longest allowed values/keys,
    # all optional fields, all count keys, 16-digit maxima, and longest marker.
    literal_max = next(c.expected for c in controls if c.name == "max_record")
    require(literal_max is not None and max_payload == len(literal_max) <= 512,
            "output_bound_witness")
    require(len(next(c.raw for c in controls if c.name == "exact_byte_limit")) == 4096,
            "input_bound_witness")
    print(json.dumps({
        "risk": "L3", "evidence": "synthetic_only", "source_sha256": hashlib.sha256(
            SOURCE.read_bytes()
        ).hexdigest(), "bounded_worlds": len(bounded), "literal_controls": len(controls),
        "positive": len(payloads), "negative": len(cases)-len(payloads),
        "fault_controls": 3, "FP": fp, "FN": fn, "known_canary_leaks": leakage,
        "reason_mismatches": wrong, "fixed_codes_exercised": len(reasons),
        "mutants_killed": killed, "survivors": 0, "max_output_bytes": max_payload,
        "schema_positive": len(payloads) if args.schema else None,
        "schema_negative": schema_negative,
        "schema_validation": "PASS" if args.schema else "NOT_RUN",
        "actual_provider_calls": 0, "harness_enforcement": "UNVERIFIED",
    }, sort_keys=True))


if __name__ == "__main__":
    main()
