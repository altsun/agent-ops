# Unified security baseline: inactive scanner registry (refs #301, parent #300)

**L3 source-only contract; no enrollment authority.** This proposal is the first canonical
registry and bounded eligibility/applicability preview, not a scanner, Security PASS,
workflow, CI activation, approval, merge-gate replacement, exception service, spend
approval, or consumer distribution. Every receipt is `authority:false`,
`actual_verification:NOT_RUN`, `existing_gates_unchanged:true`. No scanner execution,
installation/acquisition, production, real private inventory, source/secret payload,
provider account/credential discovery, paid service/trial/CI, or live deployment.

## Discovery: existing source and official references

Read exact current source `7b0c7d2b386935a16edeb84a059baa6c0fe55c7d`. Existing catalog
profiles/default and backend language stacks select rules/skills. `src/agentops/catalog.py`
validates `.agentops.yaml` against `schemas/project-manifest.v1.schema.json`, refusing unknown
keys, and pins source revision/managed lock. Do not add a new manifest key or invoke a
second resolver. `merge-gate/CONSUMER-CONTRACT.md` binds a full merged policy commit and
canonical/local per-consumer profile, with exact workflow IDs, file digests and mandatory
jobs. Public canonical profiles are central; private canonical profiles stay consumer-local.
The existing central `merge-gate/profiles/agent-ops.json` source lists CodeQL and the OSV
reports as advisory and the ordinary checks as mandatory. Those are **source observations**,
not actual job result, current entitlement or scan completeness. No current consumer
inventory, actual run elapsed time, scanner alert result, or global coverage is inferred.

Reuse `verification/main-security-policy/` (existing inactive Semgrep CE backend and
reviewed source evidence) and `verification/security-evidence-shadow/` / `osv-report/`
for later exact scan evidence. The existing Semgrep candidate documents inactive image
`semgrep/semgrep:1.188.0@sha256:6b9720fe4840fd9469f9189ce61a8cfa5ff6200c786e7ef5a822c3ec58f880c8`
and rules SHA-256 `34c9a94ead819ce606ba3e7811ff6cc81ab5d131458d327af1b141261529f357`;
that source and its mock-only evidence are **not** an approved actual backend/image/rule
execution receipt. This registry intentionally does not claim an acquired, verified or
approved immutable tool pin or license for any real scanner. Every candidate version,
artifact, rules and database pin is null (`UNRESOLVED`). Existing source remains untouched.
The dependency/secret/scanner-specific follow-ups remain separate; do not duplicate them.

Official public documentation observations checked on 2027-01-02 (day precision; no
license/entitlement receipt or executable acquisition). Current claims are deliberately
limited to eligibility conditions. See exact official sources per candidate in
`registry.v1.json`. Important additional sources:

