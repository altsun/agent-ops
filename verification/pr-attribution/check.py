"""Independent bounded oracle for the declarative PR label rule."""
from itertools import combinations, product
from pathlib import Path

if not __debug__:
    raise RuntimeError("Run PR attribution verification without Python optimization")

HERE = Path(__file__).resolve().parent
SOURCE = (HERE / "policy.py").read_bytes().replace(b"\r\n", b"\n")
ROOT = HERE.parents[1]


def load(source):
    env = {"__name__": "offline_pr_attribution"}
    exec(compile(source, "<offline PR attribution>", "exec"), env)
    return env


# Frozen known answers; neither the production regex nor the normalization
# helper is used to generate expected values.
SLUG_CASES = [
    (None, False, None), (None, True, None), ("", True, None),
    (" Mana ", True, "mana"), ("GPT-6.2-Astra", True, "gpt-6.2-astra"),
    ("chatgpt-dot", True, "chatgpt-dot"), ("a", True, "a"),
    ("X_Y.Z", True, "x_y.z"), ("a" * 32, True, "a" * 32),
    ("a" * 33, True, None), ("-a", True, None), ("a.", True, None),
    ("a b", True, None), ("a/b", True, None), ("a:b", True, None),
    ("a\tb", True, None), ("a\n", True, None), ("mã", True, None),
    ("synthetic-private-id", False, None), ("public-looking", "yes", None),
    (42, True, None), ("UNKNOWN", True, "unknown"),
]


def observation(agent, model, harness):
    return {"agent": agent, "model": model, "harness": harness}


def tagged(value, public=True):
    return value, public


# Independently literal creator records and exact target label sets. The
# creator role is provided, never inferred from other participants.
MANA = observation(tagged(" Mana "), tagged("GPT-6.2-Astra"), tagged("ChatGPT-Dot"))
REVIEWER = observation(tagged("reviewer"), tagged("gpt-6.3-astra"), tagged("codex"))
PRIVATE = observation(tagged("private-account", False),
                      tagged("private-model", False), tagged("private-harness", False))
UNKNOWN = observation(tagged("unknown"), tagged("vendor/path"), tagged(None, False))
UNNAMED = observation(tagged(None, False), tagged("GPT-6.2-Astra"), tagged("chatgpt-dot"))
MANA_EXPECTED = frozenset({"agent-authored", "agent:mana", "model:gpt-6.2-astra",
                          "harness:chatgpt-dot"})
OTHER_EXPECTED = frozenset({"agent-authored", "agent:reviewer", "model:gpt-6.3-astra",
                           "harness:codex"})
UNKNOWN_EXPECTED = frozenset({"agent-authored", "model:unknown", "harness:unknown"})
UNNAMED_EXPECTED = frozenset({"agent-authored", "model:gpt-6.2-astra",
                             "harness:chatgpt-dot"})
CREATOR_CASES = [
    ([("primary-creator", MANA)], MANA_EXPECTED),
    ([("primary-creator", MANA), ("reviewer", REVIEWER)], MANA_EXPECTED),
    ([("reviewer", REVIEWER), ("later-contributor", PRIVATE),
      ("primary-creator", MANA)], MANA_EXPECTED),
    ([("primary-creator", REVIEWER), ("reviewer", MANA)], OTHER_EXPECTED),
    ([("primary-creator", UNNAMED)], UNNAMED_EXPECTED),
    ([("primary-creator", UNKNOWN)], UNKNOWN_EXPECTED),
    ([("primary-creator", PRIVATE)], UNKNOWN_EXPECTED),
    ([], UNKNOWN_EXPECTED),
    ([("reviewer", REVIEWER), ("later-contributor", MANA)], UNKNOWN_EXPECTED),
    ([("primary-creator", MANA), ("primary-creator", REVIEWER)], UNKNOWN_EXPECTED),
    ([("primary-creator", MANA), ("primary-creator", MANA)], UNKNOWN_EXPECTED),
]
UNRELATED = ["documentation", "bug", "modeling:layout", "agent-tools"]
EXEMPT = ["human", "dependabot", "external-contributor", "historical-agent"]
CONFLICTS = [
    "Agent-Authored", "agent-authored:extra", "MODEL:unknown",
    "model", "model:bad/model", "agent:unknown", "harness:bad harness",
    " model :unknown", "model:unrelated-model", "harness:unrelated-harness",
]


def subsets(items):
    for count in range(len(items) + 1):
        yield from combinations(sorted(items), count)


