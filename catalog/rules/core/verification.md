# Risk-based verification policy

- MUST classify every change before implementation using the highest credible
  risk, state the intended behavior, acceptance criteria and relevant invariants,
  and raise the level when uncertainty or the blast radius warrants it.
- MUST assess all relevant verification methods for every PR. Execute the
  methods required by its risk and scope, not every method on every commit.
  Project-specific requirements may strengthen this policy, never silently
  weaken it. Record why any method is not applicable or could not be run.

## Verification levels (cumulative)

- **L1 - Low:** documentation, formatting, non-behavioral edits. Check syntax,
  consistency, lint or build as applicable; verify that behavior is unchanged
  when claiming a non-behavioral change.
- **L2 - Moderate:** ordinary features, refactors and dependency updates. Add
  or update unit and relevant integration tests, boundary/error cases, and
  positive and negative controls for material verification claims. Reproduce
  and regression-test every fixed defect where feasible; explain any blocker.
- **L3 - High:** authentication, authorization, migrations, concurrency, retry,
  financial calculations and other important invariants. Add formal verification
  of applicable invariants, an independent oracle, targeted mutation/negative
  controls and integration tests at the relevant real interface using isolated
  synthetic data. Assess security, performance and end-to-end coverage.
- **L4 - Critical:** credible data loss, severe security impact, financial
  transactions or critical infrastructure. Add fault injection, stress tests,
  recovery/rollback and failure-mode verification, and independent review as
  applicable. Require evidence from representative isolated environments.

## Evidence and controls

- Positive controls MUST show that a known-valid case is accepted; negative
  controls MUST show that a known-invalid case is rejected for the intended
  reason. These names refer to validity of the case (known-valid / expected
  PASS; known-invalid / expected FAIL), not whether a defect detector emits a
  positive signal. A negative-control test itself passes when the verifier
  detects the intended defect. A crash, unrelated failure or skipped check is
  not a successful control.
- An independent oracle MUST derive expected results independently of the
  implementation under test: for example, from a mathematical formula, a
  separately derived reference algorithm, or independently validated known-answer
  cases. Changing languages, wrappers or tools alone does not establish
  independence. Do not copy the implementation's decision logic or derive expected
  results from its output. Document the oracle's derivation, shared assumptions
  and common sources of error. Mutation testing MUST target the relevant
  behavior and report surviving mutants.
- Assess formal verification for every PR. For formalizable high-risk invariants,
  provide a precise specification, assumptions, proof/model-checking method,
  result, bounds, and counterexamples or negative controls as appropriate.
  Distinguish a proof of a model from verification of the actual implementation;
  unit tests, green CI, mocks and finite sampling alone are not formal proof.
- For applicable formal claims, MUST assess non-vacuity: demonstrate that the
  assumptions are satisfiable and relevant states, guards or antecedents are
  reachable under the same assumptions and bounds as the proof. Check that
  meaningful behavior is possible, including relevant failure/boundary paths.
  An unreachable antecedent or contradictory assumptions do not establish the
  intended safety property. Record witnesses, limitations and any justified
  non-applicability. A witness establishes reachability, not the full invariant.
- Controls and independent oracles validate verification evidence; they do not
  replace formal proof. A mutation that exercises the intended counterexample
  can serve as a negative control and mutation test without a duplicate run.
  For a retry cap of three (excluding the initial attempt), for example, prove
  the bound on reachable states, witness a failure at the cap, accept a correct
  model, reject a model allowing a fourth retry, and compare the all-failure
  case against an independent min(failure count, 3) formula. Keep regression
  tests for actual defects distinct from this synthetic model's scope.
- Run affected targeted checks before each commit when feasible. At PR level,
  record the risk level and rationale, invariant-to-check mapping, exact tested
  revision (final HEAD for merge readiness), commands, exit codes, results,
  pass/fail/skip counts where available, reproducible artifact paths, and limits.
  Distinguish PASS, FAIL, NOT RUN, and NOT APPLICABLE with reasons. Keep tests,
  specifications, fixtures and reusable verifiers in version control.
- Re-run affected checks after code, dependency or configuration changes.
  Do not reuse stale evidence as proof of the current HEAD. If rebasing or
  merging changes the tested content or relevant assumptions, reassess and rerun.
- Prefer offline, isolated and reproducible tests with synthetic data. Reuse
  existing verifiers and targeted suites; avoid unnecessary CI runs. Do not
  use production data, secrets, paid APIs, or trigger deployments without
  explicit authorization. This policy grants no new execution or write rights.

