"""Bounded verification of admissibility and one-attempt durable replay."""

import importlib
import itertools
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
m = importlib.import_module("run_deepseek_review_manual")
HEAD = "a" * 40
OTHER = "b" * 40
CAPS = ("altsun/agent-ops", "altsun/private-example", None)
ENDINGS = (None, "failed", "invalid", "truncated", "complete")


def check_source(candidate):
    checked = 0
    for repo, private, state, kind, pinned, confirmed in itertools.product(
        CAPS, (True, False, 0, None), ("open", "closed", "draft"), ("behavior", "dependency-only"),
        (HEAD, OTHER, "bad"), (HEAD, OTHER, "bad"),
    ):
        accepted = (
            repo == CAPS[0] and private is False and state in {"open", "closed"}
            and kind == "behavior" and pinned in {HEAD, OTHER} and pinned == confirmed
        )
        if candidate(repo, private, state, kind, pinned, confirmed) != accepted:
            raise AssertionError("source admission differed from bounded spec")
        checked += 1
    return checked


def check_replay(claim):
    checked = 0
    with TemporaryDirectory() as tmp:
        case = {"repo": CAPS[0], "pr": 900001, "head_sha": HEAD}
        preview = {"mode": m.MODE, "ceiling_microusd": 2,
                   "requests": [{"case": case, "reserve_microusd": 1}]}
        approved = m.digest(preview)
        scenarios = itertools.product(ENDINGS, (False, True), (False, True))
        for ending, good_before, good_after in scenarios:
            ledger = Path(tmp) / f"{ending}-{good_before}-{good_after}.sqlite3"
            held = False
            for phase, exact in enumerate((good_before, good_after)):
                try:
                    claim(ledger, preview, approved if exact else "wrong", 0)
                except m.PilotError:
                    seen = False
                else:
                    seen = True
                if seen != (exact and not held):
                    raise AssertionError("durable reservation differed from bounded spec")
                held |= seen
                if phase == 0 and seen and ending is not None:
                    m.finish(ledger, case, ending)
                checked += 1
    return checked


def main():
    source, replay = check_source(m.source_allowed), check_replay(m.claim)
    bad = (
        (check_source, lambda r, p, s, k, h, c: m.source_allowed(r, False, s, k, h, c)),
        (check_source, lambda r, p, s, k, h, c: m.source_allowed(r, p, s, k, h, h)),
        (check_source, lambda r, p, s, k, h, c: m.source_allowed(CAPS[0], p, s, k, h, c)),
        (check_replay, lambda path, p, a, i: m.claim(path, p, m.digest(p), i)),
        (check_replay, lambda path, p, a, i: m.claim(Path(str(path) + "-reset"), p, a, i)
         if Path(str(path)).exists() else m.claim(path, p, a, i)),
    )
    for check, mutant in bad:
        try:
            check(mutant)
        except AssertionError:
            continue
        raise SystemExit("negative control survived")
    print(f"PASS: {source} source combinations, {replay} claim transitions, {len(bad)} mutants")


if __name__ == "__main__":
    main()
