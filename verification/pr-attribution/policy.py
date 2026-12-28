"""Pure offline reference for the agent PR attribution decision contract.

No GitHub call, I/O, label creation/write, telemetry, or identity discovery.
Input public-observation flags must be set by a trustworthy human/agent;
a permitted character shape is not evidence that an ID is public.
"""
import re

SLUG = re.compile(r"[a-z0-9](?:[a-z0-9._-]{0,30}[a-z0-9])?")

def public_slug(value, observed_public):
    if observed_public is not True or not isinstance(value, str):
        return None
    if not value.isascii():
        return None
    normalized = value.strip(" ").lower()
    return normalized if SLUG.fullmatch(normalized) else None

def required_labels(scope, observations):
    if scope != "new-agent-pr":
        return frozenset()
    creators = [record for role, record in observations if role == "primary-creator"]
    creator = creators[0] if len(creators) == 1 else {}
    name = public_slug(*creator.get("agent", (None, False)))
    model = public_slug(*creator.get("model", (None, False))) or "unknown"
    harness = public_slug(*creator.get("harness", (None, False))) or "unknown"
    labels = {"agent-authored", "model:" + model, "harness:" + harness}
    if name and name != "unknown":
        labels.add("agent:" + name)
    return frozenset(labels)

def reserved(label):
    family = label.strip().lower().split(":", 1)[0].strip()
    return family in {"agent-authored", "agent", "model", "harness"}

def assess(scope, observations, labels, definitions, complete_snapshot, may_apply):
    """Return status, reason and *only* missing exact labels on eligible APPLY.

    PASS describes presence in the supplied snapshot, never a write receipt
    or merge approval. The caller must re-observe after any approved action.
    """
    expected = required_labels(scope, observations)
    if not expected:
        if scope in {"human", "dependabot", "external-contributor", "historical-agent"}:
            return "EXEMPT", "outside-scope", ()
        return "HOLD", "scope-unknown", ()
    if complete_snapshot is not True:
        return "HOLD", "snapshot-incomplete", ()
    current = [label for label in labels if reserved(label)]
    if len(current) != len(set(current)) or set(current) - expected:
        return "HOLD", "reserved-conflict", ()
    missing = tuple(sorted(expected - set(current)))
    if not missing:
        return "PASS", "present", ()
    if may_apply is not True:
        return "HOLD", "write-unavailable", ()
    if not set(missing) <= set(definitions):
        return "HOLD", "definition-unavailable", ()
    return "APPLY", "missing-only", missing