## Visible UI changes and screenshot evidence

- Every PR with a visible UI change MUST include a paired BEFORE and AFTER
  screenshot for each representative affected scenario. BEFORE is captured
  from the actual current reviewed base revision; AFTER from the final PR
  HEAD. Show the visible difference, using the same representative viewport,
  browser, theme, synthetic application state and locale where applicable.
  Record both full revision SHAs, scenario, browser and viewport, and the
  theme, state and locale needed to interpret or reproduce the comparison.
  Attach the pair in the PR or link to immutable, reviewable evidence.
  A changed HEAD, base or relevant capture assumption requires reassessment;
  do not present stale or mismatched captures as current evidence.
- Use isolated synthetic data only. Never expose real or private user data,
  private screenshots, credentials or secrets in visual evidence. Do not use
  paid APIs, access production or trigger a live deployment to collect it.
  This requirement grants no new execution, capture or disclosure rights.
- The only screenshot exception for a UI change is a purely non-visible
  accessibility change. Record an explicit justification that no visual
  behavior changes and provide actual scoped accessibility/behavior tests.
  A mixed patch with any visible change still needs BEFORE and AFTER pairs;
  an accessibility label alone is not an exception. A change with no UI
  impact may be recorded as not applicable with a reason.
- When classification is unclear, capture is unavailable, required evidence
  is incomplete or no exception applies, keep merge on HOLD; request an
  explicit owner exception where permitted by the governing policy. Record
  its scope and rationale; never report missing evidence as PASS or override
  mandatory protections, privacy, cost or production constraints.
- Screenshot evidence supplements, never replaces, applicable tests, formal
  verification or independent review. The responsible agent and the independent
  reviewer MUST check the relevant paired evidence or documented non-visible
  accessibility exception, exact revisions, conditions, visible change and
  limitations before recommending merge.

## Verification evidence reuse and deduplication

- Verification methods are complementary and may overlap across scope, purpose,
  technique, controls and execution environment. Do not require a separate test
  or execution merely because the same evidence has multiple valid labels.
- Map invariants and required verification methods to evidence identifiers.
  Reuse a current artifact for multiple requirements only when its assertions,
  scope, environment and results adequately support each requirement. For example,
  an integration test reproducing a fixed defect can also be a regression test.
- Reuse existing tests, fixtures, specifications, models and independent oracles
  where appropriate. Deduplicate equivalent checks and unnecessary runs; preserve
  distinct boundary cases, failure modes and required environments. Report unique
  evidence and executions separately from the number of requirements covered.
- Multiple labels, copies, reports or reruns of the same underlying evidence do
  not establish independent corroboration. Preserve genuinely independent
  methods and oracles where required, and document shared assumptions or common
  sources of error. Different test files alone do not establish independence.
- Reuse MUST NOT lower the required risk level, substitute insufficient or stale
  evidence, hide failed or skipped checks, or weaken the fail-closed merge gate.
  When a gap remains, add the smallest additional verification that closes it.

## Independent reviewer

- Every agent-managed PR MUST have an independent reviewer before a merge
  recommendation or merge, at the applicable risk level. The reviewer must not
  be the patch author. Use the reviewer model designated by the owner or
  governing policy for the creating agent, identified by its stable
  `agent:<slug>` attribution, in the Reviewer designations section generated
  from `catalog/agents.yaml`. An agent not listed there uses the designated
  default reviewer model. If no reviewer model is designated for that agent,
  the designated model is unavailable, or independent review is unavailable,
  stop and report the blocker; never silently substitute a different model or
  self-review. An exception requires explicit owner approval where the
  governing policy permits it.
- Independence means a separate reviewer run that did not author or edit the
  patch and has its own context the author cannot steer. The reviewer must
  inspect the full current patch, evidence and callers itself. A separate
  invocation using the same model family as the author is permitted when the
  governing policy designates that model for the role; record the observed
  reviewer model ID. Author restatement or self-review never qualifies.
- Verify the full current PR HEAD SHA, base SHA, changed paths and relevant
  callers, dependencies and assumptions before reviewing. Map the risk level,
  affected invariants and source scope to versioned evidence. Check applicable
  formal specifications/proofs, independent oracles, non-vacuity, positive and
  negative controls, mutations and integration checks under this policy; do not
  confuse model evidence with proof of implementation behavior.
