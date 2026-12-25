"""Bounded known-answer verification for native attribution links (synthetic only)."""

from __future__ import annotations

from itertools import permutations, product
from pathlib import Path
from types import ModuleType
import sys

from check_native_mapping import attr, note, payload, reconcile, span


def signature(events: list, records: dict, run) -> str:
    try:
        result = run(events, records)
    except ValueError as err:
        if str(err) == "ambiguous_span_identity":
            return "conflict"
        raise
    observations = result["observations"]
    hooks = [o for o in observations if o.source == "hook"]
    if len(hooks) != 1 or hooks[0].key != ("unrelated", "turn", "attempt-1"):
        return "lost-unrelated-hook"
    native = [o for o in observations if o.source == "otlp"]
    if not native and result["excluded_without_proven_identity"] == 1 \
            and result["eligible_total_input_tokens"] == 100:
        return "exclude"
    if len(native) == 1 and native[0].key == ("session", "turn", "attempt-1") \
            and native[0].model == "gpt-6.3-astra" and native[0].model_provider == "openai" \
            and result["excluded_without_proven_identity"] == 0 \
            and result["eligible_total_input_tokens"] == 200:
        return "accept"
    return "bad-accounting"


def check(run) -> tuple[dict, list]:
    core = ("recv", "try", "run")
    paths = [*permutations(core), (), ("recv",), ("recv", "try")]
    counts = {"accept": 0, "exclude": 0, "conflict": 0}
    failures = []
    for path, source, explicit, local, contrary in product(
        paths, ("ancestor", "child", "behind-decoy", "none"), *[(False, True)] * 3,
    ):
        records = payload(True, source in {"ancestor", "behind-decoy"}, source == "child",
                          False, explicit, False, False)
        items = records["resourceSpans"][0]["scopeSpans"][0]["spans"]
        by_id = {item["spanId"]: item for item in items}
        usage = by_id["usage"]
        if local:
            usage["attributes"] += [
                attr("conversation.id", "session"), attr("turn.id", "turn"),
                attr("gen_ai.response.model", "gpt-6.3-astra"),
            ]
        ids = ("usage", *path)
        if source == "ancestor":
            ids += ("turn",)
        elif source == "behind-decoy":
            by_id["between"] = span("between", "turn", "unrelated_job", [])
            ids += ("between", "turn")
        for a, b in zip(ids, ids[1:]):
            by_id[a]["parentSpanId"] = b
        by_id[ids[-1]].pop("parentSpanId", None)
        items[:] = [by_id[key] for key in ids]
        if source == "child" and "try" in path:
            child = by_id["sampling"]
            if contrary:
                child["attributes"] = [attr("conversation.id", "session"), attr("turn.id", "other")]
            items.append(child)
        # Oracle is a specification on the fixture: only the declared ordered path and
        # independently labeled evidence source can qualify; an explicit conflict rejects.
        answer = "exclude"
        if path == core and source == "child" and contrary:
            answer = "conflict"
        elif path == core and source in {"ancestor", "child"} and explicit:
            answer = "accept"
        counts[answer] += 1
        observed = signature([{**note(), "native_session_id": "unrelated"}], records, run)
        if observed != answer:
            failures.append((path, source, explicit, local, contrary, answer, observed))
    return counts, failures


def bridge_controls() -> None:
    data = payload(True, False, False, False, True, False, False)
    items = data["resourceSpans"][0]["scopeSpans"][0]["spans"]
    event = items[0]
    event.pop("parentSpanId")
    event["name"] = "model-request"
    event["attributes"] += [attr("conversation.id", "session"), attr("turn.id", "turn"),
                            attr("gen_ai.response.model", "gpt-6.3-astra")]
    items[:] = [event]
    assert reconcile([], data)["excluded_without_proven_identity"] == 1
    event["attributes"].append(attr("codex.session.id", "session"))
    assert reconcile([], data)["eligible_total_input_tokens"] == 100

    hint = payload(True, True, True, False, False, False, False)
    hint_items = hint["resourceSpans"][0]["scopeSpans"][0]["spans"]
    hint_items[0]["attributes"].append(attr("http.request.resend_count", 1))
    hint_items[2]["attributes"] += [attr("gen_ai.provider.name", "openai"),
                                    attr("codex.attempt.id", "attempt-1")]
    assert signature([{**note(), "native_session_id": "unrelated"}], hint, reconcile) == "exclude"


def main() -> None:
    if not __debug__:
        raise SystemExit("native role-path verification requires assertions enabled")
    path = Path(__file__).resolve().parents[2] / "src/agentops/otlp_preview.py"
    try:
        actual_source = Path(reconcile.__code__.co_filename).resolve(strict=True)
        expected_source = path.resolve(strict=True)
    except (OSError, RuntimeError):
        raise SystemExit("native role-path verification source identity mismatch") from None
    if actual_source != expected_source or expected_source != path:
        raise SystemExit("native role-path verification source identity mismatch")
    counts, failures = check(reconcile)
    assert counts == {"accept": 6, "exclude": 278, "conflict": 4}, counts
    assert not failures, failures[:8]
    bridge_controls()
    source = path.read_text(encoding="utf-8")
    changes = {
        "out-of-order-roles": (
            "if tuple(span.name for span in chain[:end]) != _NATIVE_REQUIRED_PATH:",
            "if sorted(span.name for span in chain[:end]) != sorted(_NATIVE_REQUIRED_PATH):",
        ),
        "substitute-local-alias": (
            'if (any(_field(linked, IDENTITY_ALIASES[field]) is None',
            'if (any(_field(related, IDENTITY_ALIASES[field]) is None',
        ),
        "ignore-conflicting-role": (
            'raise ValueError("ambiguous_span_identity")',
            'return sorted(values)[0]',
        ),
    }
    for case, (old, new) in changes.items():
        assert source.count(old) == 1, case
        module = ModuleType("_draft_" + case)
        sys.modules[module.__name__] = module
        exec(compile(source.replace(old, new), str(path), "exec"), module.__dict__)
        _, failed = check(module.reconcile)
        assert failed, case
        print(f"{case}: {len(failed)} intentional oracle mismatches")
    print(f"PASS {sum(counts.values())} bounded cases; {counts}; 3 extra controls")


if __name__ == "__main__":
    main()
