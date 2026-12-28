"""Bounded policy-decision model, not screenshot authenticity or agent enforcement."""

import hashlib
import json
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RULE = ROOT / "catalog/rules/core/verification.md"
BASE = "d245ad56b9606708a261c97a59aa58d93aac4f16"
OLD_BLOB = "50035f0dd5e8453e4c2f9b0d0dd5508f4b05aa85"
BEGIN = b"## Visible UI changes and screenshot evidence\n"
END = b"## Verification evidence reuse and deduplication\n"

KINDS = ("visible", "mixed", "a11y-only-nonvisible", "other-ui", "not-ui", "unknown")
FIELDS = (
    "before",
    "after",
    "base",
    "head",
    "same_conditions",
    "metadata",
    "safe",
    "reason",
    "behavior_tests",
    "owner_exception",
)


def decide(kind, facts, mutant=None):
    f = dict(facts)
    if mutant and mutant.startswith("omit-"):
        f[mutant.removeprefix("omit-")] = True
    if not f["safe"]:
        return "HOLD"
    if mutant == "mixed-as-a11y" and kind == "mixed":
        kind = "a11y-only-nonvisible"
    if mutant == "unknown-as-na" and kind == "unknown":
        kind = "not-ui"
    if mutant == "other-ui-as-na" and kind == "other-ui":
        kind = "not-ui"
    if kind in ("visible", "mixed"):
        if all(f[k] for k in ("before", "after", "base", "head", "same_conditions", "metadata")):
            return "PAIR"
    elif kind == "a11y-only-nonvisible":
        if f["reason"] and f["behavior_tests"]:
            return "A11Y_EXCEPTION"
    elif kind == "not-ui" and f["reason"]:
        return "NOT_APPLICABLE"
    if mutant == "owner-as-pass" and f["owner_exception"]:
        return "PAIR"
    if f["owner_exception"]:
        return "EXCEPTION_REVIEW"
    return "HOLD"


# Independently transcribed literal acceptance patterns. Each pattern is a
# string of required field positions or '-' (don't care), in FIELDS order.
# Values follow the policy, not the implementation or its output; safety is
# required for all admitted patterns including explicit exception review.
PATTERNS = {
    "visible": ("1111111---", "PAIR"),
    "mixed": ("1111111---", "PAIR"),
    "a11y-only-nonvisible": ("------111-", "A11Y_EXCEPTION"),
    "not-ui": ("------11--", "NOT_APPLICABLE"),
    "other-ui": (None, None),
    "unknown": (None, None),
}


def matches(bits, pattern):
    return all(mark == "-" or int(mark) == value for mark, value in zip(pattern, bits, strict=True))


def oracle(kind, bits):
    pattern, verdict = PATTERNS[kind]
    if pattern is not None and matches(bits, pattern):
        return verdict
    if matches(bits, "------1--1"):
        return "EXCEPTION_REVIEW"
    return "HOLD"


def require(ok, label):
    if not ok:
        raise SystemExit(label)


def main():
    if not __debug__:
        raise SystemExit("UI screenshot verification requires assertions enabled")
    raw = RULE.read_bytes()
    require(raw.count(BEGIN) == raw.count(END) == 1, "unique policy section")
    left, right = raw.index(BEGIN), raw.index(END)
    require(left < right, "section order")
    old = raw[:left] + raw[right:]
    blob = hashlib.sha1(f"blob {len(old)}\0".encode() + old, usedforsecurity=False).hexdigest()
    require(blob == OLD_BLOB, "previous policy bytes changed")
    # Explicit known answers also anchor the acceptance-pattern oracle.
    witnesses = (
        ("visible", "1111111000", "PAIR"),
        ("mixed", "0000001110", "HOLD"),
        ("visible", "0111111000", "HOLD"),
        ("visible", "1110111000", "HOLD"),
        ("visible", "1111011000", "HOLD"),
        ("visible", "1111101000", "HOLD"),
        ("a11y-only-nonvisible", "0000001110", "A11Y_EXCEPTION"),
        ("a11y-only-nonvisible", "0000001100", "HOLD"),
        ("not-ui", "0000001100", "NOT_APPLICABLE"),
        ("other-ui", "0000001110", "HOLD"),
        ("unknown", "0000001110", "HOLD"),
        ("unknown", "0000001111", "EXCEPTION_REVIEW"),
        ("visible", "1111110001", "HOLD"),
    )
    for kind, raw_bits, expected in witnesses:
        bits = tuple(map(int, raw_bits))
        require(oracle(kind, bits) == expected, "literal witness oracle")
        require(
            decide(kind, dict(zip(FIELDS, bits, strict=True))) == expected, "literal witness model"
        )
    mutants = [
        "omit-before",
        "omit-after",
        "omit-base",
        "omit-head",
        "omit-same_conditions",
        "omit-metadata",
        "omit-safe",
        "omit-reason",
        "omit-behavior_tests",
        "mixed-as-a11y",
        "unknown-as-na",
        "other-ui-as-na",
        "owner-as-pass",
    ]
    detections = dict.fromkeys(mutants, 0)
    counts = {}
    mismatches = 0
    for kind, bits in product(KINDS, product((0, 1), repeat=len(FIELDS))):
        facts = dict(zip(FIELDS, bits, strict=True))
        expected = oracle(kind, bits)
        actual = decide(kind, facts)
        mismatches += actual != expected
        counts[expected] = counts.get(expected, 0) + 1
        for mutant in mutants:
            detections[mutant] += decide(kind, facts, mutant) != expected
    require(mismatches == 0 and all(detections.values()), "oracle or mutation mismatch")
    require(
        all(
            counts.get(label, 0) > 0
            for label in ("PAIR", "A11Y_EXCEPTION", "NOT_APPLICABLE", "HOLD", "EXCEPTION_REVIEW")
        ),
        "unreachable verdict",
    )
    print(
        json.dumps(
            {
                "status": "PASS",
                "base": BASE,
                "worlds": sum(counts.values()),
                "known_answer_witnesses": len(witnesses),
                "verdicts": counts,
                "mismatches": mismatches,
                "modeled_mutants": detections,
                "old_blob": blob,
                "section_sha256": hashlib.sha256(raw[left:right]).hexdigest(),
                "rule_sha256": hashlib.sha256(raw).hexdigest(),
                "source_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                "limits": (
                    "literal policy model and text binding only; no screenshot or enforcement proof"
                ),
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
