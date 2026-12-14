"""Offline date / actual-provider / cache / persistent-reasoning regression."""

import json
from pathlib import Path
from uuid import UUID

import pytest

from agentops.preview_model_billing import prepare_api_standard, select_price

CONFIG = Path(__file__).resolve().parents[1] / "config" / "pricing.openai.2026-12-14.json"
PRICES = json.loads(CONFIG.read_text())["prices"]
AT = "2026-12-14T03:00:00+00:00"
FIXTURE = {
    "synthetic": True,
    "route": {
        "requested_provider": "openai",
        "requested_model": "astra-latest",
        "actual_provider": "openai",
        "actual_model": "gpt-6.3-astra",
        "provider_attested": True,
    },
    "usage": {
        "input_tokens": 200_000,
        "cached_input_tokens": 100_000,
        "cache_write_input_tokens": 0,
        "output_tokens": 50_000,
        "reasoning_output_tokens": 30_000,
    },
}
ROUTE, USAGE = FIXTURE["route"], FIXTURE["usage"]


def test_catalog_v1_shape_and_verified_price():
    value = json.loads(CONFIG.read_text())
    assert value["schema_version"] == 1 and len(value["prices"]) == 1
    row = value["prices"][0]
    UUID(row["price_id"])
    assert row["input_rate"] == "8.00" and row["cached_input_rate"] == "0.40"
    assert row["output_rate"] == "40.00" and row["equivalent_verified"] is False
    assert row["source_url"] == "https://developers.openai.com/api/docs/models/gpt-6.3-astra"


def test_actual_model_and_persistent_reasoning_are_not_double_counted():
    expected = (200_000, 100_000, 50_000, "8.00", "0.40", "40.00")
    assert prepare_api_standard(
        ROUTE, USAGE, PRICES, AT, billing_mode="api", tier="standard",
    ) == expected
    variant = {**USAGE, "reasoning_output_tokens": 0}
    assert prepare_api_standard(
        ROUTE, variant, PRICES, AT, billing_mode="api", tier="standard",
    ) == expected


def test_unknown_tier_fails_closed_even_with_attested_model():
    assert prepare_api_standard(ROUTE, USAGE, PRICES, AT, billing_mode="api") is None


@pytest.mark.parametrize("provider,model", [
    ("openai", "gpt-6.2-astra"),
    ("vertex", "gpt-6.3-astra"),
])
@pytest.mark.parametrize("input_tokens", [200_000, 300_000])
def test_out_of_scope_route_has_no_cost_even_with_matching_verified_price(
    provider, model, input_tokens,
):
    route = {**ROUTE, "actual_provider": provider, "actual_model": model}
    prices = [{**PRICES[0], "model_provider": provider, "model_id": model}]
    assert select_price(prices, provider, model, AT) == prices[0]
    assert prepare_api_standard(
        route, {**USAGE, "input_tokens": input_tokens}, prices, AT,
        billing_mode="api", tier="standard",
    ) is None


def test_half_open_price_window():
    assert select_price(PRICES, "openai", "gpt-6.3-astra", "2026-12-14T02:48:59Z") is None
    assert select_price(PRICES, "openai", "gpt-6.3-astra", "2026-12-14T02:49:00Z")
    overlapping = [*PRICES, {**PRICES[0], "price_id": "different"}]
    with pytest.raises(ValueError, match="overlapping"):
        select_price(overlapping, "openai", "gpt-6.3-astra", AT)
    with pytest.raises(ValueError, match="timezone"):
        select_price(PRICES, "openai", "gpt-6.3-astra", "2026-12-14T00:00:00")


@pytest.mark.parametrize("route", [
    {**ROUTE, "actual_provider": "vertex"},
    {**ROUTE, "actual_model": "unknown"},
    {**ROUTE, "provider_attested": False},
    {**ROUTE, "actual_model": None},
])
def test_unverified_actual_provider_never_falls_back_to_requested(route):
    assert prepare_api_standard(
        route, USAGE, PRICES, AT, billing_mode="api", tier="standard",
    ) is None


@pytest.mark.parametrize("billing_mode,tier,context", [
    ("business", "standard", "standard"), ("chatgpt_subscription", "standard", "standard"),
    ("api", "fast", "standard"), ("api", "standard", "long"),
])
def test_pricing_is_not_chatgpt_included_usage(billing_mode, tier, context):
    assert prepare_api_standard(ROUTE, USAGE, PRICES, AT, billing_mode=billing_mode,
                                 tier=tier, context_class=context) is None


@pytest.mark.parametrize("override", [
    {"cached_input_tokens": 200_001}, {"input_tokens": 272_001},
    {"reasoning_output_tokens": 50_001},
    {"input_tokens": True}, {"cache_write_input_tokens": 1},
    {"output_tokens": -1}, {"cached_input_tokens": None},
])
def test_invalid_or_unpriced_usage_is_unknown(override):
    assert prepare_api_standard(ROUTE, {**USAGE, **override}, PRICES, AT,
                                billing_mode="api", tier="standard") is None
