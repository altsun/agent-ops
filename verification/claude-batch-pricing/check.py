"""Synthetic offline token-price model; not an invoice or production integration."""

import hashlib
import json
import math
import platform
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from decimal import Decimal, localcontext
from itertools import product
from pathlib import Path

BASE = "3881e4dda8e16dbbb170b177ffebbab5d755b4e4"
# Release is day-granular; conservative observation lower bound, NOT launch instant.
OBSERVED = datetime(2026, 12, 28, 2, 18, 47, tzinfo=UTC)
# One-second synthetic evidence window; not an asserted real expiration.
END = OBSERVED + timedelta(seconds=1)
PRICE = Path(__file__).resolve().with_name("price-observation.v1.json")
CATALOG = json.loads(PRICE.read_text(encoding="utf-8"))
if (
    CATALOG.get("schema_version") != 1
    or CATALOG.get("scope") != "synthetic_offline_only"
    or (CATALOG.get("provider"), CATALOG.get("route"), CATALOG.get("currency"), CATALOG.get("unit"))
    != ("anthropic", "first_party", "USD", "per_million_tokens")
    or CATALOG.get("release_date") != "2026-12-21"
    or CATALOG.get("effective_time_precision") != "release_date_only_no_backfill"
    or datetime.fromisoformat(CATALOG["observed_at"]) != OBSERVED
):
    raise RuntimeError("invalid pricing observation")
MODELS = {name: (row["input"], row["output"]) for name, row in CATALOG["models"].items()}
MODIFIERS = CATALOG["modifiers"]
FIELDS = ("input_tokens", "cache_read_input_tokens", "write_5m", "write_1h", "output_tokens")
# Independent literal table in millidollars per million tokens, class order above.
ORACLE = {
    ("claude-opus-5-6", "standard", "global"): (4000, 200, 5000, 8000, 20000),
    ("claude-opus-5-6", "batch", "global"): (2000, 100, 2500, 4000, 10000),
    ("claude-opus-5-6", "standard", "us"): (4400, 220, 5500, 8800, 22000),
    ("claude-opus-5-6", "batch", "us"): (2200, 110, 2750, 4400, 11000),
    ("claude-sonnet-5-6", "standard", "global"): (2000, 100, 2500, 4000, 10000),
    ("claude-sonnet-5-6", "batch", "global"): (1000, 50, 1250, 2000, 5000),
    ("claude-sonnet-5-6", "standard", "us"): (2200, 110, 2750, 4400, 11000),
    ("claude-sonnet-5-6", "batch", "us"): (1100, 55, 1375, 2200, 5500),
}
MAX = 2**53 - 1


def require(cond, msg):
    if not cond:
        raise RuntimeError(msg)


def valid_int(x):
    return type(x) is int and 0 <= x <= MAX


def normalize(raw, mutant="none"):
    """Synthetic native response shape to inclusive input and output subsets."""
    if not isinstance(raw, dict) or not isinstance(raw.get("cache_creation"), dict):
        return None
    split = raw["cache_creation"]
    vals = [
        raw.get("input_tokens"),
        raw.get("cache_read_input_tokens"),
        split.get("ephemeral_5m_input_tokens"),
        split.get("ephemeral_1h_input_tokens"),
        raw.get("output_tokens"),
    ]
    if mutant == "missing_zero":
        vals = [0 if x is None else x for x in vals]
    if not all(valid_int(x) for x in vals):
        return None
    uncached, read, w5, w1, out = vals
    if (
        not valid_int(raw.get("cache_creation_input_tokens"))
        or raw["cache_creation_input_tokens"] != w5 + w1
    ):
        return None
    total = uncached + read + w5 + w1
    if total > MAX:
        return None
    details = raw.get("output_tokens_details")
    if details is not None and not isinstance(details, dict):
        return None
    thinking = details.get("thinking_tokens") if details is not None else None
    if thinking is not None and (not valid_int(thinking) or thinking > out):
        return None
    return dict(
        input_tokens=total,
        cached_input_tokens=read,
        cache_write_input_tokens=w5 + w1,
        output_tokens=out,
        reasoning_output_tokens=thinking,
        write_5m=w5,
        write_1h=w1,
    )


