"""Literal oracle and actual bounded synthetic classifier/CLI mutation checks."""

import copy
import hashlib
import importlib.util
import itertools
import json
import os
import subprocess
import sys
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "classify.py"
SPEC = importlib.util.spec_from_file_location("billing_classify", SOURCE)
MODEL = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODEL)

# This table is the stated contract, not derived from the classifier or its mapping.
# All reference values are fabricated, non-credential test identities.
LABELS = (
    ("LOCAL", "LOCAL", "LOCAL_EXECUTION_REVIEW"),
    ("FREE_TIER", "REMOTE", "PROVIDER_FREE_TIER_APPLICABILITY_REVIEW"),
    ("PROMOTIONAL_CREDIT", "REMOTE", "PROVIDER_PROMOTIONAL_CREDIT_APPLICABILITY_REVIEW"),
    ("PAID", "REMOTE", "PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW"),
)
HTTP = (
    (None, "UNKNOWN"), (200, "OBSERVED_SUCCESS_RESPONSE"),
    (204, "OBSERVED_SUCCESS_RESPONSE"), (302, "OBSERVED_NON_SUCCESS_RESPONSE"),
    (402, "OBSERVED_NON_SUCCESS_RESPONSE"), (403, "OBSERVED_NON_SUCCESS_RESPONSE"),
    (404, "OBSERVED_NON_SUCCESS_RESPONSE"), (429, "OBSERVED_NON_SUCCESS_RESPONSE"),
    (503, "OBSERVED_NON_SUCCESS_RESPONSE"), ("timeout", "OBSERVED_TIMEOUT"),
)


def need(ok, message):
    if not ok:
        raise AssertionError(message)


def literal_digest(value):
    # Canonical compact sorted JSON over synthetic ASCII fields only.
    text = json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def fixture(label=LABELS[1]):
    claim, kind, source = label
    context = {
        "kind": kind, "provider": "syn-provider-a", "model": "syn-model-a",
        "credential_ref": None if kind == "LOCAL" else "syn-credential-a",
        "account_ref": None if kind == "LOCAL" else "syn-account-a",
        "project_ref": None if kind == "LOCAL" else "syn-project-a",
        "endpoint_ref": "syn-endpoint-a", "generation": 1,
    }
    row = {
        "evidence_ref": "syn-evidence-a", "context": dict(context), "claim": claim,
        "source": source, "review_status": "VERIFIED", "policy_revision": "provider-billing-v1",
        "reviewed_at": 100, "valid_from": 200, "expires_at": 500,
    }
    return {
        "schema_version": 1, "mode": "SYNTHETIC_OFFLINE", "policy_revision": "provider-billing-v1",
        "as_of": 300, "context": context, "evidence": [row],
        "trusted_review_digests": [literal_digest(row)], "availability_observation": None,
    }


def bind(value):
    value["trusted_review_digests"] = [literal_digest(row) for row in value["evidence"]]
    return value


def observation(value, code):
    if code is None:
        value["availability_observation"] = None
    else:
        value["availability_observation"] = {
            "context": dict(value["context"]), "observed_at": 299,
            "kind": "TIMEOUT" if code == "timeout" else "HTTP_RESPONSE",
            "http_status": None if code == "timeout" else code,
        }
    return value


def alter(value, key, replacement, *, rebind=True):
    if "." in key:
        first, rest = key.split(".", 1)
        value["evidence"][0][first][rest] = replacement
    else:
        value["evidence"][0][key] = replacement
    return bind(value) if rebind else value


def pair(value, *, conflicting=False, same_ref=False):
    row = copy.deepcopy(value["evidence"][0])
    if not same_ref:
        row["evidence_ref"] = "syn-evidence-b"
    row["reviewed_at"] = 101
    if conflicting:
        row["claim"], row["source"] = "PAID", "PROVIDER_METERED_BILLING_APPLICABILITY_REVIEW"
    value["evidence"].append(row)
    return bind(value)


