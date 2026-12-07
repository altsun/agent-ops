"""Bounded check for the repository's manual-only CodeRabbit policy.

Run from a checkout: python3 verification/coderabbit/check_policy.py
Optional: pass a policy path. With PyYAML already installed in an isolated
environment, add --cross-check to validate original YAML and compare parser results.

Property: the declared policy admits no modeled automatic review on open or
update, including labeled, keyword, and draft cases. An explicit manual request
for a non-draft still has a path in the model. Other write-like automation
switches must also be explicitly disabled.

Method: parse the checked-in policy, enumerate 64 Boolean input valuations and
run seven negative controls and six formatting variants. The dependency-free parser intentionally implements
only the policy's small mapping subset; unknown syntax, fields, duplicates,
aliases and missing fields are rejected. This is a configuration model, not a
proof of CodeRabbit's hosted behavior, API access or review quality.
Recorded: 64/64 baseline valuations and six formatting variants passed; all
seven negative controls were rejected. The optional YAML comparison also passed.
"""
import argparse
import re
from itertools import product
from pathlib import Path
import sys

REVIEW = "reviews."
AUTO = REVIEW + "auto_review."
DISABLED = {
    REVIEW + key
    for key in (
        "request_changes_workflow", "review_status", "review_progress",
        "commit_status", "slop_detection.enabled", "auto_approvals.enabled",
        "finishing_touches.autofix.enabled", "finishing_touches.fix_ci.enabled",
        "finishing_touches.unit_tests.enabled",
    )
} | {"early_access", "chat.auto_reply"}
BOOLEAN = DISABLED | {AUTO + k for k in ("enabled", "auto_incremental_review", "drafts")}
ALLOWED = {key: {"false", "true"} for key in BOOLEAN}
ALLOWED.update({
    "version": {"2"},
    "language": {"en-US"},
    REVIEW + "profile": {"chill"},
    AUTO + "description_keyword": {'""', '"fixture"'},
    AUTO + "labels": {"[]", '["fixture"]'},
})
PARENTS = {
    ".".join(key.split(".")[:i])
    for key in ALLOWED
    for i in range(1, len(key.split(".")))
}
LINE = re.compile(r"( *)([a-z_][a-z_0-9]*):(?: +(.+))?")


def parse(text):
    path, seen, scalars = [], set(), {}
    # Check the raw text before skipping even a comment or a blank line.
    if re.search(r"[^\x20-\x7e\r\n]", text):
        raise ValueError("only printable ASCII and LF/CRLF/CR line endings are supported")
    for line in re.split(r"\r\n|[\r\n]", text):
        if not line.strip() or line.startswith("#"):
            continue
        match = LINE.fullmatch(line.rstrip(" "))
        if match is None:
            raise ValueError("unsupported YAML syntax")
        indent, key, value = match.groups()
        depth, odd = divmod(len(indent), 2)
        if odd or depth > len(path):
            raise ValueError("invalid mapping indentation")
        path = path[:depth] + [key]
        field = ".".join(path)
        if field in seen:
            raise ValueError(f"duplicate policy key: {field}")
        seen.add(field)
        if value is None:
            if field not in PARENTS:
                raise ValueError(f"unexpected mapping: {field}")
        elif value not in ALLOWED.get(field, ()):
            raise ValueError(f"unexpected policy field or value: {field}")
        else:
            scalars[field] = value
    if scalars.keys() != ALLOWED.keys():
        raise ValueError("missing required policy fields")
    return scalars


def automatic(policy, opened, updated, draft, label_matches, keyword_matches):
    if draft and policy[AUTO + "drafts"] != "true":
        return False
    enabled = policy[AUTO + "enabled"] == "true"
    opening = opened and enabled
    incremental = updated and enabled and policy[AUTO + "auto_incremental_review"] == "true"
    labeled = opened and label_matches and policy[AUTO + "labels"] != "[]"
    keyword = opened and keyword_matches and policy[AUTO + "description_keyword"] != '""'
    return opening or incremental or labeled or keyword


