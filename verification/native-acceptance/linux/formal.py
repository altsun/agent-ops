"""Finite check of the portable evidence scope and native-attestation boundary."""

from itertools import product

from check import summarize

labels = {"cli/reboot", "cli/logon", "vscode/reboot", "vscode/logon"}
extra = "cli/other"


def verifies(gate) -> tuple[int, int]:
    cases = accepted = 0
    for status, native, order, tagged in product(
        ("FIXTURE_PASS_NOT_NATIVE", "NATIVE_EVIDENCE_CONSISTENT_REVIEW_REQUIRED", "BLOCKED"),
        (False, True, None, 0),
        product(sorted(labels | {extra}), repeat=4),
        (True, False),
    ):
        rows = [{"surface": key.split("/")[0], "recovery": key.split("/")[1],
                 "origin": "fixture" if tagged or i != 0 else "operator_observation"}
                for i, key in enumerate(order)]
        receipt = {"status": status, "native_attested": native, "cases": rows}
        expected = (
            status == "FIXTURE_PASS_NOT_NATIVE" and native is False
            and tagged and set(order) == labels
        )
        try:
            result = gate(receipt)
        except ValueError:
            assert not expected, "valid portable evidence was rejected"
        else:
            assert expected, "invalid or native evidence passed"
            assert result == {"platform": "linux", "status": "FIXTURE_PASS_NOT_NATIVE",
                              "cases": 4, "native_attested": False}
            accepted += 1
        cases += 1
    return cases, accepted


def rejects_model_mutant(gate) -> None:
    try:
        verifies(gate)
    except AssertionError:
        return
    raise AssertionError("weakened model escaped")


if __name__ == "__main__":
    count, accepted = verifies(summarize)
    rejects_model_mutant(lambda receipt: summarize({**receipt, "native_attested": False}))
    rejects_model_mutant(lambda receipt: summarize({
        **receipt, "cases": [{**row, "origin": "fixture"} for row in receipt["cases"]],
    }))
    print(f"{count} receipt states; {accepted} portable-only acceptances; "
          "2 negative controls rejected")