def worlds(model):
    # A deliberately independent conjunction: a known class is eligible only
    # when all eight stated facts are true. The fixture generator implements
    # contrary facts without deriving expected labels from model output.
    total = admitted = fp = fn = wrong = 0
    for label, state in itertools.product(LABELS, itertools.product((False, True), repeat=8)):
        present, verified, trusted, matching, fresh, typed_source, current, no_conflict = state
        value = fixture(label)
        row = value["evidence"][0]
        if not verified:
            row["review_status"] = "UNVERIFIED"
        if not matching:
            row["context"]["generation"] = 2
        if not fresh:
            row["expires_at"] = 300
        if not typed_source:
            row["source"] = "INCONCLUSIVE"
        if not current:
            row["policy_revision"] = "provider-billing-v2"
        if not no_conflict:
            pair(value, conflicting=label[0] != "PAID")
            if label[0] == "PAID":
                value["evidence"][1]["claim"] = "FREE_TIER"
                value["evidence"][1]["source"] = "PROVIDER_FREE_TIER_APPLICABILITY_REVIEW"
        if not present:
            value["evidence"] = []
        bind(value)
        if not trusted:
            value["trusted_review_digests"] = ["0" * 64]
        expected = label[0] if all(state) else "UNKNOWN"
        result = model.classify(value)
        actual = result["billing_class"]
        total += 1
        admitted += actual != "UNKNOWN"
        fp += expected == "UNKNOWN" and actual != "UNKNOWN"
        fn += expected != "UNKNOWN" and actual == "UNKNOWN"
        wrong += expected != "UNKNOWN" and actual not in (expected, "UNKNOWN")
        need(result["classification_not_authorization"] is True, "receipt authority")
    return total, admitted, fp, fn, wrong


def controls():
    # (name, exact fixture, expected class, exact reason, exact observation).
    result = []

    def add(name, value, claim="UNKNOWN", reason="MALFORMED_INPUT", status="UNKNOWN"):
        result.append((name, value, claim, reason, status))

    for label in LABELS:
        value = fixture(label)
        add("known-" + label[0], value, label[0], "EVIDENCED_CLASS")
        value = fixture(label)
        value["as_of"] = 200
        add("start-inclusive-" + label[0], value, label[0], "EVIDENCED_CLASS")
    value = fixture()
    value["as_of"] = 499
    add("last-second", value, "FREE_TIER", "EVIDENCED_CLASS")
    value = fixture()
    value["as_of"] = 500
    add("expiry-exclusive", value, reason="STALE_OR_FUTURE")
    add("future-review", alter(fixture(), "reviewed_at", 301), reason="STALE_OR_FUTURE")
    add("future-validity", alter(fixture(), "valid_from", 301), reason="STALE_OR_FUTURE")
    add("reversed-validity", alter(fixture(), "valid_from", 501), reason="STALE_OR_FUTURE")
    add("overlong-validity", alter(fixture(), "expires_at", 86501), reason="STALE_OR_FUTURE")
    value = alter(fixture(), "expires_at", 86500)
    add("max-validity", value, "FREE_TIER", "EVIDENCED_CLASS")
    for field, wrong in (
        ("provider", "syn-provider-b"), ("model", "syn-model-b"),
        ("credential_ref", "syn-credential-b"), ("account_ref", "syn-account-b"),
        ("project_ref", "syn-project-b"), ("endpoint_ref", "syn-endpoint-b"),
        ("generation", 2),
    ):
        add("context-" + field, alter(fixture(), "context." + field, wrong),
            reason="CONTEXT_MISMATCH")
    add("unverified", alter(fixture(), "review_status", "UNVERIFIED"), reason="UNTRUSTED_EVIDENCE")
    add("wrong-policy", alter(fixture(), "policy_revision", "provider-billing-v2"),
        reason="POLICY_MISMATCH")
    add("source-decoy", alter(fixture(), "source", "LOCAL_EXECUTION_REVIEW"),
        reason="SOURCE_CLASS_MISMATCH")
    add("inconclusive", alter(fixture(), "claim", "UNKNOWN"), reason="INCONCLUSIVE_EVIDENCE")
    value = fixture()
    value["evidence"][0].update(claim="LOCAL", source="LOCAL_EXECUTION_REVIEW")
    add("remote-as-local", bind(value), reason="CLASS_CONTEXT_MISMATCH")
    value = fixture(LABELS[0])
    value["evidence"][0].update(claim="FREE_TIER", source=LABELS[1][2])
    add("local-as-free", bind(value), reason="CLASS_CONTEXT_MISMATCH")
    add("same-class-corroboration", pair(fixture()), "FREE_TIER", "EVIDENCED_CLASS")
    add("conflict", pair(fixture(), conflicting=True), reason="CONFLICTING_EVIDENCE")
    add("duplicate-reference", pair(fixture(), same_ref=True), reason="DUPLICATE_EVIDENCE")
    value = fixture()
    value["trusted_review_digests"] = []
    add("missing-trust", value, reason="EVIDENCE_SET_MISMATCH")
    add("changed-evidence-after-review", alter(fixture(), "expires_at", 501, rebind=False),
        reason="EVIDENCE_SET_MISMATCH")
    value = pair(fixture(), conflicting=True)
    value["evidence"].pop()
    add("omitted-conflicting-evidence", value, reason="EVIDENCE_SET_MISMATCH")
    value = fixture()
    value["evidence"] = []
    add("missing-evidence", bind(value), reason="NO_EVIDENCE")
    value = fixture()
    value["evidence"] = []
    add("incomplete-evidence-set", value, reason="EVIDENCE_SET_MISMATCH")
    for key, wrong in (
        ("schema_version", True), ("schema_version", 1.0), ("mode", "LIVE"),
        ("policy_revision", "provider-billing-v2"), ("as_of", -1), ("as_of", 2**53),
        ("as_of", 300.0), ("as_of", True), ("unknown_field", "syn-extra"),
    ):
        value = fixture()
        value[key] = wrong
        add("invalid-" + key + "-" + str(wrong), value)
    value = fixture()
    value["context"]["credential_ref"] = "fictional-nonsynthetic-example"
    value["evidence"][0]["context"]["credential_ref"] = "fictional-nonsynthetic-example"
    add("non-synthetic-context", bind(value))
    value = fixture()
    value["context"]["provider"] = "syn-provider-a\n"
    add("newline-context", value)
    value = fixture()
    value["evidence"][0]["raw_credential"] = "fictional-decoy"
    add("unknown-evidence-field", value)
    value = fixture()
    value["trusted_review_digests"] *= 2
    add("duplicate-trust", value)
    value = fixture()
    value["evidence"] *= 9
    add("record-cap", value)
    value = observation(fixture(), 200)
    value["availability_observation"]["http_status"] = True
    add("invalid-http", value)
    value = observation(fixture(), 200)
    value["availability_observation"]["context"]["generation"] = 2
    add("wrong-observation-context", value, "FREE_TIER", "EVIDENCED_CLASS")
    value = observation(fixture(), 200)
    value["availability_observation"]["observed_at"] = 301
    add("future-observation", value, "FREE_TIER", "EVIDENCED_CLASS")
    value = observation(fixture(), 200)
    value["as_of"] = 86699
    value["availability_observation"]["observed_at"] = 299
    add("stale-observation-and-evidence", value, reason="STALE_OR_FUTURE")
    value = observation(fixture(), 200)
    value["as_of"] = 86699
    value["availability_observation"]["observed_at"] = 299
    value["evidence"][0].update(reviewed_at=86600, valid_from=86650, expires_at=87000)
    add("stale-observation-fresh-evidence", bind(value), "FREE_TIER", "EVIDENCED_CLASS")
    for code, status in HTTP:
        for label in LABELS:
            add("observation-independent-" + label[0] + "-" + str(code),
                observation(fixture(label), code), label[0], "EVIDENCED_CLASS", status)
        value = observation(fixture(), code)
        value["evidence"] = []
        add("status-alone-" + str(code), bind(value), reason="NO_EVIDENCE", status=status)
    return result