- Review existing evidence first. Reuse adequate current artifacts, including
  prior scoped proof whose source identity and assumptions are unchanged.
  Reassess changed scope or assumptions and require the smallest additional
  evidence that closes a gap. Do not request duplicate review or rerun an
  equivalent check merely to collect another label. A different HEAD requires
  a fresh independent review of that exact HEAD; a changed base or relevant
  assumption requires reassessment even if the HEAD has not changed.
- Record concrete findings by severity with file/location, trigger and impact;
  distinguish confirmed defects from unverified concerns. State scope,
  assumptions, exclusions, evidence results, and any NOT RUN or NOT APPLICABLE
  checks with reasons. Do not present scoped approval as an overall security
  PASS or infer production behavior from synthetic evidence.
- Give every finding an explicit disposition under the non-blocking findings
  policy below: resolved in this PR (`fixed`), tracked by a linked follow-up
  issue or PR (`follow_up`), or closed as `rejected`, `invalid` or `duplicate`
  with a rationale (and a duplicate target for `duplicate`). A blocking
  finding is not made non-blocking by choosing a follow-up disposition.
- The independent reviewer MUST record an exact-HEAD comment on the PR when
  authorized, with an explicit APPROVE or BLOCK verdict. If the comment cannot
  be posted, the required review is incomplete; report the blocker. APPROVE is
  scoped to reviewed evidence and is not merge or deploy authorization. Missing
  required review or checks, stale evidence, or unresolved material findings
  keep merge on HOLD. Independent review never replaces required CI, scanners,
  protections or owner authority, and grants no new execution or write rights.
- When the repository enables the Agent Ops merge-gate findings policy, the
  structured exact-HEAD attestation MUST include a `findings` array (possibly
  empty). Each finding uses the bounded schema in
  `merge-gate/schemas/review-attestation.v1.schema.json`; follow-up references
  point to real GitHub issues or PRs that carry the linked follow-up marker
  described in `merge-gate/README.md`. Missing, malformed or stale tracking
  evidence fails closed at the gate.

Review comment template (English; use exact values; omit nothing required by
scope). The responsible agent and the independent reviewer use the same format.
Identify the actual reviewer and observed model ID; write `unknown` if the
model is not observed. Author/self-review is not independent review and cannot
satisfy the independent reviewer requirement above.

Use one numbered item for EACH finding, beginning with its colored severity
circle and explicit priority before the finding title. Use these pairs
consistently (the text label remains meaningful without color):

- 🔴 P0 — Critical
- 🟠 P1 — High
- 🟡 P2 — Medium
- ⚪ P3 — Low

Severity communicates impact, not review authority. Distinguish confirmed
defects from unverified concerns; do not make every low-severity finding a
blocker or approve unresolved material findings. Use `None in reviewed scope`
only when no findings were identified in the reviewed scope; this does not
mean unexecuted checks passed. Record NOT RUN and NOT APPLICABLE separately,
with reasons, and keep remaining CI, owner or infrastructure gates separate
from findings about the patch.

Copy this format and replace placeholders; remove unused example finding
items, use the matching circle/priority pair for each actual finding, and
number multiple findings in severity order:

```markdown
### Review — APPROVE or BLOCK (named scope and reason)
- Reviewer: <identity> | Model: <observed ID or unknown>
- Independence: <independent of patch author / author or self-review>
- PR: <owner/repo#number> | HEAD: <full SHA> | Base: <full SHA>
- Risk: <L1–L4 and rationale>
- Scope: <paths, callers, invariants, dependencies, assumptions, exclusions>

#### Findings
1. 🔴 P0 — <finding title> | <confirmed / unverified concern>
   - Location: <file/path:line or exact evidence location>
   - Trigger and evidence: <reproduction or supporting evidence>
   - Impact: <who or what is affected, and how>
   - Action: <specific correction or evidence needed>
<repeat for each actual finding using its own circle/priority; if none, write:
None in reviewed scope>

#### Verification and limits
- Evidence: <versioned paths, exact revision, commands/results, oracle, controls>
- NOT RUN / NOT APPLICABLE: <checks and reasons, or explicitly none>
- Limitations: <scope, assumptions and unverified behavior>

#### Verdict and remaining gates
- Verdict: <APPROVE (named scope) or BLOCK (reason)>
- Findings tracking: <for each finding: fixed | follow_up with linked issue/PR |
  rejected/invalid/duplicate with rationale; write "none" when there are no
  findings>
- Merge HOLD / remaining gates: <material findings, CI, owner, infrastructure
  or other applicable checks; explicitly distinguish missing from passed>
```

