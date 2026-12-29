# Wire schema format validation and dependency substitution

Risk L3: runtime wire-contract checks. Baseline Agent Ops main db1bcba1cf0794a03d5490b7b473c0b172ee2550. No network or destination-safety claim is made by URI syntax validation. Capture fastjsonschema path and event schema are unchanged.

## Specification and oracle

For each local schema, every declared format must have a registered checker before creating and caching its validator. For a schema requiring URI, the delegated checker is invoked only for visible ASCII strings (non-string behavior is preserved); RFC 3986 URI syntax is distinct from RFC 3987 IRI. The percent-encoded Unicode path is a positive witness. Unknown or missing format checker is a configuration failure, not a silently ignored format. This is fail-closed for the rich validator, not a change to capture's existing fail-open boundary.

The independent bounded oracle uses known grammar examples for UUID, date-time and URI and datetime.date construction for calendar validity. Sixteen tracked schemas contain exactly 40 format positions: UUID 19, date-time 14, date 4 and URI 3. 1,711 concrete format checks exercise the actual contract validator and each schema's format checker. The registration model exhaustively enumerates the 16 subsets of four formats in a schema requiring all four; the oracle accepts only the complete set. The checker registry is scoped with a mock and restores state and cache. A separate permissive synthetic backend demonstrates the visible-ASCII boundary independently of provider rejection, including raw newline and tab.

Positive: known-valid format inputs, all registrations present, encoded internationalized URI. Negative: malformed ordinary format inputs, absent registration, unencoded Unicode URI and raw whitespace/control characters with permissive backend. Candidate with only the registration guard removed and a candidate with only the visible-ASCII guard removed are both rejected for their specific intended properties. Do not classify a failed test as security clearance.

## Reproduce

Install the candidate lock and build/install its wheel in an isolated environment. Run:

    python -I verification/schema-format/check.py
    python -I -O verification/schema-format/check.py
    python -m pytest tests/test_schema_format_verification.py tests/test_contract_capture.py

The ordinary pytest entry point runs the checker with current installed source. Use a separate fresh isolated installation with intentionally absent URI backends or the RFC3339 checker to exercise each real missing dependency case; do not modify a working environment:

    python -I verification/schema-format/check-missing.py missing-uri
    python -I verification/schema-format/check-missing.py missing-date-time

Then run targeted existing contract tests:

    python -m pytest tests/test_deepseek_pricing_storage.py tests/test_deepseek_scheduled_pricing.py -k "test_valid_contract or test_invalid_import_contract or test_invalid_attestation_contract or test_production_contract"

## Observed evidence 2026-12-25