def observe(model, value):
    result = model.classify(value)
    return result["billing_class"], result["reason"], result["availability_status"]


def verify_controls(model):
    for name, value, claim, reason, status in controls():
        result = model.classify(value)
        need(observe(model, value) == (claim, reason, status), name)
        need(result["classification_not_authorization"] is True, "authority " + name)
        if reason == "MALFORMED_INPUT":
            need(result["context_sha256"] is None and result["input_sha256"] is None, name)
        else:
            need(result["context_sha256"] == literal_digest(value["context"])
                 and result["input_sha256"] == literal_digest(value), "binding " + name)
    return len(controls())


def mutations():
    # Each actual source transform must admit the designated invalid fixture or
    # produce the specific incorrect class; unrelated exceptions do not count.
    source = SOURCE.read_text(encoding="utf-8")
    cases = {name: (value, claim, reason, status)
             for name, value, claim, reason, status in controls()}
    changes = (
        ("expired", 'value["as_of"] < row["expires_at"]',
         'value["as_of"] <= row["expires_at"]', "expiry-exclusive", "FREE_TIER"),
        ("unbounded", 'row["reviewed_at"] + MAX_EVIDENCE_AGE',
         'row["reviewed_at"] + MAX_UTC', "overlong-validity", "FREE_TIER"),
        ("context", 'if any(row["context"] != value["context"] for row in rows):',
         "if False:", "context-generation", "FREE_TIER"),
        ("trust-set", 'if {digest(row) for row in rows} != trusted:',
         "if False:", "omitted-conflicting-evidence", "FREE_TIER"),
        ("review", 'if any(row["review_status"] != "VERIFIED" for row in rows):',
         "if False:", "unverified", "FREE_TIER"),
        ("policy", 'if any(row["policy_revision"] != REVISION for row in rows):',
         "if False:", "wrong-policy", "FREE_TIER"),
        ("source", 'if any(row["source"] != SOURCES[row["claim"]] for row in rows):',
         "if False:", "source-decoy", "FREE_TIER"),
        ("local", 'if any((row["claim"] == "LOCAL") != (value["context"]["kind"] == "LOCAL") '
         'for row in rows):',
         "if False:", "remote-as-local", "LOCAL"),
        ("conflict", 'if len({row["claim"] for row in rows}) != 1:',
         "if False:", "conflict", "FREE_TIER"),
        ("duplicate", 'if len({row["evidence_ref"] for row in rows}) != len(rows):',
         "if False:", "duplicate-reference", "FREE_TIER"),
        ("synthetic-ref", 'return matches(value, r"syn-[a-z0-9][a-z0-9._-]{0,47}")',
         'return type(value) is str', "non-synthetic-context", "FREE_TIER"),
        ("default-free", '"billing_class": "UNKNOWN", "reason": "MALFORMED_INPUT",',
         '"billing_class": "FREE_TIER", "reason": "MALFORMED_INPUT",',
         "missing-evidence", "FREE_TIER"),
        ("http-cost", '    return outcome\n\n\ndef unique_object',
         '    if outcome["availability_status"] == "OBSERVED_SUCCESS_RESPONSE":\n'
         '        outcome["billing_class"] = "FREE_TIER"\n'
         '    return outcome\n\n\ndef unique_object',
         "status-alone-200", "FREE_TIER"),
    )
    for name, old, new, case, wrong in changes:
        need(source.count(old) == 1, "mutation anchor " + name)
        module = types.ModuleType("synthetic_mutant")
        exec(compile(source.replace(old, new, 1), "<synthetic mutant>", "exec"), module.__dict__)
        value, expected, _, _ = cases[case]
        need(expected == "UNKNOWN" and MODEL.classify(value)["billing_class"] == "UNKNOWN",
             "negative precondition " + name)
        actual = module.classify(value)["billing_class"]
        need(actual == wrong, "mutation survivor or unrelated failure " + name)
    # Parser mutations must admit otherwise-valid wire input, not merely
    # return a different parse error. The positive at the exact cap is live.
    raw = json.dumps(fixture()).encode()
    at_cap = raw + b" " * (65536 - len(raw))
    over = at_cap + b" "
    duplicate = raw[:-1] + b', "mode": "SYNTHETIC_OFFLINE"}'
    need(MODEL.classify(MODEL.parse(at_cap))["billing_class"] == "FREE_TIER", "cap positive")
    parser_changes = (
        ("if len(raw) > MAX_INPUT_BYTES:", "if False:", over),
        ("if key in result:", "if False:", duplicate),
    )
    for old, new, wire in parser_changes:
        need(source.count(old) == 1, "parser mutation anchor")
        need(MODEL.classify(MODEL.parse(wire))["billing_class"] == "UNKNOWN", "parser negative")
        module = types.ModuleType("synthetic_parser_mutant")
        exec(compile(source.replace(old, new, 1), "<synthetic parser mutant>", "exec"),
             module.__dict__)
        need(module.classify(module.parse(wire))["billing_class"] == "FREE_TIER",
             "parser mutation survivor")
    return len(changes) + len(parser_changes)


