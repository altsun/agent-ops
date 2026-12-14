"""Prepare one public PR review; only a local synthetic transport is shipped."""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

from build_deepseek_review_benchmark import (
    context_ref,
    isolated_renderer,
    read_context,
    render_pinned_changes,
)
from deepseek_review_pilot import (
    CEILING,
    GUIDANCE,
    MAX_INPUT_BYTES,
    REPOS,
    PilotError,
    canonical,
    exact,
    read_json,
    require,
    valid_sha,
)
from guard_deepseek_review_pilot import (
    MAX_ESTIMATE,
    MAX_RESPONSE,
    claim,
    classify,
    digest,
    finish,
    provider_body,
    reserve_at_peak,
)

MODE = "manual-synthetic-only"


def source_allowed(repo, private, state, kind, pinned_head, confirmed_head):
    return (
        isinstance(repo, str) and repo in REPOS and private is False
        and state in ("open", "closed") and kind == "behavior"
        and valid_sha(pinned_head) and pinned_head == confirmed_head
    )


def prepare(selection, checkout, expected_head):
    exact(selection, "repo", "pr", "head_sha", "base_sha", "repository_private",
          "pr_state", "kind", "context", "input_token_bound", "budget_microusd")
    repo, pr, head = selection["repo"], selection["pr"], selection["head_sha"]
    require(source_allowed(repo, selection["repository_private"], selection["pr_state"],
                           selection["kind"], head, expected_head), "public exact-head PR required")
    base = selection["base_sha"]
    require(valid_sha(base) and base != head, "invalid immutable base")
    require(type(pr) is int and 0 < pr <= 2**31 - 1, "invalid PR")
    bound, ceiling = selection["input_token_bound"], selection["budget_microusd"]
    require(type(bound) is int and 1 <= bound <= MAX_ESTIMATE, "invalid input-token estimate")
    require(type(ceiling) is int and 0 <= ceiling <= CEILING, "invalid pilot budget")
    reserve = reserve_at_peak(bound)
    require(reserve <= ceiling, "pilot budget below reservation")
    exact(selection["context"], "requirement", "verification")
    case = {"repo": repo, "pr": pr, "head_sha": head}
    for ref in selection["context"].values():
        context_ref(ref)
    with isolated_renderer(checkout) as read:
        case.update({key: read_context(read, head, ref)
                     for key, ref in selection["context"].items()})
        case["changes"] = render_pinned_changes(selection, read)
    model_request = {"guidance": GUIDANCE, "review": case}
    body = provider_body(case)
    require(len(canonical(body)) <= MAX_INPUT_BYTES, "provider body exceeds byte cap")
    return {
        "version": 1, "mode": MODE, "max_attempts": 1, "retry": False,
        "publish": False, "ceiling_microusd": ceiling,
        "source": {"repo": repo, "pr": pr, "head_sha": head, "base_sha": base,
                   "state": selection["pr_state"]},
        "request_sha256": digest(model_request), "provider_body_sha256": digest(body),
        "requests": [{"case": case, "body": body, "reserve_microusd": reserve,
                      "input_token_bound": bound}],
    }


def run_fake(preview, approval, ledger, fixture):
    # The only CLI caller supplies a freshly derived one-case preview. The existing
    # transactional guard keys by repo/PR and binds the entire ledger to the approval.
    require(preview["mode"] == MODE and len(preview["requests"]) == 1,
            "expected one manual review request")
    request = claim(ledger, preview, approval, 0)
    case = request["case"]
    receipt = classify(fixture, case)
    finish(ledger, case, receipt["status"])
    return {"mode": MODE, "synthetic": True, "source": preview["source"],
            "request_sha256": preview["request_sha256"],
            "provider_body_sha256": preview["provider_body_sha256"],
            "response_status": receipt["status"],
            "finding_count": None if receipt["findings"] is None else len(receipt["findings"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("selection", type=Path)
    parser.add_argument("checkout", type=Path)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--approval")
    parser.add_argument("--ledger", type=Path)
    parser.add_argument("--fake-response", type=Path)
    args = parser.parse_args()
    try:
        provided = sum(x is not None for x in (args.approval, args.ledger, args.fake_response))
        require(provided in (0, 3), "simulation requires approval, ledger and fake response")
        preview = prepare(read_json(args.selection), args.checkout, args.expected_head)
        if provided:
            fake = read_json(args.fake_response)
            require(fake is None or isinstance(fake, str), "expected a JSON string or null")
            require(fake is None or len(fake.encode("utf-8")) <= MAX_RESPONSE,
                    "fake response exceeds byte cap")
            result = run_fake(preview, args.approval, args.ledger, fake)
        else:
            result = {
                key: value for key, value in preview.items() if key != "requests"
            } | {"approval_sha256": digest(preview),
                 "reservation_microusd": preview["requests"][0]["reserve_microusd"]}
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, RecursionError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        reason = (str(exc) if isinstance(exc, PilotError)
                  else "invalid input or unavailable source/ledger")
        print(f"manual review refused: {reason}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