An APPROVE comment is neither overall security PASS nor merge or deploy
authorization. Existing risk, evidence, UI screenshot and fail-closed
merge requirements above and below remain applicable.

## Merge gate (fail closed)

- Do not recommend or perform a merge while required checks fail, are missing,
  skipped, stale, or have unresolved material limitations. Treat unavailable
  evidence as unknown, not PASS. A justified non-applicable method is distinct
  from an unexecuted required check. Obtain explicit approval for any exception
  allowed by the governing project policy; never override mandatory protections.
- Include verification evidence and any limitations in the PR description or
  linked versioned artifacts. Review/CI success alone is not proof. Do not merge,
  deploy, or change project configuration solely because verification passed.

## Non-blocking findings and follow-up tracking

- A pull request with non-blocking findings MAY merge only when every other
  mandatory quality gate is satisfied and EVERY non-blocking finding is tracked
  by at least one follow-up GitHub issue or follow-up pull request. One
  follow-up may cover several related findings when it covers each one; an
  issue and a PR are not both required for the same finding.
- Create and link the follow-up before the original PR merges. An existing
  issue or PR may be reused only when its actual scope covers the finding.
  Recording a finding only in a ledger, review comment, TODO, report or PR
  description is not tracking. A follow-up issue MUST carry the governing
  follow-up label and describe the finding, source review, severity and
  acceptance criteria. The reviewer and the merging agent MUST verify the link,
  label and coverage, not merely that a reference number exists.
- Severities are P0-P3 under this rule; P0-P2 findings are blocking unless an
  applicable mandatory quality gate or governing project policy explicitly
  classifies the finding otherwise. An agent or reviewer MUST NOT lower a
  blocking finding's severity to legitimize a merge. Blocking findings remain
  subject to the mandatory quality gates and a follow-up issue or PR does not
  substitute for resolving them. A finding may be closed without a follow-up
  only with an explicit `fixed`, `rejected`, `invalid` or `duplicate`
  disposition and a rationale; `duplicate` also names its duplicate target.
  Rejected, invalid and duplicate dispositions remain subject to the current
  independent review policy; a disposition does not by itself downgrade a
  blocking finding.
- A follow-up PR is subject to this policy. If it produces new non-blocking
  findings, evaluate validity and impact; for each valid finding create or
  update a follow-up issue or PR. Do not require every P3 to be fixed before
  merge. Merge remains allowed once every mandatory gate passes and every
  finding is fully tracked. This bounds the review-fix loop without dropping
  technical debt.
- For repositories using the Agent Ops merge gate, the exact-HEAD review
  attestation MUST declare a `findings` array (possibly empty) when the
  findings policy is enabled, and every referenced follow-up object MUST be
  readable from GitHub and bound to the same source repository and PR. A
  follow-up issue must have the required label and record the finding, source
  review, severity (not lower than the finding) and acceptance criteria in its
  linked follow-up record; a follow-up PR must link the covered finding.
  Missing, malformed, stale, unrelated or partial tracking evidence keeps the
  PR on HOLD or BLOCK as specified in `merge-gate/README.md`; it is never a
  pass. Enforcement reuses the existing trusted-attestation and
  allowed-association model and grants no new write, merge or cleanup
  authority.
- This rule adds tracking obligations for findings. It does not weaken #288
  merge-commit and cleanup governance or the #309 cleanup HOLD: a follow-up
  issue or PR never authorizes branch, worktree, ref or remote cleanup.

## Contributor HOLD follow-up and maintainer handoff

- Apply this rule only to an open external-contributor PR in an active,
  owner-controlled repository that adopts this policy and is maintained by
  the owner. It must be on an evidenced, current-HEAD merge HOLD with a
  specific, actionable change the contributor can reasonably make. An
  intentional draft, an owner/maintainer action, infrastructure-only or CI-only failure,
  outage or pending check, reviewer/scanner quota, fork authorization, unknown
  cause, or agreed hold/extension is not contributor inactivity. Do not treat
  an automated status, an old review, or absence of a commit as proof of
  abandonment. If scope, contributor responsibility or evidence is unknown,
  report the blocker; no inactivity action.