def estimate(e, mutant="none"):
    if not isinstance(e, dict) or not isinstance(e.get("model"), str):
        return ("unknown", None)
    # Synthetic attestation labels are fabricated; no authority inferred.
    if (
        e.get("provider") != "anthropic"
        or e.get("route") != "first_party"
        or e.get("billing_mode") != "api_metered"
        or e.get("currency") != "USD"
        or e.get("unit") != "per_million_tokens"
        or e.get("evidence") != "synthetic_reviewed_message_total"
        or e.get("observation_id") != CATALOG["observation_id"]
        or e.get("model") not in MODELS
    ):
        return ("unknown", None)
    tier, geo = e.get("tier"), e.get("geo")
    if tier not in ("standard", "batch") or geo not in ("global", "us"):
        return ("unknown", None)
    when = e.get("billing_time")
    if not isinstance(when, datetime) or when.utcoffset() is None or not OBSERVED <= when < END:
        return ("unknown", None)
    if tier == "batch":
        if not all(
            isinstance(e.get(k), str) and e[k] for k in ("workspace_id", "batch_id", "custom_id")
        ):
            return ("unknown", None)
        if e.get("final_status") in ("errored", "canceled", "expired"):
            # Terminal nonbillable receipts need no usage; malformed reported
            # usage still must not pass receipt validation.
            if e.get("usage") is not None and normalize(e["usage"], mutant) is None:
                return ("unknown", None)
            return ("not_billable", None)
        if e.get("final_status") != "succeeded":
            return ("unknown", None)
    elif e.get("final_status") != "succeeded":
        return ("unknown", None)
    usage = normalize(e.get("usage"), mutant)
    if usage is None:
        return ("unknown", None)
    read, w5, w1, out = (
        usage[k] for k in ("cached_input_tokens", "write_5m", "write_1h", "output_tokens")
    )
    uncached = usage["input_tokens"] - read - w5 - w1
    if mutant == "double_thinking":
        out += usage["reasoning_output_tokens"] or 0
    inp_rate, out_rate = map(Decimal, MODELS[e["model"]])
    with localcontext() as ctx:
        ctx.prec = 60
        cache_multiplier = Decimal(".1" if mutant == "read_01" else MODIFIERS["cache_read"])
        if mutant == "subtract_read":
            uncached -= read
        write1 = Decimal("1.25" if mutant == "flatten_ttl" else MODIFIERS["cache_write_1h"])
        cost = (
            uncached * inp_rate
            + read * inp_rate * cache_multiplier
            + w5 * inp_rate * Decimal(MODIFIERS["cache_write_5m"])
            + w1 * inp_rate * write1
            + out * out_rate
        )
        if tier == "batch" and mutant != "ignore_batch":
            cost *= Decimal(MODIFIERS["batch"])
        if geo == "us" and mutant != "ignore_geo":
            cost *= Decimal(MODIFIERS["us_inference"])
        return ("token_estimate", (cost / Decimal(1000000)).quantize(Decimal("0.000000000001")))