def verify_policy(policy):
    refused = sorted(key for key in DISABLED if policy[key] != "false")
    if refused:
        raise ValueError("unexpected automation enabled: " + ", ".join(refused))

    cases = 0
    for opened, updated, draft, label, keyword, manual in product((False, True), repeat=6):
        inputs = (opened, updated, draft, label, keyword)
        implicit = automatic(policy, *inputs)
        # The manual branch is part of the assumed model, not a service probe.
        requested = implicit or (manual and not draft)
        if implicit or requested != (manual and not draft):
            raise ValueError(f"automatic review counterexample: {inputs}")
        cases += 1
    # The baseline policy also pins options that may affect a conditional later change.
    if policy[AUTO + "auto_incremental_review"] != "false" or policy[AUTO + "drafts"] != "false":
        raise ValueError("incremental reviews and draft reviews must be explicitly disabled")
    return cases


def verify(text):
    return verify_policy(parse(text))


def cross_check_yaml(text):
    """Independently parse the original text without adding a repo dependency."""
    try:
        import yaml
    except ImportError as exc:
        raise ValueError("--cross-check needs PyYAML in the check environment") from exc

    def flatten(node, path=()):
        if isinstance(node, dict):
            for key, item in node.items():
                yield from flatten(item, path + (key,))
        elif isinstance(node, list) and not node:
            yield ".".join(path), "[]"
        elif node == "":
            yield ".".join(path), '""'
        else:
            yield ".".join(path), node

    # Reject aliases and unsupported structure before traversing YAML nodes.
    expected = parse(text)
    try:
        loaded = yaml.load(text, Loader=yaml.BaseLoader)
    except yaml.YAMLError as exc:
        raise ValueError("independent YAML parser rejected the input") from exc
    if dict(flatten(loaded)) != expected:
        raise ValueError("independent YAML parser and subset parser disagree")


def expect_rejection(label, operation, expected_error):
    try:
        operation()
    except ValueError as exc:
        if expected_error in str(exc):
            return
        raise ValueError(f"{label}: unexpected failure: {exc}") from exc
    raise ValueError(f"negative control was not detected: {label}")


def self_check(text, use_yaml=False):
    policy = parse(text)
    typed_mutations = {
        "automatic open": ("enabled", "true"),
        "description trigger": ("description_keyword", '"fixture"'),
        "label trigger": ("labels", '["fixture"]'),
    }
    for label, (key, value) in typed_mutations.items():
        target = AUTO + key
        changed = dict(policy, **{target: value})
        different = [name for name in policy if changed[name] != policy[name]]
        if different != [target]:
            raise ValueError(f"{label} did not alter just {target}")
        expect_rejection(label, lambda: verify_policy(changed), "automatic review counterexample")

    lf = re.sub(r"\r\n|\r", "\n", text)
    raw_mutations = {
        "duplicate key": (lf + "\nversion: 2\n", "duplicate policy key"),
        "unknown override": (lf + '\nextra_config: "fixture"\n', "unexpected policy field"),
        "vertical-tab line boundary": (lf.replace("\n", "\v", 1), "printable ASCII"),
        "NUL in leading comment": ("# invalid\x00\n" + lf, "printable ASCII"),
    }
    for label, (changed, error) in raw_mutations.items():
        if changed == lf:
            raise ValueError(f"{label} did not modify the document")
        expect_rejection(label, lambda: verify(changed), error)

    variants = 0
    for newline, spaces in product(("\n", "\r\n", "\r"), (" ", "  ")):
        formatted = re.sub(r"(?m)^( +(?:description_keyword|labels):) +", r"\1" + spaces, lf)
        formatted = formatted.replace("\n", newline)
        if parse(formatted) != policy or verify(formatted) != 64:
            raise ValueError("equivalent spacing or line endings changed the policy")
        if use_yaml:
            cross_check_yaml(formatted)
        variants += 1
    return len(typed_mutations) + len(raw_mutations), variants


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("config", nargs="?", type=Path,
                     default=Path(__file__).resolve().parents[2] / ".coderabbit.yaml")
    cli.add_argument("--cross-check", action="store_true",
                     help="independently compare the YAML interpretation via optional PyYAML")
    options = cli.parse_args(argv)
    try:
        # Reading bytes avoids Python's universal-newline conversion during validation.
        text = options.config.read_bytes().decode("utf-8")
        if options.cross_check:
            cross_check_yaml(text)
        cases = verify(text)
        controls, variants = self_check(text, options.cross_check)
    except (OSError, UnicodeError, ValueError) as exc:
        raise SystemExit(f"FAILED: {exc}") from None
    print(f"PASS: {cases} bounded policy valuations; {controls} negative controls rejected; "
          f"{variants} formatting variants accepted"
          + ("; independent YAML cross-check passed" if options.cross_check else ""))


if __name__ == "__main__":
    main(sys.argv[1:])
