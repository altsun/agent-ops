"""Offline reference evaluator only; never used by ingestion or production reports."""

from __future__ import annotations

import json
import re
from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from pathlib import Path
from typing import Any

MAX_TOKENS = 2**53 - 1
CN = timezone(timedelta(hours=8))  # Asia/Shanghai, fixed UTC+8 in 2026.
MODELS = {
    "deepseek-flash", "deepseek-v4-flash", "deepseek-v4-flash-vision-exp",
    "deepseek-v4-pro",
}
STAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d"
    r"(?:\.\d{1,6})?(?:Z|[+-](?:(?:0\d|1[0-3]):[0-5]\d|14:00))"
)
RATE = re.compile(r"(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,12})?")
CATALOG = Path(__file__).resolve().parents[1] / "config/pricing.deepseek.prototype.2026-12-05.json"


def timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not STAMP.fullmatch(value) or value.endswith("-00:00"):
        raise ValueError("explicit timestamp with timezone required")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def day(value: Any) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("ISO date required")
    return date.fromisoformat(value)


def tokens(value: Any) -> bool:
    return type(value) is int and 0 <= value <= MAX_TOKENS


def result(status: str, reason: str, **extra: Any) -> dict[str, Any]:
    return {"status": status, "reason": reason, "amount": None, **extra}


def evaluate(event: dict[str, Any], evidence: dict[str, Any] | None,
             catalog: dict[str, Any]) -> dict[str, Any]:
    """Evidence must be supplied by a trusted operator, NOT by a capture hook.

    The prototype computes a token-only API estimate, not actual invoiced cost.
    Missing/ambiguous evidence stays unknown. Never mutate the event or catalog.
    """
    if (event.get("event_kind") != "model.request.finished"
            or event.get("billing_mode") == "unknown"):
        return result("not_applicable", "not_metered_request")
    if event.get("model_provider") != "deepseek" or event.get("billing_mode") != "api_metered":
        return result("unpriced", "provider_or_billing_not_supported")
    model = event.get("model")
    if not isinstance(model, str) or model not in MODELS:
        return result("unpriced", "unknown_model")
    usage = event.get("usage")
    if (not isinstance(usage, dict) or usage.get("semantics") != "attempt_delta"
            or usage.get("quality") not in ("reported", "derived")):
        return result("insufficient_usage", "usage_not_attempt_delta")
    inp, cached, out = (
        usage.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens")
    )
    writes = usage.get("cache_write_input_tokens")
    reasoning = usage.get("reasoning_output_tokens")
    if (not all(tokens(n) for n in (inp, cached, out, writes)) or cached > inp
            or writes != 0
            or (reasoning is not None and (not tokens(reasoning) or reasoning > out))):
        return result("insufficient_usage", "missing_or_unsupported_token_breakdown")
    if (not isinstance(evidence, dict) or not isinstance(event.get("event_id"), str)
            or not event["event_id"] or evidence.get("event_id") != event["event_id"]
            or evidence.get("model") != model or evidence.get("model_provider") != "deepseek"
            or evidence.get("source") != "operator_reviewed_provider_billing_time"):
        return result("unpriced", "billing_time_not_verified")
    try:
        when = timestamp(evidence.get("billing_timestamp"))
    except (ValueError, OverflowError):
        return result("unpriced", "billing_time_not_verified")
    try:
        if (type(catalog["schema_version"]) is not int or catalog["schema_version"] != 1
                or catalog["prototype_only"] is not True
                or catalog["currency"] != "USD" or catalog["unit"] != "per_million_tokens"):
            raise ValueError("unsupported catalog")
        verified = timestamp(catalog["verified_at"])
        matches = []
        if not isinstance(catalog["versions"], list):
            raise ValueError("invalid versions")
        for version in catalog["versions"]:
            start, end = timestamp(version["effective_from"]), timestamp(version["effective_to"])
            if (start < verified or end <= start or not isinstance(version["version_id"], str)
                    or not version["version_id"] or not isinstance(version["models"], list)):
                raise ValueError("invalid version interval")
            if model in version["models"] and start <= when < end:
                matches.append(version)
        if len(matches) != 1:
            return result("unpriced", "no_unique_price_version")
        price = matches[0]
        cal = catalog["calendar"]
        if cal["timezone"] != "Asia/Shanghai" or not cal["calendar_id"]:
            raise ValueError("unsupported calendar")
        local = when.astimezone(CN)
        local_day = local.date()
        first, last = day(cal["coverage_from"]), day(cal["coverage_to"])
        if first >= last or not isinstance(cal["holidays_inclusive"], list):
            raise ValueError("invalid calendar")
        if not first <= local_day < last:
            return result("unpriced", "calendar_not_covered")
        holiday = False
        for pair in cal["holidays_inclusive"]:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError("invalid holiday interval")
            lo, hi = map(day, pair)
            if not first <= lo <= hi < last:
                raise ValueError("invalid holiday interval")
            holiday |= lo <= local_day <= hi
        # Weekends are explicitly off-peak even if designated makeup workdays.
        band = "peak" if (local.weekday() < 5 and not holiday
                          and (9 <= local.hour < 12 or 14 <= local.hour < 18)) else "off_peak"
        rates = price[band]
        values = [rates[key] for key in ("cache_hit", "cache_miss", "output")]
        if any(not isinstance(v, str) or not RATE.fullmatch(v) for v in values):
            raise ValueError("invalid rate")
        hit, miss, output = map(Decimal, values)
        with localcontext() as ctx:
            ctx.prec = 60
            amount = ((inp - cached) * miss + cached * hit + out * output) / Decimal(1000000)
            amount = amount.quantize(Decimal("0.000000000001"), rounding="ROUND_HALF_UP")
        if amount >= Decimal(10) ** 26:
            raise ValueError("amount exceeds numeric(38,12)")
        return result("priced", "token_only_estimate", amount=format(amount, "f"), currency="USD",
                      metric="api_estimate", version_id=price["version_id"],
                      calendar_id=cal["calendar_id"], band=band)
    except (KeyError, TypeError, ValueError, OverflowError, ArithmeticError):
        return result("unpriced", "invalid_catalog")


def load_catalog() -> dict[str, Any]:
    return json.loads(CATALOG.read_text(encoding="utf-8"))
