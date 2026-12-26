"""Bounded conformance of the security fixture gate to independent admission predicates."""

from __future__ import annotations

# Assertions are part of this standalone verification contract.
if not __debug__:
    raise SystemExit("Verification requires assertions; rerun without Python optimization.")

import itertools
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

from deepseek_review_pilot import RESERVE, PilotError, read_json  # noqa: E402
from deepseek_security_review import evaluate, prepare  # noqa: E402

FILES = ROOT / "tests" / "fixtures" / "security-review"


def verify(admit=evaluate):
    source = read_json(FILES / "pack.json")
    fixtures = read_json(FILES / "responses.json")
    states = 0
    for values in itertools.product((False, True), repeat=10):
        (pack_mark, reply_mark, bound, fresh, identity,
         category, anchor, unique, budget, fix) = values
        pack, reply = deepcopy(source), deepcopy(fixtures)
        if not budget:
            pack["manifest"]["budget_microusd"] = 2 * RESERVE - 1
        approval = prepare(pack)["approval_sha256"] if bound else "0" * 64
        if not fresh:
            pack["manifest"]["cases"][0]["verification"] += " Changed after preview."
        pack["synthetic"], reply["synthetic"] = pack_mark, reply_mark
        row = reply["responses"][0]
        if not identity:
            row["head_sha"] = "d" * 40
        item = row["findings"][0]
        if not category:
            item["category"] = "performance"
        if not anchor:
            item["line"] = 2
        if not fix:
            item["fix"] = ""
        if not unique:
            row["findings"].append(deepcopy(item))
        try:
            result = admit(pack, approval, reply)
        except PilotError:
            accepted = False
        else:
            accepted = True
            assert result["mode"] == "offline-fixture-only"
            assert result["network_calls"] == result["estimated_charge_microusd"] == 0
            assert (result["simulated_cases"], result["skipped_dependency_only"]) == (2, 1)
            assert result["finding_counts"] == {"private-data": 1}
        assert accepted == all(values), values
        states += 1
    return states


def ignore_digest(pack, approval, reply):
    return evaluate(pack, prepare(pack)["approval_sha256"], reply)


def ignore_category(pack, approval, reply):
    weakened = deepcopy(reply)
    weakened["responses"][0]["findings"][0]["category"] = "private-data"
    return evaluate(pack, approval, weakened)


def ignore_head(pack, approval, reply):
    weakened = deepcopy(reply)
    weakened["responses"][0]["head_sha"] = pack["manifest"]["cases"][0]["head_sha"]
    return evaluate(pack, approval, weakened)


def main():
    states = verify()
    for mutant in (ignore_digest, ignore_category, ignore_head):
        try:
            verify(mutant)
        except AssertionError:
            pass
        else:
            raise AssertionError(f"negative control escaped: {mutant.__name__}")
    print(f"{states} bounded admission states; 3 weakened gates rejected")


if __name__ == "__main__":
    main()
