"""Synthetic offline cases; optional PostgreSQL parity via disposable local cluster."""

from __future__ import annotations

import copy
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "deepseek_preview", ROOT / "scripts/deepseek_pricing_preview.py"
)
assert SPEC and SPEC.loader
preview = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(preview)


def event(model="deepseek-flash"):
    return {
        "event_id": "1a90db91-0fb0-4908-8b29-57238bfeb714",
        "event_kind": "model.request.finished", "model_provider": "deepseek",
        "model": model, "billing_mode": "api_metered", "time_source": "capture_clock",
        "occurred_at": "2026-12-07T04:00:02Z",
        "usage": {"semantics": "attempt_delta", "quality": "reported", "input_tokens": 12000,
                  "cached_input_tokens": 8000, "output_tokens": 2500,
                  "reasoning_output_tokens": 1000, "cache_write_input_tokens": 0},
    }


def evidence(e, t):
    return {"event_id": e["event_id"], "model": e["model"], "model_provider": "deepseek",
            "source": "operator_reviewed_provider_billing_time", "billing_timestamp": t}


def cases():
    catalog = preview.load_catalog()
    # Rates: 4k miss, 8k hit, 2.5k output; reasoning already included.
    for model, peak, off in [("deepseek-flash", "0.004248000000", "0.002124000000"),
                             ("deepseek-v4-pro", "0.015532000000", "0.007766000000"),
                             ("deepseek-v4-flash", "0.004248000000", "0.002124000000"),
                             ("deepseek-v4-flash-vision-exp", "0.004248000000", "0.002124000000")]:
        for stamp, band in [("2026-12-07T00:59:59.999999Z", "off_peak"),
                            ("2026-12-07T01:00:00Z", "peak"),
                            ("2026-12-07T03:59:59.999999Z", "peak"),
                            ("2026-12-07T04:00:00Z", "off_peak"),
                            ("2026-12-07T05:59:59Z", "off_peak"),
                            ("2026-12-07T06:00:00Z", "peak"),
                            ("2026-12-07T09:59:59Z", "peak"),
                            ("2026-12-07T10:00:00Z", "off_peak"),
                            ("2026-12-07T08:00:00+07:00", "peak"),
                            ("2026-12-07T09:00:00+08:00", "peak"),
                            ("2026-12-05T06:00:00Z", "off_peak"),
                            ("2026-12-06T06:00:00Z", "off_peak")]:
            e = event(model)
            yield f"{model}-{stamp}", e, evidence(e, stamp), catalog, {
                "status": "priced", "band": band, "amount": peak if band == "peak" else off}
    e = event()
    for stamp, why in [("2026-12-05T01:35:59.999999Z", "no_unique_price_version"),
                       ("2026-12-31T16:00:00Z", "no_unique_price_version"),
                       ("2026-12-07T01:00:00", "billing_time_not_verified"),
                       ("2026-02-30T01:00:00Z", "billing_time_not_verified"),
                       ("2026-12-07T24:00:00Z", "billing_time_not_verified"),
                       ("2026-12-07T01:00:00-00:00", "billing_time_not_verified"),
                       ("2026-12-07T01:00:00+00:99", "billing_time_not_verified")]:
        yield stamp, e, evidence(e, stamp), catalog, {
            "status": "unpriced", "reason": why, "amount": None
        }
    yield "effective-start", e, evidence(e, "2026-12-05T01:36:00Z"), catalog, {
        "status": "priced", "band": "off_peak"
    }
    yield "effective-end-minus-one", e, evidence(e, "2026-12-31T15:59:59.999999Z"), catalog, {
        "status": "priced", "band": "off_peak"
    }
    t = "2026-12-07T01:00:00Z"
    for ev in (None, {**evidence(e, t), "event_id": "wrong"},
               {**evidence(e,t), "source": "capture_clock"},
               {**evidence(e,t), "model": "deepseek-v4-pro"}):
        yield "untrusted-evidence", e, ev, catalog, {
            "status": "unpriced", "reason": "billing_time_not_verified", "amount": None
        }
    for key, val in [("cached_input_tokens", None), ("cached_input_tokens", 12001),
                     ("cache_write_input_tokens", None), ("cache_write_input_tokens", 1),
                     ("input_tokens", True), ("output_tokens", -1), ("output_tokens", 2**53),
                     ("input_tokens", "12000"), ("reasoning_output_tokens", 2501),
                     ("quality", "unavailable"), ("semantics", "cumulative")]:
        bad = copy.deepcopy(e)
        bad["usage"][key] = val
        yield f"usage-{key}-{val}", bad, evidence(bad, t), catalog, {
            "status": "insufficient_usage", "amount": None
        }
    for key, val in [("model_provider", "openai"), ("model_provider", None),
                     ("billing_mode", "chatgpt_subscription"),
                     ("model", "deepseek-v4-pro-unknown")]:
        bad = {**e, key: val}
        yield f"identity-{key}-{val}", bad, evidence(bad,t), catalog, {
            "status": "unpriced", "amount": None
        }
    for cached, amount in [(0, "0.006600000000"), (12000, "0.003072000000")]:
        v = copy.deepcopy(e)
        v["usage"]["cached_input_tokens"] = cached
        yield f"cache-{cached}", v, evidence(v,t), catalog, {"status": "priced", "amount": amount}
    zero = copy.deepcopy(e)
    zero["usage"].update(input_tokens=0, cached_input_tokens=0, output_tokens=0,
                         reasoning_output_tokens=0)
    yield "explicit-zero", zero, evidence(zero,t), catalog, {
        "status": "priced", "amount": "0.000000000000"
    }
    # These are synthetic effective intervals, NOT evidence of historical DeepSeek pricing.
    hist = copy.deepcopy(catalog)
    hist["verified_at"] = "2026-09-01T00:00:00Z"
    for v in hist["versions"]:
        v["effective_from"] = hist["verified_at"]
    for stamp, band in [("2026-09-25T01:00:00Z", "off_peak"), ("2026-10-01T06:00:00Z", "off_peak"),
                        ("2026-10-10T01:00:00Z", "off_peak"), ("2026-10-08T01:00:00Z", "peak")]:
        yield f"synthetic-calendar-{stamp}", e, evidence(e,stamp), hist, {
            "status": "priced", "band": band
        }
    c = copy.deepcopy(catalog)
    c["calendar"]["coverage_to"] = "2026-12-07"
    yield "calendar-expired", e, evidence(e,t), c, {
        "status": "unpriced", "reason": "calendar_not_covered"
    }
    c = copy.deepcopy(catalog)
    c["versions"].append(copy.deepcopy(c["versions"][0]))
    yield "overlap", e, evidence(e,t), c, {
        "status": "unpriced", "reason": "no_unique_price_version"
    }
    c = copy.deepcopy(catalog)
    c["versions"][0]["peak"]["cache_hit"] = None
    yield "missing-rate", e, evidence(e,t), c, {"status": "unpriced", "reason": "invalid_catalog"}
    c = copy.deepcopy(catalog)
    c["versions"][0]["effective_to"] = None
    yield "open-ended-rate", e, evidence(e,t), c, {
        "status": "unpriced", "reason": "invalid_catalog"
    }
    c = copy.deepcopy(catalog)
    c["calendar"]["holidays_inclusive"].append(["2026-12-09", "2026-12-08"])
    yield "invalid-holiday", e, evidence(e,t), c, {
        "status": "unpriced", "reason": "invalid_catalog"
    }
    # Adjacent versions must select exactly one at the half-open boundary.
    c = copy.deepcopy(catalog)
    next_version = copy.deepcopy(c["versions"][0])
    c["versions"][0]["effective_to"] = t
    next_version.update(effective_from=t, version_id="synthetic-next")
    next_version["peak"]["output"] = "2.40"
    c["versions"].append(next_version)
    yield "new-version", e, evidence(e,t), c, {
        "status": "priced", "version_id": "synthetic-next", "amount": "0.007248000000"
    }


