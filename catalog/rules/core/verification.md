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
  reason. A negative-control test passes when the verifier detects the defect.
  A crash, unrelated failure or skipped check is not a successful control.
- An independent oracle MUST not simply reuse the implementation under test.
  Prefer a separate specification, reference algorithm, or known-answer cases.
  Mutation testing MUST target the relevant behavior and report surviving mutants.
- Assess formal verification for every PR. For formalizable high-risk invariants,
  provide a precise specification, assumptions, proof/model-checking method,
  result, bounds, and counterexamples or negative controls as appropriate.
  Distinguish a proof of a model from verification of the actual implementation;
  unit tests, green CI, mocks and finite sampling alone are not formal proof.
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

## Merge gate (fail closed)

- Do not recommend or perform a merge while required checks fail, are missing,
  skipped, stale, or have unresolved material limitations. Treat unavailable
  evidence as unknown, not PASS. A justified non-applicable method is distinct
  from an unexecuted required check. Obtain explicit approval for any exception
  allowed by the governing project policy; never override mandatory protections.
- Include verification evidence and any limitations in the PR description or
  linked versioned artifacts. Review/CI success alone is not proof. Do not merge,
  deploy, or change project configuration solely because verification passed.
