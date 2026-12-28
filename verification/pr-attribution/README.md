# Agent-created PR attribution: bounded offline contract

Risk **L3**: public metadata can misattribute work or expose sensitive IDs;
a missing label may be mistaken for a completed attribution obligation.
This change introduces a rule and a pure offline reference/checker, not PR
telemetry, GitHub automation, billing/model discovery, permissions, a security
gate replacement, or a runtime integration. The authoritative guidance is the
[core Git rule](../../catalog/rules/core/git.md), surfaced by the existing
[PR workflow skill](../../catalog/skills/github-pr-workflow/SKILL.md).

## Contract

The creating agent records label evidence only for PRs created under the
adopted rule. A known exempt human, Dependabot, external or historical PR
is not labelled; unknown applicability is HOLD. For a known agent-created
PR, use the unique observed primary creator record, ignoring reviewers,
later contributors and other authors. If zero or multiple primary creator
records are present, omit agent and emit model/harness unknown. Public
observation is a required explicit input, not something inferred from a
string shape, UI brand, reviewer, branch name or account. No raw secret,
account/session/device ID or personal path is included in a label or PR body.

The reference's accepted slug language starts/ends with a lowercase ASCII
alphanumeric character, permits period/underscore/hyphen only internally,
length 1-32 after ASCII-space trim/lowercase. It rejects invalid forms rather
than shortening or guessing; unknown model/harness remains exactly one
explicit unknown label. When public observed model spelling changes by
normalization, preserve the safe exact public spelling in PR body context.
A label is a mutable declaration, not an attestation of identity, model,
billing, security or review.

Let E be the exact required marker/dimension set obtained from the creator.
For complete current snapshot L, reserved-family entries R include the
case-insensitive trimmed marker or prefix before colon (including bare family
names). R must have no duplicate entries and be a subset of E. Unrelated
labels are untouched. Assess missing set E minus R:

| Precondition | Decision |
| --- | --- |
| Known exempt scope | EXEMPT, no write plan |
| Uncertain applicability, incomplete snapshot or reserved conflict | HOLD, no write plan |
| All exact required labels present | PASS for label presence in this snapshot only |
| Missing labels with unavailable permission or exact definitions | HOLD, no write plan |
| Missing labels with complete/nonconflicting snapshot, permission and definitions | APPLY only the missing exact labels (not a write receipt) |

Actual GitHub use must re-read current labels after an authorized action.
A partial/ambiguous write cannot count as a complete application. Do not
silently replace/remove conflicts or create definitions without approval.
If a named exception applies, record it as such, not a PASS. The reference
deliberately does not automatically resolve or accept exceptions.

## Method, rerun and results

From the repository root, using existing Python:

```sh
python -B verification/pr-attribution/check.py
python -m pytest -q tests/test_pr_attribution_verification.py tests/test_catalog.py
ruff check tests/test_pr_attribution_verification.py
```

The first command has no third-party packages, GitHub API, network, local
credentials or production inputs. It refuses Python optimization.
The existing ordinary pytest lane invokes the independent checker without
a new workflow. The verifier evaluates actual source `policy.py` as a pure
reference model, not an implementation that operates on GitHub.

Independent, literal expected values: 22 known-answer slug inputs (including
unknown, boundary length, nonpublic, invalid characters/case), 11 primary
creator records (including no/multiple creators, duplicate ambiguity,
optional unnamed agent, reviewer/later contributor and private records).
The oracle enumerates every subset of the literal expected labels present
and every subset of definitions available, and all combinations of complete
snapshot and allowed write. It computes the expected missing set independently,
not from the reference normalization or reserved-family detector. It includes
unrelated-label preservation, partial vs completed re-observation, canonical
definition case mismatch, case variants, malformed reserved names, duplicate
and conflicting labels, known exempt scopes and unknown applicability.

Observed bounded decisions: **6,207** checks (including 11 unknown-scope controls)
(393 APPLY; 240 PASS; 5,277 HOLD for unavailable/unknown/other preconditions;
121 reserved-conflict HOLD; 176 EXEMPT), in addition to normalization/creator
known answers and re-observation checks. All outcome classes reachable.
13 unique real reference mutations, each executed in both actual LF and CRLF
byte forms, are rejected (26 executions). Mutants include observability
admission, truncation, ambiguous creator, reviewer confusion, optional name,
scope/exemption, incomplete snapshot, duplicated/case-conflicting label,
write permission, definition availability and adding existing labels.
Static rule/skill anchor checks establish delivery wiring only, not a complete
formal parse of prose.

Native Windows Python 3.12.0 and existing WSL Ubuntu-22.04 Python 3.10.12
run the finite reference checker; the latter is a portability witness, not
the project's supported Python runtime. Ubuntu WSL's other installation
could not start because its disk path was missing; no repair or installation.
The optimized execution is rejected, not counted as a valid test run.
Existing pinned Windows pytest 9.2.0: **29 passed, 2 skipped** for the
combined new verifier and catalog suite; the two existing symlink cases
were confirmed skipped because this Windows account cannot create symlinks.
Ruff 0.17.8 passed the new pytest entrypoint.
Full hosted ordinary CI and exact independent reviewer verdict are still
required. No actual provider-label write or hosted permission/atomicity
claim follows from this synthetic model; read/write verification and explicit
approval remain necessary for each live operation.

## Suggested repository seed definitions (manual, separate approved operation)

| Label | Description |
| --- | --- |
| `agent-authored` | PR created by an agent; declared attribution |
| `agent:mana` | Primary creating agent declared as Mana |
| `model:unknown` | Exact public creating model ID not established |
| `harness:chatgpt-dot` | Primary creating harness declared as ChatGPT Dot |
| `harness:unknown` | Public creating harness not established |

Use a distinguishable neutral color for unknown and one color per dimension
if desired. Seed only necessary missing definitions after approval; verify
existing names/descriptions, do not alter unrelated labels or create a
specific model label from a reviewer/model preference. A specific
`model:<observed-normalized-id>` is created only when actually observed,
safe/public and creation is authorized. No cross-product labels, historical
relabeling or blanket consumer rollout follows from this reference.