CASES = list(cases())


@pytest.mark.parametrize("name,e,ev,cat,expected", CASES, ids=[v[0] for v in CASES])
def test_preview(name, e, ev, cat, expected):
    before = copy.deepcopy((e, ev, cat))
    actual = preview.evaluate(e, ev, cat)
    assert {k: actual[k] for k in expected} == expected
    assert preview.evaluate(e, ev, cat) == actual
    assert (e, ev, cat) == before
    if actual["status"] != "priced":
        assert actual["amount"] is None


def pg_binary(name):
    direct = shutil.which(name)
    if direct:
        return direct
    for p in sorted(Path('/usr/lib/postgresql').glob(f'*/bin/{name}'), reverse=True):
        return str(p)
    return None


def test_postgresql_parity():
    # Never use DATABASE_URL, a pre-existing cluster or network socket.
    initdb, pg_ctl, psql = (pg_binary(n) for n in ('initdb', 'pg_ctl', 'psql'))
    if not all((initdb, pg_ctl, psql)) or (hasattr(os, 'geteuid') and os.geteuid() == 0):
        pytest.skip('local PostgreSQL binaries and a non-root user required')
    if os.name != 'posix':
        pytest.skip('isolated Unix socket runner requires POSIX')
    with tempfile.TemporaryDirectory(prefix='ds-pg-') as tmp:
        data = str(Path(tmp) / 'data')
        sock = str(Path(tmp) / 'sock')
        Path(sock).mkdir()
        # Fixed port is local to a unique Unix socket directory; TCP disabled.
        env = {k:v for k,v in os.environ.items() if not k.startswith('PG') and k != 'DATABASE_URL'}
        subprocess.run(
            [initdb, "-D", data, "-A", "trust", "-U", "preview", "--no-locale"],
            env=env, check=True, capture_output=True,
        )
        subprocess.run(
            [pg_ctl, "-D", data, "-l", str(Path(tmp) / "pg.log"),
             "-o", f"-k {sock} -h '' -p 55439", "-w", "start"],
            env=env, check=True, capture_output=True,
        )
        try:
            sql = (ROOT / 'db/prototypes/deepseek_pricing.sql').read_text(encoding='utf-8')
            def literal(v):
                return "'" + json.dumps(v, separators=(',', ':')).replace("'", "''") + "'::jsonb"
            for zone in ('UTC','Asia/Ho_Chi_Minh','America/Los_Angeles'):
                sql += f"\nSET TIME ZONE '{zone}';\n"
                for _,e,ev,cat,_ in CASES:
                    sql += (
                        f"SELECT pg_temp.deepseek_pricing_preview({literal(e)},"
                        f"{literal(ev)},{literal(cat)});\n"
                    )
            proc = subprocess.run(
                [psql, "-X", "-qAt", "-v", "ON_ERROR_STOP=1", "-h", sock,
                 "-p", "55439", "-U", "preview", "-d", "postgres"],
                input=sql, text=True, env=env, check=True, capture_output=True,
            )
            got = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
            assert got == [preview.evaluate(e,ev,cat) for _,e,ev,cat,_ in CASES] * 3
        finally:
            subprocess.run(
                [pg_ctl, "-D", data, "-m", "immediate", "-w", "stop"],
                env=env, check=True, capture_output=True,
            )