- Exact uv.lock projection: 63 to 65 packages including the project; removed rfc3987 1.3.8, added rfc3986-validator 0.1.1, rfc3987-syntax 1.1.0 and lark 1.3.1. All other package records identical except agentops and jsonschema extra metadata. Candidate lock SHA256 4186cea58148e3533bb5c4b1fd27fa59211af2a321e843f122b65cc060eb8ed4.
- All 18 baseline validation wheels matched the exact old lock and PyPI distribution digests. Three added wheels independently matched official PyPI SHA256 and the new lock: 2f235c432ef459970b4306369336b9d5dbdda31b510ca1e327636e01f528bfa9, 6c3d97604e4c5ce9f714898e05401a0445a641cfa276432b0a648c80856f6a3f, c629b661023a014c37da873b4ff58a817398d12635d3bbb2c5a03be7fe5d1e12. Registry hash agreement is not signed build provenance.
- jsonschema 4.26.0 actual source contract URI backends: baseline rfc3987.parse, candidate validate_rfc3986, each from its isolated wheel install. Corrected 1,690-case baseline/candidate pilot, 0 oracle deviations, identical result SHA256 cd2a3aefca0f4db7406ba7c624b4822200f9f09b9f2b5b51052412311a362607. Earlier report of three Unicode mismatches was invalid: PowerShell stdin transformed U+00E9 into ASCII '?'. Historical receipt retained, not claimed as Unicode evidence. Corrected fixture uses explicit ASCII Unicode escape and checks codepoint.
- The reviewer identified two historical URI edge behaviors. An independent 192-case baseline/candidate authority/path/query/fragment comparison found zero switch differences. Both backends accepted trailing LF; the revised guard explicitly rejects raw whitespace/control characters, an intentional narrowing independent of the dependency switch. Both backends rejected uppercase IPvFuture V1 while accepting lowercase v1; historical rejection is preserved, not presented as complete RFC conformance. Positive IPv6, lowercase IPvFuture and port witnesses retained.
- Built Agent Ops wheel SHA256 4fbc147024c4e01d4c5485af75c7567f96579ddd39f5d58b03b994cbe5921e73; contract.py and 16 packaged schemas matched candidate source bytes. Linux Python 3.12.16, isolated network-none container: 1,711 oracle cases, 16 model states (1 accept, 15 reject), 4 URI guard controls, normal and -O PASS. Both targeted mutations rejected. Fresh wheel installs lacking URI or RFC3339 dependencies reject as intended under normal and -O.
- Native Windows Python 3.12.0, uv 0.13.7: installed exact candidate lock + actual built wheel, uv pip check 60 packages compatible; normal and -O checker PASS. Existing contract capture 79 tests and new formal pytest entrypoint passed (80 total), pricing contract 43 tests passed (8 deliberately deselected). No PostgreSQL or production access.
- This is scoped verification only: the declared jsonschema >=4.23,<5 range was not exhaustively exercised; exact lock 4.26.0 was exercised. No whole-repository SAST/SCA license compliance or merge gate judgment, no native DB integration or live deployment. No blanket proof of every RFC input.

## Repository Size Budget registration follow-up (2026-12-29)

Original Dec 25 receipt above remains historical and unchanged. PR #182
HEAD 973bbc7a6dcddbaee4ff741bd33676b21f6aeca0 added a seventeenth schema,
repository-size-budget.v1.schema.json, with two expiry date format positions.
The actual Ubuntu client run 52534949280 job 162537709798 failed the existing
inventory guard (857 passed, 1 failed, 3 deselected; Windows matrix cancelled).
Native exact-source replay of tests/test_schema_format_verification.py at that
HEAD reproduced ValueError: schema inventory (exit 1).

The corrected checker binds an explicit set of 17 schema names and expands
coverage from 40 positions / 1,711 cases to 42 positions / 2,427 cases:
19 UUID, 14 date-time, 3 URI, 6 date. Each added date position exercises
the unchanged independent 358-case calendar oracle. The existing 16-state
registration model (1 accepted, 15 rejected) and 4 URI guard controls remain
unchanged. No schema contract, dependency, runtime or workflow altered.

Two full new-schema positive witnesses (leap-date override plus Git
exception, repository-only exception), and five negatives (invalid leap
date separately in override and exception, missing Git head, forbidden
repository-only Git scope, missing date checker). The invalid date inputs
match the lexical date pattern but fail specifically at each actual
expires_on format path. Three targeted in-memory schema mutants remove the
override date format, exception date format, and conditional Git scope;
each admits its corresponding known-invalid witness, demonstrating the
guard contribution. No source schema bytes were edited by the mutants.
These controls establish declaration-format/scope semantics only, not
that an approval, clock, actual repository state or exception is authentic.

Native Windows Python 3.12.0 with existing installed dependencies
(jsonschema 4.26.0 matches the unchanged uv.lock) and explicit isolated
checkout source; no dependency sync or new wheel build:
- python -m pytest tests/test_schema_format_verification.py tests/test_contract_capture.py -q
  exit 0, 80 passed.
- The normal and optimized checker (python -I -B -c and python -I -B -O -c,
  explicit candidate src on sys.path, runpy.run_path with __main__)
  both exit 0; 2,427 cases, 42 positions, existing 16 registration states,
  4 URI controls, 2 new positive/5 negative and 3/3 new mutants demonstrated.
  From repository root, equivalent source-tree replay commands are:

      python -I -B -c "import sys,runpy; sys.path.insert(0,'src'); runpy.run_path('verification/schema-format/check.py',run_name='__main__')"
      python -I -B -O -c "import sys,runpy; sys.path.insert(0,'src'); runpy.run_path('verification/schema-format/check.py',run_name='__main__')"

