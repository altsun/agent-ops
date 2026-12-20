"""Independent bounded oracle for attempt-token admission; no fixtures from production."""
from itertools import product
from agentops.otlp_preview import reconcile

fields = ("cached_input_tokens", "cache_write_input_tokens", "reasoning_output_tokens")
names = ("gen_ai.usage.input_tokens.cache_read", "gen_ai.usage.input_tokens.cache_write",
         "gen_ai.usage.output_tokens.reasoning")


def compare(implementation):
    checked = 0
    for hm, om, cache, reverse in product(range(8), range(8), (0, 1, 2), (False, True)):
        hook = {"event_kind": "model.request.finished", "native_session_id": "s",
                "native_turn_id": "t", "native_attempt_id": "a", "model_provider": "openai",
                "model": "synthetic", "usage": {"semantics": "attempt_delta", "input_tokens": 10,
                                               "output_tokens": 4}}
        attrs = {"codex.session.id": "s", "codex.turn.id": "t", "codex.attempt.id": "a",
                 "gen_ai.provider.name": "openai", "gen_ai.response.model": "synthetic",
                 "gen_ai.usage.input_tokens": 10, "gen_ai.usage.output_tokens": 4}
        for bit, (local, remote, h, o) in enumerate(zip(fields, names, (1, 0, 2), (cache, 0, 2))):
            if hm & (1 << bit):
                hook["usage"][local] = h
            if om & (1 << bit):
                attrs[remote] = o
        ordered = list(attrs.items())
        if reverse:
            ordered.reverse()
        span = {"attributes": [{"key": k, "value": {"intValue": str(v)} if isinstance(v, int)
                                                  else {"stringValue": v}} for k, v in ordered]}
        payload = {"resourceSpans": [{"scopeSpans": [{"spans": [span]}]}]}
        outcome = implementation([hook], payload)
        h_full, o_full = hm == 7, om == 7
        # Complete sources alone take part; explicit zero is present evidence.
        conflict = h_full and o_full and cache != 1
        owner = None if conflict else "hook" if h_full else "otlp" if o_full else None
        expected = (owner, int(conflict), 2 - int(h_full) - int(o_full), 10 if owner else 0,
                    4 if owner else 0, 0)
        observed = outcome["observations"]
        actual = (observed[0].source if observed else None, len(outcome["conflicts"]),
                  outcome.get("excluded_with_incomplete_breakdown"), outcome["eligible_total_input_tokens"],
                  outcome["eligible_total_output_tokens"], outcome["excluded_without_proven_identity"])
        if actual != expected or len(observed) != int(owner is not None):
            raise AssertionError((hm, om, cache, reverse, expected, actual))
        checked += 1
    return checked


def mutate(receipt, mode):
    """Perturb observable result, leaving verifier and expected tuple independent."""
    if mode == "counter":
        receipt["excluded_with_incomplete_breakdown"] += 1
    elif mode == "zero-is-missing" and receipt["observations"]:
        receipt["observations"] = []
    elif mode == "false-conflict" and receipt["excluded_with_incomplete_breakdown"]:
        receipt["conflicts"] = [("s", "t", "a")]
    return receipt


if __name__ == "__main__":
    count = compare(reconcile)
    controls = ("counter", "zero-is-missing", "false-conflict")
    for mode in controls:
        try:
            compare(lambda hooks, otlp: mutate(reconcile(hooks, otlp), mode))
        except AssertionError:
            continue
        raise RuntimeError(f"fault control accepted: {mode}")
    print(f"BREAKDOWN_MODEL_PASS {count} traces; {len(controls)}/{len(controls)} fault controls")
