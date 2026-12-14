"""Authorize inputs for the offline PostgreSQL Standard API price preview.

This intentionally doesn't touch the production catalog importer or pricing SQL.
It never estimates ChatGPT / Codex subscription included usage or credits.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, NamedTuple

MAX_TOKENS = 2**53 - 1
SUPPORTED_MODEL = "gpt-6.3-astra"
STANDARD_MAX_INPUT_TOKENS = 272_000
RATE = re.compile(r"(?:0|[1-9][0-9]{0,17})(?:\.[0-9]{1,12})?")


class StandardCostInputs(NamedTuple):
    """Positional parameters for pg_temp.astra_standard_cost, not a billed amount."""

    input_tokens: int
    cache_read_tokens: int
    output_tokens: int
    input_rate: str
    cache_read_rate: str
    output_rate: str


def _date(value: object) -> datetime:
    if not isinstance(value, str):
        raise ValueError("invalid_billing_time")
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("invalid_billing_time") from error
    if stamp.tzinfo is None:
        raise ValueError("billing_time_requires_timezone")
    return stamp.astimezone(UTC)


def _count(value: object) -> int:
    if type(value) is not int or not 0 <= value <= MAX_TOKENS:
        raise ValueError("invalid_count")
    return value


def _rate(value: object) -> str:
    if not isinstance(value, str) or not RATE.fullmatch(value):
        raise ValueError("invalid_rate")
    return value


def select_price(prices: list[dict[str, Any]], provider: str, model: str,
                 occurred_at: str) -> dict[str, Any] | None:
    """Half-open timestamp windows, rejecting ambiguous overlapping catalog rows."""
    stamp = _date(occurred_at)
    matches = [row for row in prices if row.get("model_provider") == provider
               and row.get("model_id") == model
               and _date(row["effective_from"]) <= stamp
               and (row.get("effective_to") is None or stamp < _date(row["effective_to"]))]
    if len(matches) > 1:
        raise ValueError("overlapping_rate_rows")
    return matches[0] if matches else None


def prepare_api_standard(route: dict[str, Any], usage: dict[str, Any],
                          prices: list[dict[str, Any]], at: str,
                          *, billing_mode: str, tier: str | None = None,
                          context_class: str = "standard") -> StandardCostInputs | None:
    """Return SQL arguments, or None when the evidence is insufficient.

    * Pricing uses the *actual*, provider-attested model, never a requested alias.
    * Reasoning is already a subset of output. Persistent reasoning has no
      standalone token-count multiplier; do not count it twice.
    * Cache writes and long-context tiers need a separate reviewed contract.
    """
    if billing_mode != "api" or tier != "standard" or context_class != "standard":
        return None
    if route.get("provider_attested") is not True:
        return None
    provider, model = route.get("actual_provider"), route.get("actual_model")
    if (not isinstance(provider, str) or not isinstance(model, str)
            or (provider, model) != ("openai", SUPPORTED_MODEL)):
        return None
    row = select_price(prices, provider, model, at)
    if row is None or row.get("currency") != "USD" or row.get("verification_status") != "verified":
        return None
    try:
        inp, out = _count(usage["input_tokens"]), _count(usage["output_tokens"])
        # The official long-context rate applies to the ENTIRE request above
        # 272K input, regardless of caller-supplied context_class.
        if inp > STANDARD_MAX_INPUT_TOKENS:
            return None
        cache = _count(usage["cached_input_tokens"])
        write = _count(usage["cache_write_input_tokens"])
        reasoning = _count(usage["reasoning_output_tokens"])
        if cache > inp or reasoning > out or write > inp - cache:
            return None
        # The v1 price-import schema lacks cache-write pricing and long-context
        # routing, so never use its simple input rate for a billed cache write.
        if write:
            return None
        regular, cached, output = (_rate(row[k]) for k in
                                   ("input_rate", "cached_input_rate", "output_rate"))
        if Decimal(cached) > Decimal(regular):
            return None
        return StandardCostInputs(inp, cache, out, regular, cached, output)
    except (KeyError, ValueError):
        return None
