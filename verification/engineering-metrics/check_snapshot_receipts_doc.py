"""Docs-only scope/link/label check for the PR snapshot vs Actions receipt note."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NOTE = ROOT / "docs" / "pr-snapshots-vs-actions-receipts.md"
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")

# The security-claim check is a lexical guard, not semantic proof: it flags an
# unnegated "overall clean/security pass" phrase. Explicit disclaimers such as
# "This is not an overall security PASS." are allowed. Paraphrased claims and
# implied clearance are outside what this offline checker can establish.
SECURITY_CLAIM = re.compile(r"(?i)overall (?:clean|security) (?:pass|approved)")
NEGATED_CLAIM = re.compile(
    r"(?i)\b(?:not|no|never|without|isn't|aren't|doesn't|don't|cannot|can't|nor)\b"
    r"[^.;:!?,]{0,24}$"
)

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


def affirmative_security_claims(text):
    """Return unnegated overall-clean/security-pass phrases (lexical only)."""
    claims = []
    for match in SECURITY_CLAIM.finditer(text):
        before = text[max(0, match.start() - 48):match.start()]
        if NEGATED_CLAIM.search(before):
            continue
        claims.append(match.group(0))
    return claims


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
    if affirmative_security_claims(text):
        failures.append("claims an overall security PASS")
    if re.search(r"(?i)duration equal[sc] cost|is\s+(billed\s+)?cost", text):
        failures.append("equates duration with cost")
    return failures


# Known-valid variants must still be accepted. The disclaimer control is the
# positive counterpart to contradictory_pass_label below: an explicit negation
# is not an overall-clean/security-pass claim.
ACCEPTED_VARIANTS = (
    (
        "explicit_security_disclaimer",
        lambda t: t + "\nThis is not an overall security PASS.\n",
    ),
)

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
    for name, mutate in ACCEPTED_VARIANTS:
        found = check_note(mutate(text))
        if found:
            print("FAIL: accepted control rejected:", name, "; ".join(found))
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
    n_links = len(links(text))
    n_variants = len(ACCEPTED_VARIANTS)
    print(
        f"PASS: {n_links} links, {len(REQUIRED_SECTIONS)} required sections, "
        f"{n_variants} accepted variants, {len(MUTANTS)} mutants rejected"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
