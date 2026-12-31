"""Ordinary regression gate for exact historical/current intent proof."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "verification/contributors-relationships-reader-combined/intent-compat.py"
spec = importlib.util.spec_from_file_location("intent_compat", HELPER)
proof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof)


@pytest.mark.parametrize("current", [False, True], ids=["historical", "current"])
def test_contributors_intent_bridge(tmp_path, current):
    # Both run the full unchanged historical oracle in separate exact local
    # materializations. Current uses only the explicit reviewed planner pin.
    for i, opts in enumerate(([], ["-O"])):
        proof.verify(tmp_path / str(i), current, opts)


def test_intent_source_pin_refuses_drift():
    for path, pin in {
        **proof.COMMON,
        proof.PLANNER: proof.CURRENT_PIN,
        str(proof.COMBINED / "historical-planner-445ba5f.py.fixture"): proof.OLD_PIN,
    }.items():
        data = proof.checked((ROOT / path).read_bytes(), pin)
        with pytest.raises(ValueError, match="intent source pin drift"):
            proof.checked(data + b"\n", pin)


@pytest.mark.parametrize("path", proof.DRIFT_PATHS)
@pytest.mark.parametrize("current", [False, True])
def test_materialization_refuses_actual_input_drift(tmp_path, path, current):
    proof.reject_drift(tmp_path, path, current)
