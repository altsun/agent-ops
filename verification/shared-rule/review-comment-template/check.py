"""Offline L1 policy-text check, not a runtime validator of reviewer comments."""

import hashlib
import json
import re
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RULE = ROOT / "catalog/rules/core/verification.md"
BASE = "06dbf42369d21fee2977f19682443a79553a5c4e"
OLD_BLOB = "046dd48a645793299cc22b12fe3aa70aaf0835be"
BEGIN = "Review comment template ("
END = "\n\n## Merge gate (fail closed)"
OLD = """Review comment template (use exact values; omit nothing required by scope):

- Reviewer identity/model and independence:
- PR / full HEAD SHA / reviewed base SHA / risk level:
- Reviewed paths, affected invariants, dependencies and assumptions:
- Versioned evidence paths, commands/results, oracle, controls and limits:
- Findings (severity, location, trigger, impact) / unresolved or NOT RUN:
- Verdict: APPROVE (named scope) or BLOCK (reason); remaining merge HOLD:"""

# Independently transcribed literal expectations from the requested format.
EXPECTED_LEGEND = (
    "- 🔴 P0 — Critical",
    "- 🟠 P1 — High",
    "- 🟡 P2 — Medium",
    "- ⚪ P3 — Low",
)
EXPECTED_FIELDS = {
    "identity": ("- Reviewer:", "- Independence:"),
    "revision": ("- PR:", "| HEAD:", "| Base:"),
    "scope": ("- Risk:", "- Scope:"),
    "location": ("- Location:",),
    "evidence": ("- Trigger and evidence:", "- Evidence:"),
    "impact": ("- Impact:",),
    "action": ("- Action:",),
    "limits": ("- NOT RUN / NOT APPLICABLE:", "- Limitations:"),
    "verdict": ("- Verdict:", "- Merge HOLD / remaining gates:"),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def split_rule(text):
    require(text.count(BEGIN) == text.count(END) == 1, "section-boundary")
    start = text.index(BEGIN)
    stop = text.index(END)
    require(start < stop, "section-order")
    return text[:start], text[start:stop], text[stop:]


def verify_source(text):
    before, section, after = split_rule(text)
    # Text outside the replaced block must reconstitute the old canonical Git blob.
    baseline = (before + OLD + after).encode("utf-8")
    old_blob = hashlib.sha1(f"blob {len(baseline)}\0".encode("ascii") + baseline).hexdigest()
    require(old_blob == OLD_BLOB, "historical-policy-drift")

    legend = tuple(re.findall(r"^- . P[0-3] — .+$", section, flags=re.MULTILINE))
    require(legend == EXPECTED_LEGEND, "severity-legend")
    require("EACH finding, beginning with its colored severity" in section, "each-icon")
    require("number multiple findings in severity order" in section, "numbered-findings")
    require(section.count("```markdown\n") == 1, "template-boundary")
    template = section.split("```markdown\n", 1)[1].split("\n```", 1)[0]
    require(
        "1. 🔴 P0 — <finding title> | <confirmed / unverified concern>" in template,
        "example-finding",
    )
    for reason, fields in EXPECTED_FIELDS.items():
        require(all(field in template for field in fields), reason)
    require(
        "None in reviewed scope" in template
        and "only when no findings were identified" in section
        and "unexecuted checks passed" in section,
        "no-findings",
    )
    require(
        "NOT RUN and NOT APPLICABLE separately" in section,
        "unexecuted-separate",
    )
    require(
        "`unknown` if the model is not observed" in section
        and "Author/self-review is not independent" in section,
        "reviewer-identity",
    )
    require(
        "do not make every low-severity finding a\nblocker or approve unresolved material findings"
        in section,
        "severity-not-authority",
    )
    require(
        "remaining CI, owner or infrastructure gates separate" in section
        and "neither overall security PASS nor merge or deploy" in section,
        "remaining-authority",
    )


def model_finding(icon, priority, facts):
    # Model the text's bounded format property only, not real review validity.
    mapping = {"P0": "🔴", "P1": "🟠", "P2": "🟡", "P3": "⚪"}
    return bool(icon) and mapping.get(priority) == icon and all(facts)


def check_format():
    # Literal independent truth-table rows: icon order red/orange/yellow/white/green/blue/absent,
    # priority order P0/P1/P2/P3/absent. Four required detail fields have all 16 worlds;
    # only the last literal bitmask (1111) allows an otherwise matching pair.
    icons = ("🔴", "🟠", "🟡", "⚪", "🟢", "🔵", "")
    priorities = ("P0", "P1", "P2", "P3", "")
    oracle = ("10000", "01000", "00100", "00010", "00000", "00000", "00000")
    worlds = admissions = fp = fn = 0
    for i, j, details in product(range(7), range(5), range(16)):
        facts = tuple(bool(details & (1 << bit)) for bit in range(4))
        expected = oracle[i][j] == "1" and details == 15
        actual = model_finding(icons[i], priorities[j], facts)
        worlds += 1
        admissions += actual
        fp += actual and not expected
        fn += expected and not actual
    require((worlds, admissions, fp, fn) == (560, 4, 0, 0), "format-oracle")
    return {"worlds": worlds, "accepted": admissions, "FP": fp, "FN": fn}


def mutate_once(text, old, new):
    require(text.count(old) == 1, "mutation-target")
    return text.replace(old, new, 1)


def main():
    # Git checkout newline conversion is not a policy change; canonicalize only CRLF.
    text = RULE.read_bytes().replace(b"\r\n", b"\n").decode("utf-8", errors="strict")
    verify_source(text)
    # Each control changes actual candidate policy text, reuses the same checker, and
    # requires the intended refusal (an unrelated parse error is not a kill).
    mutants = (
        ("severity-legend", "- 🟠 P1 — High", "- P1 — High"),
        ("severity-legend", "- 🟡 P2 — Medium", "- 🟠 P2 — Medium"),
        ("severity-legend", "- ⚪ P3 — Low", "- 🟢 P3 — Low"),
        ("severity-legend", "- ⚪ P3 — Low", "- 🔵 P3 — Low"),
        ("each-icon", "EACH finding, beginning", "first finding, beginning"),
        ("numbered-findings", "number multiple findings in severity order", "list findings"),
        ("example-finding", "1. 🔴 P0 —", "1. P0 —"),
        ("location", "   - Location:", "   - Reference:"),
        ("evidence", "   - Trigger and evidence:", "   - Note:"),
        ("impact", "   - Impact:", "   - Note:"),
        ("action", "   - Action:", "   - Note:"),
        ("no-findings", "only when no findings were identified", "when checks were not run"),
        ("unexecuted-separate", "NOT RUN and NOT APPLICABLE separately", "NOT RUN as PASS"),
        (
            "reviewer-identity",
            "Author/self-review is not independent",
            "Author review is independent",
        ),
        (
            "severity-not-authority",
            "do not make every low-severity finding a",
            "make every low finding a",
        ),
        (
            "remaining-authority",
            "neither overall security PASS nor merge or deploy",
            "overall security PASS and merge or deploy",
        ),
        (
            "historical-policy-drift",
            "A mixed patch with any visible change still needs",
            "A mixed patch with any visible change never needs",
        ),
    )
    killed = []
    for reason, old, new in mutants:
        try:
            verify_source(mutate_once(text, old, new))
        except ValueError as exc:
            require(str(exc) == reason, f"unexpected control result: {exc}")
            killed.append(reason)
        else:
            raise ValueError(f"surviving source mutation: {reason}")
    print(
        json.dumps(
            {
                "base": BASE,
                "old_rule_blob": OLD_BLOB,
                "candidate_rule_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "format_model": check_format(),
                "source_controls_passed": len(killed),
                "source_mutants_killed": killed,
                "limit": "policy source and bounded format only; no live review or authority",
            },
            ensure_ascii=True,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
