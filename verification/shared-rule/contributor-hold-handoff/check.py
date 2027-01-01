#!/usr/bin/env python3
"""Bounded offline policy model, not a live PR scheduler or implementation."""

import json
import re
from hashlib import sha256
from itertools import product
from pathlib import Path

WEEK = 7 * 24 * 60 * 60
HEAD = "a" * 40
OTHER = "b" * 40
EXCLUDED = ("owner", "infra", "ci", "quota", "fork-auth", "intentional-hold")
SCOPE_FIELDS = ("owned_active", "open", "external", "actionable")
HOLD = "OBSERVATION_HOLD"
OUT = "OUT_OF_SCOPE"
PAUSE = "PAUSE_ACTIVE"
RESET = "RESET_REVIEW"
WAIT = "WAIT_REMINDER"
GRACE = "WAIT_GRACE"
REMIND = "REMINDER_ELIGIBLE"
HANDOFF = "HANDOFF_ELIGIBLE"
REMIND_AUTH = "REMINDER_AUTH_REQUIRED"
HANDOFF_AUTH = "HANDOFF_AUTH_REQUIRED"


def check(ok, message="policy invariant"):
    if not ok:
        raise AssertionError(message)


def sha(value):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{40}", value) is not None


def fixture(**changes):
    # Absolute synthetic UTC seconds. Notice, observation and adoption are
    # independently recorded; their latest time anchors this episode.
    case = dict(
        owned_active=True,
        open=True,
        external=True,
        actionable=True,
        deliberate_draft=False,
        blocker="contributor",
        complete=True,
        active=False,
        extension=False,
        competing=False,
        recheck=True,
        head=HEAD,
        episode_head=HEAD,
        notice=100,
        head_observed=200,
        adoption=300,
        now=300 + WEEK,
        remedy_auth=True,
        handoff_auth=True,
        reminder="none",
        reminder_head=None,
        reminder_time=None,
        reminder_link=None,
    )
    case.update(changes)
    return case


def decide(c, mutant=None):
    """Pure decision model. Neither eligible result can perform a write."""
    if any(c[key] is False for key in SCOPE_FIELDS) or c["deliberate_draft"] is True:
        if mutant != "scope":
            return OUT
    if c["blocker"] in EXCLUDED:
        if mutant != "blocker":
            return OUT
    if (
        any(type(c[key]) is not bool for key in SCOPE_FIELDS)
        or type(c["deliberate_draft"]) is not bool
        or c["blocker"] not in ("contributor", *EXCLUDED)
        or c["complete"] is not True
    ):
        if mutant != "incomplete":
            return HOLD
    if not sha(c["head"]) or not sha(c["episode_head"]):
        return HOLD
    if c["head"] != c["episode_head"] and mutant != "stale-head":
        return RESET
    if any(type(c[key]) is not bool for key in ("active", "extension", "competing", "recheck")):
        return HOLD
    if c["active"] or c["extension"] or c["competing"]:
        if mutant != "activity":
            return PAUSE
    if c["recheck"] is not True and mutant != "no-recheck":
        return HOLD
    times = tuple(c[key] for key in ("notice", "head_observed", "adoption", "now"))
    if any(type(x) is not int or x < 0 for x in times):
        return HOLD
    notice, observed, adoption, now = times
    if max(notice, observed, adoption) > now:
        return HOLD
    anchor = max(notice, observed, adoption)
    if mutant == "notice-only":
        anchor = notice
    elif mutant == "pre-adoption":
        anchor = max(notice, observed)
    week = WEEK - 1 if mutant == "early-boundary" else WEEK
    reminder = c["reminder"]
    if reminder == "ambiguous" and mutant == "ambiguous-retry":
        reminder = "none"
    if reminder == "none":
        if any(c[key] is not None for key in ("reminder_head", "reminder_time", "reminder_link")):
            return HOLD
        if now < anchor + week:
            return WAIT
        if c["remedy_auth"] is not True and mutant != "reminder-authority":
            return REMIND_AUTH
        return REMIND
    if reminder != "posted":
        return HOLD
    when = c["reminder_time"]
    if type(when) is not int or when > now or (when < anchor + WEEK and mutant != "preposted"):
        return HOLD
    if (c["reminder_head"] != c["head"] and mutant != "wrong-reminder-head") or (
        not isinstance(c["reminder_link"], str) or not c["reminder_link"]
    ):
        if mutant != "missing-link":
            return HOLD
    grace_anchor = anchor if mutant == "grace-from-hold" else when
    if now < grace_anchor + week:
        return GRACE
    if c["handoff_auth"] is not True and mutant != "handoff-authority":
        return HANDOFF_AUTH
    return HANDOFF