def verify(policy):
    slug, required, assess = (policy[k] for k in ("public_slug", "required_labels", "assess"))
    for value, observed, expected in SLUG_CASES:
        assert slug(value, observed) == expected, "literal public-slug known answer"
    census = {"admit": 0, "pass": 0, "hold": 0, "exempt": 0, "conflict": 0}
    for observations, expected in CREATOR_CASES:
        assert required("new-agent-pr", observations) == expected, "creator labels"
        # Mathematical set difference: enumerate all possible existing
        # subsets and supplied definition subsets independently. All valid
        # existing states include unrelated labels; they cannot enter the
        # returned add-only plan.
        for present, definitions in product(subsets(expected), subsets(expected)):
            remaining = expected.difference(present)
            current = UNRELATED + list(present)
            for complete, permitted in product([False, True], repeat=2):
                if not complete:
                    want = ("HOLD", "snapshot-incomplete", ())
                elif not remaining:
                    want = ("PASS", "present", ())
                elif not permitted:
                    want = ("HOLD", "write-unavailable", ())
                elif remaining.difference(definitions):
                    want = ("HOLD", "definition-unavailable", ())
                else:
                    want = ("APPLY", "missing-only", tuple(sorted(remaining)))
                actual = assess("new-agent-pr", observations, current, definitions,
                                complete, permitted)
                assert actual == want, "subset/accountable-write oracle"
                assert set(actual[2]).isdisjoint(current), "no existing/unrelated labels added"
                if actual[0] == "APPLY":
                    census["admit"] += 1
                    # Simulated re-observation: only complete actual result
                    # can pass. A partial write cannot become PASS.
                    assert assess("new-agent-pr", observations, current + list(actual[2]),
                                  definitions, True, False) == ("PASS", "present", ())
                    if len(actual[2]) > 1:
                        partial = current + list(actual[2][:-1])
                        assert assess("new-agent-pr", observations, partial,
                                      definitions, True, False)[0] == "HOLD"
                else:
                    census[actual[0].lower()] += 1
        # Existing reserved malformed names, case variants, duplicates
        # and extra/conflicting dimensions cannot be silently adopted.
        for conflict in CONFLICTS + [next(iter(sorted(expected)))]:
            current = UNRELATED + sorted(expected) + [conflict]
            assert assess("new-agent-pr", observations, current, expected, True, True) == (
                "HOLD", "reserved-conflict", ())
            census["conflict"] += 1
        # Case-variant definition is not canonical; no creation/rename plan.
        current = UNRELATED + sorted(expected - {"agent-authored"})
        assert assess("new-agent-pr", observations, current, ["Agent-Authored"], True, True) == (
            "HOLD", "definition-unavailable", ())
        census["hold"] += 1
        for scope, complete, permitted in product(EXEMPT, [False, True], [False, True]):
            assert not required(scope, observations), "no historical/non-agent attribution"
            assert assess(scope, observations, UNRELATED + ["model:bad/model"], [], complete,
                          permitted) == ("EXEMPT", "outside-scope", ())
            census["exempt"] += 1
        assert assess("unknown", observations, UNRELATED, [], True, True) == (
            "HOLD", "scope-unknown", ())
        census["hold"] += 1
    assert all(census.values()), "non-vacuity: all decision classes reached"
    return census


counts = verify(load(SOURCE))
# Source mutants target the actual reference contract, not the oracle.
MUTANTS = [
    ('if observed_public is not True or not isinstance(value, str):',
     'if not isinstance(value, str):'),
    ('normalized = value.strip(" ").lower()', 'normalized = value.strip(" ").lower()[:32]'),
    ('creator = creators[0] if len(creators) == 1 else {}',
     'creator = creators[0] if creators else {}'),
    ('for role, record in observations if role == "primary-creator"',
     'for role, record in observations'),
    ('if name and name != "unknown":', 'if name:'),
    ('if scope != "new-agent-pr":', 'if False:'),
    ('if scope in {"human", "dependabot", "external-contributor", "historical-agent"}:',
     'if True:'),
    ('if complete_snapshot is not True:', 'if False:'),
    ('if len(current) != len(set(current)) or set(current) - expected:',
     'if set(current) - expected:'),
    ('family = label.strip().lower().split(":", 1)[0].strip()',
     'family = label.strip().split(":", 1)[0].strip()'),
    ('if may_apply is not True:', 'if False:'),
    ('if not set(missing) <= set(definitions):', 'if False:'),
    ('missing = tuple(sorted(expected - set(current)))',
     'missing = tuple(sorted(expected))'),
]
killed = 0
for old, replacement in MUTANTS:
    old_bytes, replacement_bytes = old.encode(), replacement.encode()
    assert SOURCE.count(old_bytes) == 1, "unique source mutation"
    mutated = SOURCE.replace(old_bytes, replacement_bytes)
    assert mutated != SOURCE
    for mode in ("LF", "CRLF"):
        executed = mutated if mode == "LF" else mutated.replace(b"\n", b"\r\n")
        assert executed.replace(b"\r\n", b"\n") == mutated
        if mode == "CRLF":
            assert executed != mutated and b"\r\n" in executed
            assert b"\n" not in executed.replace(b"\r\n", b"")
        else:
            assert b"\r" not in executed and b"\n" in executed
        try:
            verify(load(executed))
        except AssertionError:
            killed += 1
        else:
            raise AssertionError(f"surviving mutant {old!r} ({mode})")
assert killed == len(MUTANTS) * 2

# Static delivery binding: check policy and skill include their declared
# integration anchors. This does not parse natural-language semantics.
rule = (ROOT / "catalog/rules/core/git.md").read_text(encoding="utf-8")
skill = (ROOT / "catalog/skills/github-pr-workflow/SKILL.md").read_text(encoding="utf-8")
for anchor in ("agent-authored", "agent:<stable-public-slug>", "model:unknown",
               "harness:unknown", "primary", "1-32 ASCII", "HOLD", "verification/pr-attribution"):
    assert anchor in rule, "missing rule anchor: " + anchor
for anchor in ("agent/model/harness", "original primary creator", "re-read the actual labels"):
    assert anchor in skill, "missing skill anchor: " + anchor

print("PASS agent PR attribution:", len(SLUG_CASES), "slug known answers,",
      len(CREATOR_CASES), "creator cases;", counts, ";", killed, "actual LF/CRLF mutants rejected")
