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