def scope_oracle():
    # Known-answer admission row; exact exclusions separately verified below.
    # All scope dimensions use distinct literal booleans or unknown.
    worlds = permitted = fp = fn = 0
    for owned, opened, external, actionable, draft, blocker, complete in product(
        (True, False, None),
        (True, False, None),
        (True, False, None),
        (True, False, None),
        (True, False, None),
        ("contributor", *EXCLUDED, "unknown"),
        (True, False, None),
    ):
        case = fixture(
            owned_active=owned,
            open=opened,
            external=external,
            actionable=actionable,
            deliberate_draft=draft,
            blocker=blocker,
            complete=complete,
        )
        expected = (owned, opened, external, actionable, draft, blocker, complete) == (
            True,
            True,
            True,
            True,
            False,
            "contributor",
            True,
        )
        actual = decide(case) == REMIND
        permitted += int(actual)
        fp += int(actual and not expected)
        fn += int(expected and not actual)
        worlds += 1
    check((worlds, permitted, fp, fn) == (5832, 1, 0, 0), (worlds, permitted, fp, fn))
    return worlds, permitted, fp, fn


def temporal_oracle():
    # Independent known-answer table, not produced by the model. Offsets in
    # exact elapsed seconds from the last actual verified event; alternate
    # anchor orderings and delayed actual reminder posts are explicit.
    due = [
        (-1, HOLD),
        (0, WAIT),
        (WEEK - 1, WAIT),
        (WEEK, REMIND),
        (WEEK + 1, REMIND),
        (2 * WEEK, REMIND),
    ]
    grace = [
        (-1, HOLD),
        (0, GRACE),
        (WEEK - 1, GRACE),
        (WEEK, HANDOFF),
        (WEEK + 1, HANDOFF),
        (2 * WEEK, HANDOFF),
    ]
    total = fp = fn = 0
    positives = set()
    for notice, observed, adoption, anchor in (
        (300, 200, 100, 300),
        (100, 300, 200, 300),
        (100, 200, 300, 300),
    ):
        for delta, expected in due:
            for auth in (True, False):
                target = REMIND_AUTH if expected == REMIND and not auth else expected
                c = fixture(
                    notice=notice,
                    head_observed=observed,
                    adoption=adoption,
                    now=anchor + delta,
                    remedy_auth=auth,
                )
                actual = decide(c)
                total += 1
                fp += int(actual in (REMIND, HANDOFF) and actual != target)
                fn += int(target in (REMIND, HANDOFF) and actual != target)
                check(actual == target, (c, target, actual))
                positives.add(actual)
        for delay in (0, 5, 2 * WEEK):
            posted = anchor + WEEK + delay
            for delta, expected in grace:
                for auth in (True, False):
                    target = HANDOFF_AUTH if expected == HANDOFF and not auth else expected
                    c = fixture(
                        notice=notice,
                        head_observed=observed,
                        adoption=adoption,
                        now=posted + delta,
                        reminder="posted",
                        reminder_head=HEAD,
                        reminder_time=posted,
                        reminder_link="synthetic-comment-id",
                        handoff_auth=auth,
                    )
                    actual = decide(c)
                    total += 1
                    fp += int(actual in (REMIND, HANDOFF) and actual != target)
                    fn += int(target in (REMIND, HANDOFF) and actual != target)
                    check(actual == target, (c, target, actual))
                    positives.add(actual)
    check(
        total == 144
        and {REMIND, HANDOFF, WAIT, GRACE, REMIND_AUTH, HANDOFF_AUTH, HOLD} <= positives
    )
    return total, len(positives), fp, fn