- Full native ordinary non-e2e suite, python -m pytest -m "not e2e" -q
  against exact checkout source, with database/provider environment variables
  absent: exit 0, 837 passed, 21 skipped, 3 deselected, 72 subtests passed,
  one existing PytestRemovedIn10Warning (test_coderabbit_distribution.py),
  250.59 seconds. This native Windows receipt does not replace hosted
  Linux/Windows CI.
- ruff check verification/schema-format/check.py exit 0.
- WSL schema-format replay NOT RUN: existing isolated Python 3.15.3
  environment lacks jsonschema (import exit 1); no dependency installation.
  Prior separate P0 native Git reporter Windows/WSL normal/optimized
  receipts and baseline aggregate are unchanged.

All evidence concerns local synthetic data; no actual consumer, provider,
production, scanner, deploy, or manual CI dispatch. Narrow corrective proof
only, independent exact review and ordinary CI remain separate.

## P1 synthetic repository-size history registration (2026-12-29)

At verified base 6ea673a298737d4df6dace9fa98aa0d2d6593f82, the new
repository-size-history.v1.schema.json adds one date-time format position.
P0 follow-up above remains historical and unchanged. Exact inventory 18
schemas now, 43 positions (UUID19, date-time15, date6, URI3), 2,434
format checks instead of 2,427. Original 16-state registration oracle
(1 accept/15 reject), four URI controls, and P0 2 positive/5 negative
and 3 targeted mutants remain. Added actual full declaration positive
exact UTC leap timestamp; negative invalid leap timestamp (specific
observed_at format failure), date-only, offset, fractional seconds and
non-synthetic marker. Removing only the date-time format in an in-memory
schema mutant admits the invalid leap timestamp, demonstrating that
guard. Runtime schema loader and dependencies unchanged.

Native Windows existing Python3.12/jsonschema4.26.0 matching lock,
exact candidate src via prior documented normal/-O source-tree command:
both exit0, 2,434 cases,43 format positions, all retained existing
controls, 1 new positive/5 negative, 1/1 new schema mutant demonstrated.
Existing targeted schema and contract_capture tests 80 passed, Ruff check
exit0. WSL schema proof NOT RUN: existing isolated Python lacks
jsonschema, no install. Separate native Windows/WSL P1 CLI evidence
(standard library) in verification/repository-size-history/. No network,
production, real account, scanner, enforcement, CI dispatch or consumer
mutation.

## P1B synthetic inventory readiness registration (2026-12-29)

At verified base 18c89ee62df2e487f2f8b06f24b65abab37528d9, register
repository-size-inventory-readiness.v1.schema.json. Prior P0 and P1
historical receipts above remain unchanged. Explicit set now 19 schemas,
44 format positions (UUID19, date-time16, date6, URI3), 2,441 concrete
format cases (one new shared UTC date-time declaration). Preserve
existing 16-state registration model, four URI controls, P0 2+/5-/3
mutants and P1 1+/5-/1 mutant. New full approval/capture positive
witnesses, five negatives (invalid leap timestamp, date-only capture,
wrong auth class, collaborator query, unobserved Link metadata) and
one in-memory shared UTC format removal mutation demonstrating the
actual contract guard. Schema can't establish external owner/auth/
scope approval; see actual semantic checks and limits in
verification/repository-size-inventory/README.md.

Existing native Windows Python3.12/jsonschema4.26.0 source replay:
normal/-O both exit0, 2,441 cases/44 positions and all retained/new
controls. Existing targeted schema and contract_capture 80 passed,
Draft-07 meta validation and Ruff lint exit0. WSL schema proof NOT RUN
because installed isolated Python lacks jsonschema, no dependency
installation. P1B native standard-library CLI proofs ran Windows/WSL
separately. No runtime loader/dependency, actual inventory, live auth,
scheduler, consumer, CI workflow or production changes.