def cli_controls():
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP")
           if key in os.environ}
    opts = ["-O"] if sys.flags.optimize else []
    cmd = [sys.executable, "-I", "-B", *opts, str(SOURCE)]
    cases = [(json.dumps(fixture(label)).encode(), label[0], "EVIDENCED_CLASS")
             for label in LABELS]
    raw = json.dumps(fixture()).encode()
    cap = raw + b" " * (65536 - len(raw))
    duplicate = raw[:-1] + b', "mode": "SYNTHETIC_OFFLINE"}'
    cases.append((cap, "FREE_TIER", "EVIDENCED_CLASS"))
    cases.extend((raw, "UNKNOWN", "MALFORMED_INPUT") for raw in (
        b"", b'{"schema_version":1,"schema_version":1}', b'{"x":NaN}',
        cap + b" ", duplicate, b"[" * 2000, b"\xff",
    ))
    for raw, expected, reason in cases:
        result = subprocess.run(cmd, input=raw, capture_output=True, timeout=15,
                                env=env, check=False)
        need(result.returncode == 0 and not result.stderr, "actual CLI failure")
        receipt = json.loads(result.stdout)
        need((receipt["billing_class"], receipt["reason"]) == (expected, reason), "CLI result")
        need(receipt["classification_not_authorization"] is True, "CLI authority")
    return len(cases)


def main():
    total, admitted, fp, fn, wrong = worlds(MODEL)
    need((total, admitted, fp, fn, wrong) == (1024, 4, 0, 0, 0), "bounded oracle")
    print(json.dumps({
        "worlds": total, "admitted": admitted, "FP": fp, "FN": fn, "wrong_class": wrong,
        "reason_specific_controls": verify_controls(MODEL), "source_mutants_killed": mutations(),
        "actual_cli_controls": cli_controls(), "actual_provider_calls": 0,
        "classification_not_authorization": True,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