def event(model, tier, geo, tokens):
    i, r, w5, w1, o = tokens
    u = dict(
        input_tokens=i,
        cache_read_input_tokens=r,
        cache_creation_input_tokens=w5 + w1,
        cache_creation=dict(ephemeral_5m_input_tokens=w5, ephemeral_1h_input_tokens=w1),
        output_tokens=o,
        output_tokens_details=dict(thinking_tokens=o // 2),
    )
    return dict(
        provider="anthropic",
        route="first_party",
        billing_mode="api_metered",
        currency="USD",
        unit="per_million_tokens",
        evidence="synthetic_reviewed_message_total",
        observation_id=CATALOG["observation_id"],
        model=model,
        tier=tier,
        geo=geo,
        billing_time=OBSERVED,
        final_status="succeeded",
        workspace_id="synthetic-workspace",
        batch_id="batch-a",
        custom_id="item-a",
        usage=u,
    )


def oracle_amount(key, n):
    return Decimal(sum(c * t * 1000 for c, t in zip(ORACLE[key], n, strict=True))) / Decimal(10**12)


def canonical_receipt(value):
    """Type-tagged synthetic receipt identity, independent of mapping order."""
    kind = type(value)
    if value is None:
        return ("null",)
    if kind is bool:
        return ("bool", value)
    if kind is int:
        return ("int", value)
    if kind is float:
        if not math.isfinite(value):
            raise ValueError("nonfinite receipt metadata")
        return ("float", value.hex())
    if kind is str:
        return ("str", value)
    if kind is datetime:
        if value.utcoffset() is None:
            raise ValueError("unbound receipt time")
        return ("datetime_utc", value.astimezone(UTC).isoformat())
    if kind is list:
        return ("list", tuple(canonical_receipt(item) for item in value))
    if kind is dict:
        if not all(type(key) is str for key in value):
            raise ValueError("non-string receipt key")
        return ("dict", tuple((key, canonical_receipt(value[key])) for key in sorted(value)))
    raise ValueError("unsupported receipt value type")


def batch_summary(records, expected_keys, ended, mutant="none"):
    # Offline replay only: identity scope from reviewed synthetic batch manifest.
    if ended is not True or not expected_keys:
        return ("unknown", None)
    groups = {}
    for e in records:
        if not isinstance(e, dict) or e.get("tier") != "batch":
            return ("unknown", None)
        key = (e.get("workspace_id"), e.get("batch_id"), e.get("custom_id"))
        if not all(isinstance(k, str) and k for k in key):
            return ("unknown", None)
        if mutant == "drop_batch_identity":
            key = (key[0], "same", key[2])
        if mutant == "legacy_first_only":
            # Model the prior replay behavior solely as a negative control.
            canonical, quote = e, None
        else:
            quote = estimate(e)
            if quote[0] == "unknown":
                return ("unknown", None)
            try:
                canonical = canonical_receipt(e)
            except (ValueError, TypeError, OverflowError, RecursionError):
                return ("unknown", None)
            if mutant == "untyped_replay":
                canonical = e
        groups.setdefault(key, []).append((e, canonical, quote))
    if set(groups) != set(expected_keys):
        return ("unknown", None)
    total = Decimal(0)
    charged = False
    for entries in groups.values():
        first, canonical, quote = entries[0]
        if any(identity != canonical for _, identity, _ in entries[1:]):
            return ("unknown", None)
        if mutant == "legacy_first_only":
            quote = estimate(first)
        status, amt = quote
        if status == "unknown":
            return ("unknown", None)
        if status == "token_estimate":
            total += amt
            charged = True
    return ("token_estimate", total) if charged else ("no_billable_results", None)


def main():
    require(set(MODELS) == {k[0] for k in ORACLE}, "exact model set")
    require(all(row["status"] == "active" for row in CATALOG["models"].values()), "model status")
    positives = fp = fn = 0
    mutants = {
        m: 0
        for m in (
            "read_01",
            "subtract_read",
            "flatten_ttl",
            "ignore_batch",
            "ignore_geo",
            "missing_zero",
            "drop_batch_identity",
            "double_thinking",
            "legacy_first_only",
            "untyped_replay",
        )
    }
    for key in ORACLE:
        for n in product((0, 1, 17, 10000), repeat=5):
            e = event(*key, n)
            exp = oracle_amount(key, n)
            got = estimate(e)
            positives += 1
            if got != ("token_estimate", exp):
                fn += 1
            norm = normalize(e["usage"])
            require(
                norm is not None and norm["input_tokens"] == sum(n[:4]),
                "inclusive input normalization",
            )
            require(
                norm["cached_input_tokens"] == n[1]
                and norm["cache_write_input_tokens"] == n[2] + n[3],
                "cache partition",
            )
            for m in (
                "read_01",
                "subtract_read",
                "flatten_ttl",
                "ignore_batch",
                "ignore_geo",
                "double_thinking",
            ):
                if estimate(e, m) != ("token_estimate", exp):
                    mutants[m] += 1
    e = event("claude-opus-5-6", "batch", "global", (100000, 200000, 30000, 40000, 10000))
    require(estimate(e) == ("token_estimate", Decimal(".555")), "literal batch mixed cache example")
    negatives = []
    for field, val in (
        ("provider", "unknown"),
        ("route", "vercel_gateway"),
        ("billing_mode", "included"),
        ("currency", "EUR"),
        ("unit", "per_token"),
        ("evidence", None),
        ("observation_id", "wrong"),
        ("model", "claude-opus-5.6"),
        ("model", []),
        ("tier", "fast"),
        ("geo", None),
        ("billing_time", datetime(2026, 12, 21, tzinfo=UTC)),
        ("billing_time", datetime(2026, 12, 28)),
        ("billing_time", END),
        ("final_status", "processing"),
        ("batch_id", None),
        ("custom_id", ""),
        ("workspace_id", None),
        ("usage", None),
    ):
        x = deepcopy(e)
        x[field] = val
        negatives.append(x)
    for field, val in (
        ("input_tokens", None),
        ("cache_read_input_tokens", True),
        ("output_tokens", "5"),
        ("cache_creation_input_tokens", 1),
        ("cache_creation_input_tokens", None),
        ("input_tokens", MAX + 1),
        ("cache_creation", None),
        ("output_tokens_details", {"thinking_tokens": 10001}),
    ):
        x = deepcopy(e)
        x["usage"][field] = val
        negatives.append(x)
    for field, val in (("ephemeral_5m_input_tokens", -1), ("ephemeral_1h_input_tokens", None)):
        x = deepcopy(e)
        x["usage"]["cache_creation"][field] = val
        negatives.append(x)
    for x in negatives:
        if estimate(x) != ("unknown", None):
            fp += 1
        if estimate(x, "missing_zero") != ("unknown", None):
            mutants["missing_zero"] += 1
    a = event("claude-sonnet-5-6", "batch", "global", (100, 10, 20, 30, 40))
    b = deepcopy(a)
    b["batch_id"] = "batch-b"
    c = deepcopy(a)
    c["custom_id"] = "item-c"
    c["final_status"] = "canceled"
    d = deepcopy(a)
    d["custom_id"] = "item-d"
    d["final_status"] = "errored"
    f = deepcopy(a)
    f["custom_id"] = "item-f"
    f["final_status"] = "expired"
    keys = {(x["workspace_id"], x["batch_id"], x["custom_id"]) for x in (a, b, c, d, f)}
    # Oracle calculated from Sonnet batch global literal rates for two successes.
    expected_sum = (
        oracle_amount(("claude-sonnet-5-6", "batch", "global"), (100, 10, 20, 30, 40)) * 2
    )
    require(expected_sum == Decimal(".000771"), "batch literal arithmetic")
    controls = 0
    for rec in ([a, b, c, d, f], [f, d, c, b, a], [a, a, b, c, d, f]):
        require(
            batch_summary(rec, keys, True) == ("token_estimate", expected_sum),
            "terminal replay/ordering",
        )
        controls += 1
        if batch_summary(rec, keys, True, "drop_batch_identity") != (
            "token_estimate",
            expected_sum,
        ):
            mutants["drop_batch_identity"] += 1
    for rec, ended in (
        ([a, b, c, d, f], False),
        ([a, b, c, d], True),
        ([dict(a, tier="standard"), b, c, d, f], True),
        ([a, b, c, d, f, dict(a, usage=dict(a["usage"], output_tokens=99))], True),
    ):
        require(
            batch_summary(rec, keys, ended) == ("unknown", None),
            "missing/pending/conflicting replay",
        )
        controls += 1
    for x in (c, d, f):
        require(estimate(x) == ("not_billable", None), "terminal nonbillable")
        controls += 1
    require(
        batch_summary(
            [c, d, f], {(x["workspace_id"], x["batch_id"], x["custom_id"]) for x in (c, d, f)}, True
        )
        == ("no_billable_results", None),
        "all nonbillable",
    )
    controls += 1
    require(batch_summary([], set(), True) == ("unknown", None), "empty manifest")
    controls += 1
    # A one-token known-valid result independently priced by the integer oracle.
    # Every copy must be admitted before dedup, even when Python == aliases types.
    small = event("claude-sonnet-5-6", "batch", "global", (1, 1, 1, 1, 1))
    small_key = {(small["workspace_id"], small["batch_id"], small["custom_id"])}
    small_quote = (
        "token_estimate",
        oracle_amount(("claude-sonnet-5-6", "batch", "global"), (1, 1, 1, 1, 1)),
    )
    reversed_mapping = dict(reversed(list(deepcopy(small).items())))
    for records in ([small, reversed_mapping], [reversed_mapping, small]):
        require(batch_summary(records, small_key, True) == small_quote, "typed exact replay")
        controls += 1
    for alias in (True, 1.0):
        malformed = deepcopy(small)
        malformed["usage"]["input_tokens"] = alias
        require(estimate(malformed) == ("unknown", None), "aliased counter is invalid")
        for records in ([small, malformed], [malformed, small]):
            require(
                batch_summary(records, small_key, True) == ("unknown", None),
                "all receipt copies validated before collapsing",
            )
            controls += 1
            if batch_summary(records, small_key, True, "legacy_first_only") != ("unknown", None):
                mutants["legacy_first_only"] += 1
    # Individually admissible ignored metadata may still conflict as typed receipts.
    metadata = dict(deepcopy(small), extra={"number": 1})
    for alias in (True, 1.0):
        other = dict(deepcopy(small), extra={"number": alias})
        require(
            estimate(metadata) == estimate(other) == small_quote,
            "metadata controls admit each separate receipt",
        )
        for records in ([metadata, other], [other, metadata]):
            require(
                batch_summary(records, small_key, True) == ("unknown", None),
                "typed receipt conflict independent of order",
            )
            controls += 1
            if batch_summary(records, small_key, True, "untyped_replay") != ("unknown", None):
                mutants["untyped_replay"] += 1
    float_metadata = dict(deepcopy(small), extra={"number": 1.0})
    require(
        batch_summary([float_metadata, deepcopy(float_metadata)], small_key, True) == small_quote,
        "finite typed metadata exact replay",
    )
    controls += 1
    nonfinite = dict(deepcopy(small), extra={"number": float("nan")})
    require(
        batch_summary([nonfinite], small_key, True) == ("unknown", None),
        "nonfinite receipt metadata",
    )
    controls += 1
    canceled_invalid = deepcopy(c)
    canceled_invalid["usage"]["input_tokens"] = True
    canceled_key = {(c["workspace_id"], c["batch_id"], c["custom_id"])}
    for records in ([c, canceled_invalid], [canceled_invalid, c]):
        require(
            batch_summary(records, canceled_key, True) == ("unknown", None),
            "terminal invalid reported usage",
        )
        controls += 1
    no_usage = dict(deepcopy(c), usage=None)
    require(
        batch_summary([no_usage, deepcopy(no_usage)], canceled_key, True)
        == ("no_billable_results", None),
        "nonbillable exact no-usage receipt",
    )
    controls += 1
    require(fp == 0 and fn == 0 and all(mutants.values()), "oracle or mutation failure")
    print(
        json.dumps(
            {
                "status": "PASS",
                "scope": "synthetic token-only; no API/invoice",
                "base": BASE,
                "observed_at": OBSERVED.isoformat(),
                "python": platform.python_version(),
                "platform": platform.system(),
                "positive_worlds": positives,
                "negative_controls": len(negatives),
                "batch_controls": controls,
                "false_accepts": fp,
                "false_rejects_or_value_mismatches": fn,
                "modeled_mutant_detections": mutants,
                "file_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "observation_sha256": hashlib.sha256(PRICE.read_bytes()).hexdigest(),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