- Maintain an episode record for the exact repository, PR number, current
  full HEAD SHA, actionable HOLD finding and notice link/time, observation
  of the last HEAD transition, adoption time, and current owner/contributor
  disposition. Use actual UTC observation times and the platform timestamp
  of the public, actionable HOLD notice; do not backdate, use author/committer
  timestamps as activity evidence, or infer a missing history. Start the
  first clock at the later of that verified notice and the last observed
  HEAD change, no earlier than policy adoption. If the earlier history is
  incomplete, start only from a new complete, current observation/notice.
  A new HEAD stops the old episode: re-review it before establishing a
  fresh actionable HOLD and clock. Preserve past episode receipts; do not
  use an earlier SHA or a prior reminder to accelerate a new episode.
- After at least seven elapsed 24-hour days (168 hours) of the eligible
  current HOLD episode without a new HEAD, re-read the complete current PR,
  head, review/check state, contributor discussion/timeline, applicable
  exceptions and any competing work. Verify authority to communicate and
  record one courteous public English reminder for that exact HEAD, linking
  the actionable finding and offering the contributor seven more elapsed
  days to update or communicate their plan. State clearly that if neither
  happens, the maintainer may take over the work. Ask about blockers and
  availability without blame. Do not expose private details or ask for
  credentials. A draft message, queued request or failed delivery does not
  start the grace period. Record the actual posted comment link, exact HEAD
  and platform timestamp; do not send duplicate reminders for that episode.
  If a write or previous reminder is ambiguous, reconcile the complete
  current discussion before any further attempt; do not blindly retry.
- Allow seven further elapsed 24-hour days (168 hours) from that actual
  posted reminder, not from the first HOLD or a planned reminder, while the
  exact observed HEAD remains unchanged. During either period, a new commit
  invalidates the old inactivity clock; credible evidence of ongoing work,
  an agreed extension, a contributor response requesting coordination or an
  unrelated blocker suspends inactivity action. Record an agreed review
  date where appropriate. On new activity or expiry of an extension,
  reassess the actual state and contributor plan; establish a fresh eligible
  episode only with a current actionable notice and complete evidence. Do
  not race a contributor who is still working or use this rule to punish
  someone for an unavailable check.
- After the full grace period, only if a fresh complete recheck confirms
  continued eligibility, unchanged HEAD, actual reminder, no active intent,
  no approved extension or other blocker, and no competing work, the
  maintainer may take over the actionable scope under existing owner
  authorization. Record who takes over, the exact original HEAD and links.
  Coordinate before writing: preserve the contributor's branch, commits,
  author/co-author records, license/copyright and credit; never push to or
  delete their refs, force-push, re-sign or impersonate them. Use an ordinary
  separately authorized maintainer branch and PR (linking the original
  contribution and preserving its attribution) rather than taking over
  their branch. Re-check for renewed activity immediately before any write
  or handoff action; if a contributor returns, stop and coordinate, and
  give a clear path to resume or reopen the work with credit.
- A handoff is not a merge approval, security finding, automatic PR closure,
  deletion or permission change. Do not close the original merely to reclaim
  the task; closure requires separate explicit owner scope and a documented
  coordinated handoff with the original work preserved, a link to its
  successor and a path to reopen if appropriate. Do not close or dispose
  of a contributor's branch automatically. All normal independent review,
  evidence, signing, required checks and fail-closed merge gate requirements
  still apply to any successor PR. If authority, history or current state
  is missing or stale, retain the PR and report the blocker. This rule grants
  no new right to notify, mutate GitHub, spend credits, dispatch CI, deploy,
  bypass checks, or perform a takeover/closure without applicable authority.

Reminder example (substitute exact public links and reviewed facts; only
post under existing authorization):

> Hi! Thanks for the contribution. The PR is still on HOLD for the linked
> actionable review item at the current HEAD. Are you able to update it or
> let us know your plan or any blocker in the next seven days? If we do not
> hear from you or see an update after that period, a maintainer may take
> over the remaining work, preserving your contribution and credit. Happy
> to coordinate if you need more time.

The offline contributor HOLD decision model is documented in
`verification/shared-rule/contributor-hold-handoff/README.md` in Agent Ops.
For a consumer snapshot, use the Agent Ops revision pinned by its AGENTS.md
verification-rule reference; the evidence need not exist at a local consumer
path. The model checks this bounded policy contract. It is not a GitHub
scheduler or evidence that an actual contributor is inactive, and does not
authorize a live action.