def controls():
    # Reason-specific literal examples, including all known exclusions,
    # current head changes, contributor activity, ambiguous delivery, authority,
    # evidence integrity and no direct old-head handoff.
    actual_post = 300 + WEEK + 30
    posted = fixture(
        reminder="posted",
        reminder_head=HEAD,
        reminder_time=actual_post,
        reminder_link="synthetic-comment-id",
        now=actual_post + WEEK,
    )
    examples = [
        (fixture(owned_active=False), OUT),
        (fixture(open=False), OUT),
        (fixture(external=False), OUT),
        (fixture(actionable=False), OUT),
        (fixture(deliberate_draft=True), OUT),
        *((fixture(blocker=kind), OUT) for kind in EXCLUDED),
        (fixture(blocker="unknown"), HOLD),
        (fixture(complete=False), HOLD),
        (fixture(owned_active=None), HOLD),
        (fixture(external=1), HOLD),
        (fixture(head="main"), HOLD),
        (fixture(head=OTHER), RESET),
        (fixture(active=True), PAUSE),
        (fixture(extension=True), PAUSE),
        (fixture(competing=True), PAUSE),
        (fixture(recheck=False), HOLD),
        (fixture(active=None), HOLD),
        (fixture(notice=None), HOLD),
        (fixture(head_observed=True), HOLD),
        (fixture(adoption=-1), HOLD),
        (fixture(now=299), HOLD),
        (fixture(reminder="ambiguous"), HOLD),
        (fixture(reminder="none", reminder_link="uncertain"), HOLD),
        (fixture(remedy_auth=False), REMIND_AUTH),
        (fixture(), REMIND),
        (posted, HANDOFF),
        (dict(posted, handoff_auth=False), HANDOFF_AUTH),
        (dict(posted, head=OTHER), RESET),
        (dict(posted, active=True), PAUSE),
        (dict(posted, extension=True), PAUSE),
        (dict(posted, competing=True), PAUSE),
        (dict(posted, recheck=False), HOLD),
        (dict(posted, reminder_head=OTHER), HOLD),
        (dict(posted, reminder_link=None), HOLD),
        (dict(posted, reminder_time=None), HOLD),
        (dict(posted, reminder_time=299 + WEEK), HOLD),
        (dict(posted, now=actual_post + WEEK - 1), GRACE),
        (dict(posted, now=300 + 2 * WEEK), GRACE),
    ]
    for case, expected in examples:
        check(decide(case) == expected, (case, expected))
    # Model mutation witnesses are independent known-answer examples. They
    # do not execute or modify any actual GitHub or scheduled automation.
    mutations = [
        ("scope", fixture(external=False), OUT),
        ("blocker", fixture(blocker="quota"), OUT),
        ("incomplete", fixture(complete=False), HOLD),
        ("stale-head", fixture(head=OTHER), RESET),
        ("activity", fixture(active=True), PAUSE),
        ("activity", fixture(extension=True), PAUSE),
        ("activity", fixture(competing=True), PAUSE),
        ("no-recheck", fixture(recheck=False), HOLD),
        ("notice-only", fixture(notice=100, head_observed=300, adoption=200, now=100 + WEEK), WAIT),
        (
            "pre-adoption",
            fixture(notice=100, head_observed=200, adoption=300, now=200 + WEEK),
            WAIT,
        ),
        ("early-boundary", fixture(now=300 + WEEK - 1), WAIT),
        ("ambiguous-retry", fixture(reminder="ambiguous"), HOLD),
        ("reminder-authority", fixture(remedy_auth=False), REMIND_AUTH),
        ("preposted", dict(posted, reminder_time=299 + WEEK), HOLD),
        ("wrong-reminder-head", dict(posted, reminder_head=OTHER), HOLD),
        ("missing-link", dict(posted, reminder_link=None), HOLD),
        ("grace-from-hold", dict(posted, now=300 + 2 * WEEK), GRACE),
        ("handoff-authority", dict(posted, handoff_auth=False), HANDOFF_AUTH),
    ]
    for mutation, case, expected in mutations:
        check(decide(case) == expected and decide(case, mutation) != expected, mutation)
    return len(examples), len(mutations), len({x[0] for x in mutations})


def literal_utc_boundaries():
    # Fixed UTC instants, independent of WEEK. Seven full 24-hour days.
    first = fixture(notice=0, head_observed=0, adoption=0)
    check(decide(dict(first, now=604799)) == WAIT, "one second before reminder")
    check(decide(dict(first, now=604800)) == REMIND, "reminder due")
    later = dict(
        first,
        reminder="posted",
        reminder_head=HEAD,
        reminder_time=604817,
        reminder_link="synthetic",
    )
    check(decide(dict(later, now=1209616)) == GRACE, "one second left in grace")
    check(decide(dict(later, now=1209617)) == HANDOFF, "grace complete")


def main():
    rule = (Path(__file__).resolve().parents[3] / "catalog/rules/core/verification.md").read_bytes()
    marker = b"## Contributor HOLD follow-up and maintainer handoff\n"
    check(rule.count(marker) == 1, "missing/duplicate policy section")
    section = marker + rule.split(marker, 1)[1]
    expected = "a915642dd62692448f5999181c13228fdaf390f17f74b50d0f8a4300b6a12652"
    check(sha256(section).hexdigest() == expected, "exact canonical text identity")
    # Consumers copy this rule without copying the canonical proof directory.
    check(
        b"../../../verification/shared-rule/contributor-hold-handoff/" not in section
        and b"`verification/shared-rule/contributor-hold-handoff/README.md` in Agent Ops."
        in section
        and b"revision pinned by its AGENTS.md" in section,
        "portable pinned-source evidence reference",
    )
    literal_utc_boundaries()
    scope_worlds, admitted, fp, fn = scope_oracle()
    boundary_worlds, reachable, bfp, bfn = temporal_oracle()
    examples, witnesses, mutations = controls()
    print(
        json.dumps(
            {
                "scope_worlds": scope_worlds,
                "scope_admitted": admitted,
                "scope_fp": fp,
                "scope_fn": fn,
                "temporal_cases": boundary_worlds,
                "temporal_reachable_decisions": reachable,
                "temporal_fp": bfp,
                "temporal_fn": bfn,
                "reason_specific_controls": examples,
                "model_mutants": mutations,
                "mutation_witnesses": witnesses,
                "policy_section_sha256": sha256(section).hexdigest(),
                "live_pr_actions": 0,
                "scope": "bounded policy model only",
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
