"""Pure issue adapter over the existing offline PR attribution reference."""
import re


def valid_target(target):
    return (type(target) is tuple and len(target) == 3
            and target[0] == "issue" and type(target[1]) is str
            and re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", target[1]) is not None
            and type(target[2]) is int and target[2] > 0)


def assess_issue(pr, scope, observations, labels, definitions, complete_snapshot, may_apply,
                 expected_target, observed_target):
    """Decision only: exact intended issue, actual primary creator, missing-only."""
    if not (valid_target(expected_target) and valid_target(observed_target)
            and expected_target == observed_target):
        return "HOLD", "target-unverified", ()
    if scope == "new-agent-issue":
        mapped = "new-agent-pr"
    elif scope in {"human", "dependabot", "external-contributor", "historical-agent"}:
        mapped = scope
    else:
        return "HOLD", "scope-unknown", ()
    return pr.assess(mapped, observations, labels, definitions, complete_snapshot, may_apply)


def valid_snapshot(labels):
    return (type(labels) in (list, tuple) and all(type(x) is str and bool(x) for x in labels)
            and len(labels) == len(set(labels)))


def verify_readback(pr, scope, observations, expected_target, before_target, before_labels,
                    before_complete, after_target, after_labels, after_complete):
    """Completion requires exact before/after issue and preservation of prior task labels.

    PASS from assess_issue alone describes presence in one snapshot; it is not
    a receipt for a mutation. Concurrent unrelated additions are allowed, not
    deletion of a label present before the action.
    """
    if not valid_snapshot(before_labels) or not valid_snapshot(after_labels):
        return "HOLD", "snapshot-malformed"
    before = assess_issue(pr, scope, observations, before_labels, (), before_complete,
                          False, expected_target, before_target)
    if before[:2] not in (("PASS", "present"), ("HOLD", "write-unavailable")):
        return "HOLD", "before-unverified"
    after = assess_issue(pr, scope, observations, after_labels, (), after_complete,
                         False, expected_target, after_target)
    if after[:2] != ("PASS", "present"):
        return "HOLD", "after-unverified"
    unrelated = {label for label in before_labels if not pr.reserved(label)}
    if not unrelated <= set(after_labels):
        return "HOLD", "unrelated-label-loss"
    return "PASS", "preserved-and-present"
