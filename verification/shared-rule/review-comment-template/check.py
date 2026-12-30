"""Offline policy/registry check, not a runtime validator of reviewer comments."""

import copy
import hashlib
import json
import re
from itertools import product
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
RULE = ROOT / "catalog/rules/core/verification.md"
REGISTRY = ROOT / "catalog/agents.yaml"
BEGIN = "Review comment template ("
END = "\n\n## Merge gate (fail closed)"
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}\Z")
MODEL = re.compile(r"[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?\Z")
DISPLAY_NAME = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9 ._-]{0,62}[A-Za-z0-9])?\Z")

# Independently transcribed literal expectations from the requested format.
EXPECTED_LEGEND = (
    "- 🔴 P0 — Critical",
    "- 🟠 P1 — High",
    "- 🟡 P2 — Medium",
    "- ⚪ P3 — Low",
)
EXPECTED_FIELDS = {
    "identity": ("- Reviewer:", "- Independence:"),
    "revision": ("- PR:", "| HEAD:", "| Base:"),
    "scope": ("- Risk:", "- Scope:"),
    "location": ("- Location:",),
    "evidence": ("- Trigger and evidence:", "- Evidence:"),
    "impact": ("- Impact:",),
    "action": ("- Action:",),
    "limits": ("- NOT RUN / NOT APPLICABLE:", "- Limitations:"),
    "verdict": ("- Verdict:", "- Merge HOLD / remaining gates:"),
}