- [GitHub Code Scanning](https://docs.github.com/en/code-security/concepts/code-scanning/code-scanning)
  distinguishes free public support from private GitHub Code Security license requirements,
  including upload of third-party SARIF. [Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions)
  distinguishes standard public runners from private included compute/storage and possible
  overage or larger runner charges. Never infer private entitlement from OSS scanner license.
- [Semgrep CE CI](https://docs.semgrep.dev/deployment/oss-deployment) permits stand-alone
  open-source scans with appropriate rule licenses; [licensing](https://docs.semgrep.dev/licensing)
  shows why engine license is distinct from a rule-set license. No platform login/trial.
- [Gitleaks CLI project](https://github.com/gitleaks/gitleaks) is distinct from its
  [Action license requirements](https://github.com/gitleaks/gitleaks-action).
  Only the CLI path is a candidate. [zizmor usage](https://github.com/zizmorcore/zizmor/blob/main/docs/usage.md)
  documents offline audits limited to local observable workflow facts; its
  [Action](https://github.com/zizmorcore/zizmor-action) distinguishes Code Security SARIF
  from non-upload operation. No remote audit, API access or upload in this prototype.
- [OSV offline](https://google.github.io/osv-scanner/usage/offline-mode/) requires a prior
  verified DB and disables some online capabilities. [Trivy DB docs](https://github.com/aquasecurity/trivy/blob/main/docs/guide/configuration/db.md)
  require separately managed vulnerability information. A stale/missing DB is never clean.
- [Scorecard](https://github.com/ossf/scorecard) uses posture heuristics and may need API quota;
  advisory only. [ZAP baseline](https://www.zaproxy.org/docs/docker/baseline-scan/) accesses
  a target; even passive analysis does not authorize production traffic. Synthetic isolated
  loopback only, separate manual review. Optional Checkov, DevSkim and fuzzing are not
  enrolled automatically; official references are candidates only, no cloud or hosted tests.

## Contract and integration seam

`registry.v1.json` is the canonical inactive metadata (13 unique scanner families, P0/P1/P2,
capabilities, candidate paths/output formats/cadence, official source, limitations and
unresolved pins). Canonical SHA-256 of sorted compact ASCII JSON:
`592660bc3b1395174f1e776d07a0f87727d131c23d35964bf34249824ce11c7f`. Parser rejects duplicate
keys; immutable digest drift fails closed. Draft-07 prototype schemas at
`schemas/prototypes/security-scanner-{registry,binding}.v1.schema.json` are **unregistered**
and do not change the manifest or active profile. P0 CodeQL (if eligible), Semgrep CE, OSV,
Gitleaks CLI, zizmor; P1 conditional Trivy, Scorecard, Bandit, Hadolint and local ZAP;
P2 Checkov, DevSkim, fuzzing separate scope HOLD. Candidate cadence is not a schedule:
PR/main/weekly for scope-appropriate scanning, weekly advisory Scorecard, manual isolated
synthetic ZAP. Only an explicitly selected PR path can be a *mandatory candidate*; no
advisory/weekly result becomes required. Gate workflow configuration/path filters/actual
runs remain #304/#305/#306/#307, never silently changed here.

`preview(value, tick=<synthetic integer>, trusted=<independent synthetic digest tuple>)`
(or `preview_bytes` for bounded UTF-8 JSON) takes schema_version 1 / mode
`SYNTHETIC_SCANNER_ENROLLMENT_PREVIEW`. Four exact components:

1. **binding:** catalog_commit, manifest_sha256, merge_profile_sha256, registry_sha256,
   visibility PUBLIC/PRIVATE, full consumer head/tree. For future integration bind actual
   exact verified manifest and profile bytes to the existing resolver's full merged
   canonical catalog revision and profile contract. Do not publish private repo names,
   inventories, profile content or binding receipts in this public tree. All fixtures are
   invented; no actual binding can be issued by this prototype.
2. **inventory:** binding_sha256, checked_at, complete, exact capability vector
   (source, codeql_supported, dependency_manifest, git_tracked, actions, container, iac,
   repository_metadata, python, dockerfile, local_web, fuzz_harness), codeql_build NONE/
   REQUIRED/UNKNOWN and exact existing scan census. PRESENT/ABSENT/UNKNOWN are explicit
   reviewed synthetic facts. Missing/duplicate/malformed/incomplete/stale inventory HOLD.
   If any relevant capability is UNKNOWN, HOLD for that scanner. Only known absence of
   every relevant capability permits `NOT_APPLICABLE`; an existing scan in that scope
   contradicts absence and HOLDs. No new applicable scanner selects itself.
3. **requests:** scanner ID, execution, format, destination, role, trigger, exact pin
   {version, artifact_sha256, rules_sha256, database_sha256, scope_sha256}. A request is an
   inert review design, not authorization. In synthetic positive cases `syn-x.y.z` and
   fabricated hexadecimal digests represent matched reviewed pins (not real executable
   versions). Optional P2 always HOLD. Existing scanner records contain exact matching
   execution, format, destination, scope_sha256, trigger and observed REQUIRED/ADVISORY
   role. Only exact same scope/role produces REUSE_EXISTING_CANDIDATE; mismatch or duplicate
   refuses rather than creating a conflicting workflow or demoting a required check.
4. **reviews:** unique per requested scanner: binding_sha256, inventory_sha256,
   request_sha256, official_source, source_verified, checked_at, expires_at, version and
   artifact/rules/database/scope hashes, tool/rules license, license_checked_at,
   database_checked_at, scope_complete, output_schema_verified, runner/storage/service
   entitlements, build_dependencies, isolation. Exact observed review pin must match exact
   requested pin. Require synthetic source/license review age <7 days, expiry exclusive
   and within 7 days of review, DB age <24h and no later than review (where applicable).
   CodeQL supported language does not justify skipped build dependencies; explicit known
   build mode and reviewed dependencies are required. Rule licenses and DB needs differ.
   Service entitlements are separate from tool, runner, storage. LOCAL_CLI uses verified
   existing local resources; standard public CI verified free runner/storage; private CI
   only explicitly reviewed included/no-overage compute and storage. SARIF upload candidate
   requires exact supported SARIF output, public code-scanning entitlement or verified
   existing private entitlement with no incremental charge; paid/trial/unknown denied.
   A private entitlement positive is fictional, not an assertion of actual free private
   GitHub Code Security. ZAP requires reviewed isolated loopback/manual; no production.

Trust tuple hashes the exact binding, inventory, requests and reviews separately. An
independent source of these hashes would be mandatory later; here supplied synthetic
assumptions do **not** constitute authentication, real evidence or permission. Byte-bound
synthetic manifest/profile compatibility is validated against the actual existing schemas in
`schema-check.py`; no resolver write path, consumer profile, catalog distribution, active
workflow or required status changed. Actual consumer discovery/applicability and receipts
remain HOLD pending separate authorized inventory. #302 evidence normalization and #303
exception work may reuse the canonical IDs, exact scope/head/tree/pins and status boundary;
exceptions are not implemented here. No equivalence, substitution or actual PASS claimed.

## Independent formal specification and evidence

Invariant: eligible candidate iff independently bound complete applicable known inventory,
selected supported scope/path/role/cadence, exact pin/source/freshness/licenses and no-cost
execution entitlements, required build/isolated-local proof, no duplicate/conflicting
existing scanner. Absent scope is N/A only with complete current evidence; unknown stays
HOLD. Every result remains NOT_RUN. Independent literal decision matrix: thirteen scanner
families × three capability states × two visibility × three budget states × two license
states × two pin-match states × two roles = 1,872 finite worlds. Oracle derives eligibility
and reason from the independent finite table, not implementation output. 36 eligible
synthetic candidates, 624 N/A, remainder HOLD; FP/FN/wrong decision/wrong reason 0/0/0/0.
Positive and negative controls at exact boundaries are non-vacuous. 41 literal controls:
private SARIF, unknown/paid/trial/wrong runner/storage, stale source/license/DB, build omission,
malformed/unknown/duplicate capability and scanner, immutable pin/profile/source drift,
unknown contract/equivalence, role/cadence, exact existing reuse versus downgrade/conflict,
optional tools and production ZAP. 16 actual source mutants must change their named intended
counterexample without generic exception; duplicate raw JSON and registry digest omission
also have actual direct witnesses. Earlier stale-license and combined advisory/cadence mutant
needed more precise witness/anchor (initial FAIL documented); final all killed. Native
Draft-07 validates registry/binding + actual existing manifest/profile schemas on synthetic
fixtures; 9 shape negatives and exact profile-byte drift. Full application scanner accuracy,
false alert rates, actual code scanning, effective runner grants or enforcement NOT RUN.

Reproduce from repository root, project-pinned Python environment:

```
python -B verification/security-scanner-registry/check.py
python -B -O verification/security-scanner-registry/check.py
python -B verification/security-scanner-registry/schema-check.py
python -B -O verification/security-scanner-registry/schema-check.py
python -B -m pytest -q -p no:cacheprovider tests/test_security_scanner_registry.py
python -B -m ruff check --no-cache verification/security-scanner-registry tests/test_security_scanner_registry.py
```

Observed Windows Python 3.12.0 and WSL Python 3.10.12 normal/optimized stdlib proof:
all four PASS with identical 1,872/36/624 and zero mistakes, 41 controls/16 mutants.
Windows Draft-07 normal/optimized both PASS; focused native pytest including
`tests/test_schema_format_verification.py` 3/3 PASS; locked Ruff 0.17.8 PASS. Existing
`verification/security-evidence-shadow/check.py` offline regression PASS 4,096 worlds,
11 negative controls/3 non-vacuity witnesses. WSL schema/pytest unavailable without
installed jsonschema; no installation requested. No live scanner, provider, repository inventory collection or
configuration change is needed for this source contract. Public references are not actual
pin/entitlement/scan evidence. Do not claim parent #300/consumer rollout complete.
