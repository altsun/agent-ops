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