# Independently transcribed agent-neutral policy statements.
EXPECTED_POLICY = {
    "reviewer-requirement": (
        "Every agent-managed PR MUST have an independent reviewer before a merge "
        "recommendation or merge, at the applicable risk level."
    ),
    "reviewer-not-author": "The reviewer must not be the patch author.",
    "designated-model": (
        "Use the reviewer model designated by the owner or governing policy for the "
        "creating agent, identified by its stable `agent:<slug>` attribution, in the "
        "Reviewer designations section generated from `catalog/agents.yaml`."
    ),
    "default-fallback": ("An agent not listed there uses the designated default reviewer model."),
    "fail-closed": (
        "If no reviewer model is designated for that agent, the designated model is "
        "unavailable, or independent review is unavailable, stop and report the "
        "blocker; never silently substitute a different model or self-review."
    ),
    "independence-definition": (
        "Independence means a separate reviewer run that did not author or edit the "
        "patch and has its own context the author cannot steer."
    ),
    "independence-self-inspect": (
        "The reviewer must inspect the full current patch, evidence and callers itself."
    ),
    "independence-designated-model": (
        "A separate invocation using the same model family as the author is permitted "
        "when the governing policy designates that model for the role; record the "
        "observed reviewer model ID."
    ),
    "independence-author-restatement": ("Author restatement or self-review never qualifies."),
    "screenshot-responsibility": (
        "The responsible agent and the independent reviewer MUST check the relevant paired evidence"
    ),
    "shared-format": ("The responsible agent and the independent reviewer use the same format."),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def flat(text):
    return " ".join(text.split())


def split_rule(text):
    require(text.count(BEGIN) == text.count(END) == 1, "section-boundary")
    start = text.index(BEGIN)
    stop = text.index(END)
    require(start < stop, "section-order")
    return text[:start], text[start:stop], text[stop:]


def registry_model(value):
    if value is None:
        return None
    if not isinstance(value, str) or not MODEL.fullmatch(value):
        raise ValueError("registry-reviewer-model")
    return value


def validate_registry(data):
    """Validate the catalog registry and return the normalized designation data."""
    require(
        isinstance(data, dict) and set(data) <= {"schema_version", "default", "agents"},
        "registry-schema",
    )
    require(
        "schema_version" in data
        and "agents" in data
        and type(data["schema_version"]) is int
        and data["schema_version"] == 1,
        "registry-version",
    )
    default_model = None
    if "default" in data:
        default = data["default"]
        require(
            isinstance(default, dict) and set(default) == {"reviewer_model"},
            "registry-default",
        )
        default_model = registry_model(default["reviewer_model"])
    require(isinstance(data["agents"], dict), "registry-agents")
    agents = {}
    for slug, entry in data["agents"].items():
        require(isinstance(slug, str) and SLUG.fullmatch(slug), "registry-slug")
        require(
            isinstance(entry, dict) and set(entry) == {"display_name", "reviewer_model"},
            "registry-agent-entry",
        )
        display_name = entry["display_name"]
        require(
            isinstance(display_name, str) and DISPLAY_NAME.fullmatch(display_name),
            "registry-display-name",
        )
        agents[slug] = {
            "display_name": display_name,
            "reviewer_model": registry_model(entry["reviewer_model"]),
        }
    return {"default_model": default_model, "agents": agents}


def designation_tokens(registry):
    tokens = {slug for slug in registry["agents"]}
    for entry in registry["agents"].values():
        tokens.add(entry["display_name"])
        if entry["reviewer_model"]:
            tokens.add(entry["reviewer_model"])
    if registry["default_model"]:
        tokens.add(registry["default_model"])
    return tokens


def verify_source(text, registry):
    before, section, after = split_rule(text)

    legend = tuple(re.findall(r"^- . P[0-3] — .+$", section, flags=re.MULTILINE))
    require(legend == EXPECTED_LEGEND, "severity-legend")
    require("EACH finding, beginning with its colored severity" in section, "each-icon")
    require("number multiple findings in severity order" in section, "numbered-findings")
    require(section.count("```markdown\n") == 1, "template-boundary")
    template = section.split("```markdown\n", 1)[1].split("\n```", 1)[0]
    require(
        "1. 🔴 P0 — <finding title> | <confirmed / unverified concern>" in template,
        "example-finding",
    )
    for reason, fields in EXPECTED_FIELDS.items():
        require(all(field in template for field in fields), reason)
    flat_section = flat(section)
    require(
        "None in reviewed scope" in template
        and "only when no findings were identified" in flat_section
        and "unexecuted checks passed" in flat_section,
        "no-findings",
    )
    require(
        "NOT RUN and NOT APPLICABLE separately" in flat_section,
        "unexecuted-separate",
    )
    require(
        "`unknown` if the model is not observed" in flat_section
        and "Author/self-review is not independent" in flat_section,
        "reviewer-identity",
    )
    require(
        "do not make every low-severity finding a blocker or approve unresolved material findings"
        in flat_section,
        "severity-not-authority",
    )
    require(
        "remaining CI, owner or infrastructure gates separate" in flat_section
        and "neither overall security PASS nor merge or deploy" in flat_section,
        "remaining-authority",
    )

    flat_before = flat(before)
    for reason, statement in EXPECTED_POLICY.items():
        target = flat_section if reason == "shared-format" else flat_before
        require(statement in target, reason)

    # The shared rule must stay agent-neutral: registered names and models live in
    # the registry and the generated designation section, never in this policy text.
    for token in designation_tokens(registry):
        pattern = r"(?<![A-Za-z0-9_.-])" + re.escape(token) + r"(?![A-Za-z0-9_.-])"
        require(not re.search(pattern, text), "agent-enumeration")


def model_finding(icon, priority, facts):
    # Model the text's bounded format property only, not real review validity.
    mapping = {"P0": "🔴", "P1": "🟠", "P2": "🟡", "P3": "⚪"}
    return bool(icon) and mapping.get(priority) == icon and all(facts)


def check_format():
    # Literal independent truth-table rows: icon order red/orange/yellow/white/green/blue/absent,
    # priority order P0/P1/P2/P3/absent. Four required detail fields have all 16 worlds;
    # only the last literal bitmask (1111) allows an otherwise matching pair.
    icons = ("🔴", "🟠", "🟡", "⚪", "🟢", "🔵", "")
    priorities = ("P0", "P1", "P2", "P3", "")
    oracle = ("10000", "01000", "00100", "00010", "00000", "00000", "00000")
    worlds = admissions = fp = fn = 0
    for i, j, details in product(range(7), range(5), range(16)):
        facts = tuple(bool(details & (1 << bit)) for bit in range(4))
        expected = oracle[i][j] == "1" and details == 15
        actual = model_finding(icons[i], priorities[j], facts)
        worlds += 1
        admissions += actual
        fp += actual and not expected
        fn += expected and not actual
    require((worlds, admissions, fp, fn) == (560, 4, 0, 0), "format-oracle")
    return {"worlds": worlds, "accepted": admissions, "FP": fp, "FN": fn}


def mutate_once(text, old, new):
    require(text.count(old) == 1, "mutation-target")
    return text.replace(old, new, 1)


def registry_controls(data):
    """Positive extensibility plus fail-closed schema controls over the registry."""
    controls = 0
    positive = copy.deepcopy(data)
    positive["agents"]["synthetic-reviewer"] = {
        "display_name": "Synthetic Reviewer",
        "reviewer_model": "synthetic-model",
    }
    registry = validate_registry(positive)
    require("synthetic-reviewer" in registry["agents"], "registry-extension")
    controls += 1

    negatives = (
        (
            lambda value: value["agents"]["deepseek"].pop("reviewer_model"),
            "registry-agent-entry",
        ),
        (
            lambda value: value["agents"]["deepseek"].update(reviewer_model="DeepSeek Flash"),
            "registry-reviewer-model",
        ),
        (
            lambda value: value["agents"].update({"Bad Slug": value["agents"].pop("deepseek")}),
            "registry-slug",
        ),
        (lambda value: value.update(extra=True), "registry-schema"),
        (
            lambda value: value["agents"]["mana"].update(display_name="Mana [synthetic](x)"),
            "registry-display-name",
        ),
        (
            lambda value: value["agents"]["mana"].update(author_models=["synthetic-model"]),
            "registry-agent-entry",
        ),
        (lambda value: value["default"].update(extra=True), "registry-default"),
    )
    for mutate, reason in negatives:
        candidate = copy.deepcopy(data)
        mutate(candidate)
        try:
            validate_registry(candidate)
        except ValueError as exc:
            require(str(exc) == reason, f"unexpected registry control result: {exc}")
            controls += 1
        else:
            raise ValueError(f"invalid registry admitted: {reason}")
    return controls


def main():
    # Git checkout newline conversion is not a policy change; canonicalize only CRLF.
    text = RULE.read_bytes().replace(b"\r\n", b"\n").decode("utf-8", errors="strict")
    registry_text = REGISTRY.read_bytes().replace(b"\r\n", b"\n").decode("utf-8", errors="strict")
    registry = validate_registry(yaml.safe_load(registry_text))
    verify_source(text, registry)
    controls = registry_controls(yaml.safe_load(registry_text))
    # Each control changes actual candidate policy text, reuses the same checker, and
    # requires the intended refusal (an unrelated parse error is not a kill).
    mutants = (
        ("severity-legend", "- 🟠 P1 — High", "- P1 — High"),
        ("severity-legend", "- 🟡 P2 — Medium", "- 🟠 P2 — Medium"),
        ("severity-legend", "- ⚪ P3 — Low", "- 🟢 P3 — Low"),
        ("severity-legend", "- ⚪ P3 — Low", "- 🔵 P3 — Low"),
        ("each-icon", "EACH finding, beginning", "first finding, beginning"),
        ("numbered-findings", "number multiple findings in severity order", "list findings"),
        ("example-finding", "1. 🔴 P0 —", "1. P0 —"),
        ("location", "   - Location:", "   - Reference:"),
        ("evidence", "   - Trigger and evidence:", "   - Note:"),
        ("impact", "   - Impact:", "   - Note:"),
        ("action", "   - Action:", "   - Note:"),
        ("no-findings", "only when no findings were identified", "when checks were not run"),
        ("unexecuted-separate", "NOT RUN and NOT APPLICABLE separately", "NOT RUN as PASS"),
        (
            "reviewer-identity",
            "Author/self-review is not independent",
            "Author review is independent",
        ),
        (
            "severity-not-authority",
            "do not make every low-severity finding a",
            "make every low finding a",
        ),
        (
            "remaining-authority",
            "neither overall security PASS nor merge or deploy",
            "overall security PASS and merge or deploy",
        ),
        (
            "reviewer-requirement",
            "Every agent-managed PR MUST have an independent reviewer",
            "Every agent-managed PR MAY have an independent reviewer",
        ),
        (
            "reviewer-not-author",
            "The reviewer must not",
            "The reviewer may be",
        ),
        (
            "designated-model",
            "`agent:<slug>` attribution",
            "`agent:<name>` attribution",
        ),
        (
            "default-fallback",
            "An agent not listed there uses the designated",
            "An agent not listed there has no designated",
        ),
        (
            "fail-closed",
            "never silently substitute a different model or",
            "may silently substitute a different model or",
        ),
        (
            "independence-definition",
            "Independence means a separate reviewer run that did not author or edit the",
            "Independence means a separate reviewer run that may have authored or edited the",
        ),
        (
            "independence-self-inspect",
            "inspect the full current patch, evidence and callers itself.",
            "rely on the author's summary of the patch.",
        ),
        (
            "independence-designated-model",
            "invocation using the same model family as the author is permitted",
            "invocation using the same model family as the author is prohibited",
        ),
        (
            "independence-author-restatement",
            "Author restatement or self-review never qualifies.",
            "Author restatement or self-review qualifies.",
        ),
        (
            "screenshot-responsibility",
            "The responsible agent and the independent\n  reviewer MUST check",
            "The creating agent alone MUST check",
        ),
        (
            "shared-format",
            "use the same format.",
            "use a different format.",
        ),
        (
            "agent-enumeration",
            "## Merge gate (fail closed)",
            "## Merge gate (fail closed)\n\nMana owns this gate.",
        ),
        (
            "agent-enumeration",
            "## Merge gate (fail closed)",
            "## Merge gate (fail closed)\n\n`gpt-6.2-astra` owns this gate.",
        ),
    )
    killed = []
    for reason, old, new in mutants:
        try:
            verify_source(mutate_once(text, old, new), registry)
        except ValueError as exc:
            require(str(exc) == reason, f"unexpected control result: {exc}")
            killed.append(reason)
        else:
            raise ValueError(f"surviving source mutation: {reason}")
    print(
        json.dumps(
            {
                "agent_registry_sha256": hashlib.sha256(registry_text.encode("utf-8")).hexdigest(),
                "candidate_rule_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "format_model": check_format(),
                "policy_controls_passed": len(killed),
                "policy_mutants_killed": killed,
                "registered_agents": sorted(registry["agents"]),
                "registry_controls_passed": controls,
                "limit": "policy source, registry data and bounded comment format only; "
                "no live review or authority",
            },
            ensure_ascii=True,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
