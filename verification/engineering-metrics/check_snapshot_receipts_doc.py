"""Docs-only scope/link/label check for the PR snapshot vs Actions receipt note."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / "docs" / "pr-snapshots-vs-actions-receipts.md"
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")

# Distinct expected H2 sections for the comparison note. A label that promises
# another document's scope, or a section that goes missing, is a contradiction.
REQUIRED_SECTIONS = (
    "What each artifact can answer",
    "Verified outcome versus advisory coverage",
    "Three fictional known-answer examples",
    "Scope and limits",
)


def links(text):
    return [target for target in LINK.findall(text) if "://" not in target]


def check_note(text):
    failures = []
    for target in links(text):
        if not (NOTE.parent / target.split("#", 1)[0]).resolve().exists():
            failures.append("broken link: " + target)
    if not any("engineering-intelligence.md" in t for t in links(text)):
        failures.append("missing snapshot contract link")
    if not any(t.endswith("/ACTIONS.md") for t in links(text)):
        failures.append("missing Actions receipt link")
    if not any("engineering-metrics/AUDIT-STATUS.md" in t for t in links(text)):
        failures.append("missing status-axis audit link")
    for section in REQUIRED_SECTIONS:
        heading = re.compile(
            r"^##[ \t]+" + re.escape(section) + r"[ \t]*$", re.MULTILINE
        )
        if not heading.search(text):
            failures.append("missing section: " + section)
    if re.search(r"(?i)overall (clean|security) (pass|approved)", text):
        failures.append("claims an overall security PASS")
    if re.search(r"(?i)duration equal[sc] cost|is\s+(billed\s+)?cost", text):
        failures.append("equates duration with cost")
    return failures


# Deliberately wrong variants are injected into a known-good copy of the note.
# The broken-link control points at a nonexistent directory but keeps the
# required "engineering-metrics/ACTIONS.md" target substring, so only link
# resolution can reject it; every control additionally names the diagnostic
# it must trigger so one failure cause cannot mask another.
MUTANTS = (
    (
        "broken_link",
        lambda t: t.replace(
            "../verification/engineering-metrics/ACTIONS.md)",
            "../verification/engineering-metrics-missing/ACTIONS.md)",
            1,
        ),
        "broken link:",
    ),
    (
        "contradictory_pass_label",
        lambda t: t + "\nOverall security PASS.\n",
        "claims an overall security PASS",
    ),
    (
        "duration_is_cost",
        lambda t: t + "\nWorkflow duration is cost.\n",
        "equates duration with cost",
    ),
    (
        "missing_scope_section",
        lambda t: t.replace("## Scope and limits", "## Notes", 1),
        "missing section: Scope and limits",
    ),
)


def main():
    text = NOTE.read_text(encoding="utf-8")
    base = check_note(text)
    if base:
        print("FAIL:", "; ".join(base))
        return 1
    for name, mutate, expected in MUTANTS:
        found = check_note(mutate(text))
        if not any(expected in failure for failure in found):
            print("FAIL: control not rejected with expected diagnostic:", name)
            return 1
    required = (
        "as_of",
        "head_sha",
        "Snapshot v1 contract",
        "not billed minutes",
    )
    if not all(needle in text for needle in required):
        print("FAIL: required comparison content absent")
        return 1
    print("PASS: %d links, %d required sections, %d mutants rejected"
          % (len(links(text)), len(REQUIRED_SECTIONS), len(MUTANTS)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
