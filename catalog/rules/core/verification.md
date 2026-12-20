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

## Merge gate (fail closed)

- Do not recommend or perform a merge while required checks fail, are missing,
  skipped, stale, or have unresolved material limitations. Treat unavailable
  evidence as unknown, not PASS. A justified non-applicable method is distinct
  from an unexecuted required check. Obtain explicit approval for any exception
  allowed by the governing project policy; never override mandatory protections.
- Include verification evidence and any limitations in the PR description or
  linked versioned artifacts. Review/CI success alone is not proof. Do not merge,
  deploy, or change project configuration solely because verification passed.
