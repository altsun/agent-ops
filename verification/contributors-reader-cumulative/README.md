# Cumulative contributor reader verification (offline)

Risk **L3**, authorization and bounded read admission only. This cumulative
candidate integrates the disjoint frozen Relationships terminal-page and Phi
synthetic reader enrollment source changes. Base Agent Ops
`f2bdf1d7433d11572a61dfb32f70684d835f1b1a`, tree
`ca2abae358cf8cdc3a2fb054d8ea64274bdae4f5`. No deployed workflow,
release workflow, catalog, provider settings, token, real reader, writer,
schedule, dispatch, publication or deployment is changed/used. The cause of
the previous actual Relationships hosted HOLD remains **UNKNOWN**;
the bounded terminal-page behavior is a demonstrated synthetic correction,
not a claim of that historical provider cause.

## Exact integration and compatibility

The original REL eight-path patch SHA-256
`cc5f8f56b2b2afd7cfab9f9402484c4a6a67f043f0da26ba4dc843f69cfc1e8b`
reproduced its exact staged tree `edf7a84c78e0785d1da1015ffe82110d91388f8c`.
The Phi six-path patch SHA-256
`0e4cd2c46501059f2547bfa45d9e99b141daf3f6774242bd23fb6559058e06c1`
from its provisional base and tree
`5bf4208bf80ad539b94c1c0e80450b49e4eaeffd`
applied normally to the REL stage without overlap. All 14 staged blobs
matched their original candidates exactly; the initial cumulative source
tree was `02d6a51dce7b98b192be3e350cb05fc2dbb67c84`. Both frozen source
candidates and historical proof files remain unchanged in their original
isolation. The Phi dossier's earlier provisional-base note remains
historical; this document records its rebind.

The first **full targeted wrapper pytest** correctly refused the new
source: 11 PASS / 4 FAIL. Three intent-compat wrapper cases rejected
`CURRENT_PIN` drift (prior planner pin c88308b54abb3e7c5215f3b8d43e2e8f9f907c949e801799fd837907b2dea9e2
vs cumulative
`643751babdcaa4460ea35cd2c23d804d9336ca91489f86a7779d5cdb41be8824`).
One combined wrapper rejected the old REL-only source digest
`cee7929637b0c552284e44130dea3aeb2e2729a78b1cc5935939e2f88acb07e8`;
all other 22 actual result fields agreed. This evidence was not bypassed.

Two narrowly reviewed compatibility binding files in this cumulative stage
are necessary:

- `verification/contributors-relationships-reader-combined/intent-compat.py`:
  verify the new exact current planner digest above; the historical bridge
  raw hash `5dec5eb6287fff7a8906fe6feee423560254ca1a08d914449e7d6bfdd5b308fd`
  has precisely one original OLD_PIN occurrence. An independent local
  SHA-256 computation of exactly that byte substitution for the current
  materialized bridge yields
  `117c631c03f61acc8b5173abe5b5c60186c9288b2fb83ed6315f0cf261dbde3c`.
  Both new literals are fixed. The old fixture, old bridge, OLD_PIN,
  COMMON pins, historical expected results, strict checked materializer
  and input corruption checks remain unchanged.
- `tests/test_contributors_relationships_combined.py`: rebind its literal
  candidate source aggregate to
  `d8551d0e7f203169caff0d8821838af95ccb5baa3c7f7806eed4c94edf95cd33`;
  this is independently calculated by SHA-256 of canonical sorted
  compact JSON of these five source-path SHA-256 values:

```json
{"scripts/check-relationships-contributors-open-prs.py":"05d5bb4dc8b53c28615302bb9f4355c802197988fab33f8789876b5abf85cbfd","scripts/plan-contributors-readme.py":"643751babdcaa4460ea35cd2c23d804d9336ca91489f86a7779d5cdb41be8824","scripts/read-contributors-transport.py":"954fb2d49f36b7c7908eb900c02085ab6ffb2889c7c7c2446c04a31ca5e54d84","scripts/read-relationships-contributors-transport.py":"373c8089edccf328f0a00bb0037635fcfca59d629c1b5f4da92007c95b2a80c9","scripts/run-relationships-contributors-reader-pilot.py":"861780c2a0acc24825c2bd3282249a9305a51ebb4df4948c7bb1d1b83696a569"}
```

  The complete equality oracle, not a subset or regenerated acceptance
  result, still compares against the original historical receipt with
  only the explicit source aggregate substitution. No historical evidence
  has been modified. The original REL-only wrapper is retained in the
  original frozen REL candidate.

## Actual reproduction and regression receipt

Windows Python 3.12.0, WSL Ubuntu 22.04 Python 3.10.12; no acquisition.
WSL standalone commands ran with `unshare -Urn` private network namespace;
all wire inputs are inert synthetic fixtures or historical public fields,
not a connection to GitHub. Shell environment excluded GH_TOKEN,
GITHUB_TOKEN, PYTHONPATH, PYTHONHOME and SSLKEYLOGFILE; TLS mutation tests
intentionally set a synthetic local key-log path (no actual connection).
Normal and optimized `-O` for each:

```text
python -B -s verification/contributors-phi-reader/check.py
python -B -s verification/contributors-planner/check.py
python -B -s verification/contributors-transport/check.py
python -B -s verification/contributors-reader-p2/check.py
python -B -s verification/contributors-reader-pilot/check.py
python -B -s verification/contributors-relationships-closed-width/check.py
python -B -s verification/contributors-relationships-terminal-page/check.py
python -B -s verification/contributors-relationships-reader-combined/check.py --ci
```

Insert `-O` before the path for optimized checking. **32/32** standalone
executions passed, exit 0, on the initial 14-blob cumulative tree; the
rebinding below changes only compatibility helper/wrapper, not any
exercised source. Unique relevant bounded cases (do not sum repeated
executions/environments as independent worlds):

| Suite | Bounded and actual witnesses | Selected controls/mutations |
| --- | --- | --- |
| Phi | 64 admission worlds, 1 valid, 63 zero-wire refusals; 32 closed/2 eligible known-answer, 16 inert GETs exact README proposed blob | 34 negatives / 10 mutants |
| Planner | 64 worlds | 41 negatives / 7 mutants |
| Transport | 64 plans + 64 admission worlds, 4 admitted | 120 negatives / 8 mutants |
| P2 | 64 plan + 64 ref worlds, 2 ref admissions; actual child timeout | 28 negatives / 8 mutants |
| DU manual pilot | 128 context +16 plan worlds, 1 admitted, actual child positive/timeout | 45 negatives / 6 mutants +14 workflow mutants |
| REL closed width | 9 worlds,6 admitted, prior width-100 cap refusal; two-pass fixture 6,387,072 B, stale-base fixture 7,539,159 B, 849,449 B of 8 MiB budget remains | 15 negatives, 31 route negatives / 4 mutants |
| REL full-terminal | 160 worlds,3 admitted; 150 closed/129 merged; one empty page witness per full census, page-19->20 allowed, no page-21; worker/parent terminal HOLD and positive | 13 negatives / 3 mutants |
| REL combined portable | 256 contexts/1 admitted, actual child 10 PROPOSAL_ONLY +2 NO_CHANGE +16 HOLD; old historical scope/pin HOLD, fresh candidate intent positive | 19 route negatives,10 intent negatives / 3 mutants |

All reported FP/FN=0; no selected surviving mutants. No provider calls or
writer authority. No drift in Phi expected proposal, REL fixture outcome,
DU plan behavior, role/scope semantics, or transport byte/time/read budgets.

After the compatibility rebind, native targeted wrapper invocation:

```text
python -B -m pytest -p no:cacheprovider -q tests/test_contributors_intent_bridge.py tests/test_contributors_readme.py tests/test_contributors_relationships_closed_width.py tests/test_contributors_relationships_combined.py tests/test_contributors_relationships_terminal_page.py
```

`PYTEST_DISABLE_PLUGIN_AUTOLOAD=1`, installed pytest 9.2.0: **15/15 passed**,
30.49s, exit 0. WSL pytest unavailable; not installed, wrapper pytest NOT
RUN there. Both hosts additionally ran:

```text
python -I -B verification/contributors-relationships-reader-combined/intent-compat.py
python -I -B -O verification/contributors-relationships-reader-combined/intent-compat.py
```

**4/4** executions exit 0. Actual historical and current independently
materialized 128-world/32-literal-world intent oracle matches unchanged
historical expected results: each FP=FN=0,23 negatives,6 mutants, no
survivors, plus all 8 actual materialization corruption negatives rejected
before writing a fixture. This is a strict rebind, not disabling the
source-pin gate.

Full unrelated CI, real hosted reader/token/permission, actual pagination
and current census, source deployment and writer acceptance NOT RUN. No
assertion these sampled bounds establish global completeness or security
clearance. The Phi real HttpsGet/non-synthetic reader remains explicitly
disabled; existing REL/pilot pins and workflows remain untouched. A fresh
current-base check, new independent cumulative review, separate owner
publication/ordinary CI approval and later independent preflight are required
before any actual reader registration/run; the REL and Phi gates are
independent and no synthetic receipt authorizes a live read/write.

## Current-base rebind receipt (b9983562)

The next verified signed Agent Ops main is
`b9983562c3220dcab4df976ab9170d946d113ae5`, tree
`8cb994ccd6dfb3bf3297535175146c963b2d0392`. The normal #264 merge only
changed `verification/shared-rule/contributor-hold-handoff/README.md`
and `verification/shared-rule/contributor-hold-handoff/check.py`;
there is no overlap with these candidate paths. Current main was rechecked
after the following tests and remained this exact SHA. A fresh isolated
checkout and ordinary public source-only fetch applied the unchanged
16-path cumulative patch SHA-256
`3edb1b6d87e3d36a24a7f21bc928b7a9f0f5dcce686cb4a827182731918544ab`
from the earlier staged tree `98067981ab253ce33d90dab08ec4fa76639182ae`.
All sixteen staged file blob IDs matched before this receipt was appended;
the resulting source tree before this receipt was
`54edf9ba72a5dbdf03121e0210348c7b9846a13d`. The previous frozen patch,
source, proofs and original receipts remain untouched. Only this new
receipt appends documentation in the rebased stage, with no new changed
path. Historical bridge/fixture/evidence, V4 pure planner source and P2
source, AGENTS and shared verification policy blobs were reverified
identical. No rebind of any installed caller/pin or release workflow.

Reran the eight standalone commands above, normal and optimized, on
Windows Python 3.12.0 and WSL Python 3.10.12 (separate network namespace):
**32/32 exit 0**, same bounded outcomes, known-answer proposal blob,
64 Phi admission worlds/34 negatives/10 mutants, REL terminal 160 worlds/
13 negatives/3 mutants, DU and REL prior regression outcomes and
transport budgets, all reported FP/FN=0. Reran the historical/current
intent compatibility command normal and optimized on both hosts:
**4/4 exit 0**, same 128-world/32-literal-world outcomes and all eight
actual materialization corruption negatives, no historical evidence edits.
Reran the complete five targeted pytest wrappers on Windows using the
same command and plugin/cache settings: **15 passed in 31.90 s**, exit 0.
WSL pytest not installed and NOT RUN; no dependency acquisition. No
full hosted CI run was initiated, no actual provider observations,
permission verification, authority, activation, writer, schedule or
publication. The prior exact compatibility bindings remain unchanged.

## Current-base rebind receipt (90ddda97)

The next verified signed Agent Ops main is
`90ddda97f2edaa4af1473a4227571a4d66cf97fd`, tree
`3683e0f77980d9aec00c1c18ef41362c3c2d1cbd`, with first parent
`b9983562c3220dcab4df976ab9170d946d113ae5`. The ordinary #265 merge
changes only its nineteen release-ledger workflow/test/verification paths;
those paths and the eleven catalog-fetch paths in the then-open #266
are disjoint from this candidate. Applied the previous exact 16-path
patch SHA-256
`b49811d05c3ee532fcbdb979347f9e3664c7f61c63828c14968e1726e5181eb8`
in a new isolated checkout (one ordinary source-only public fetch without
credentials); all sixteen candidate blobs matched prior frozen tree
`15b35aa918c6b677f665ac7953f845035a0dd362` before appending this receipt.
Rebased source tree before this receipt:
`bfc3a93a744437ed1d9347f724fd628806aa9c12`.
Thirty-eight relevant historical contributor files, scripts, AGENTS and
shared rule base blobs matched the prior base exactly. No historical
receipt, compatibility binding, caller/workflow, release or configuration
change. Prior source and evidence remain untouched.

Reran all eight standalone commands above, normal and optimized, on
Windows Python 3.12.0 and WSL Python 3.10.12 (individual private network
namespaces): **32/32 exit 0**, with the same bounded worlds, outcomes,
known-answer proposal blobs, transport budgets, reported FP/FN=0 and
all selected mutations killed. An initial WSL shell quoting error did
not execute the 16 script commands and is excluded from this count;
explicit script-path commands then executed all sixteen successfully.
The two intent compatibility commands on each host, including the
actual eight materialization corruption negatives, were **4/4 exit 0**.
The complete native Windows five-wrapper pytest invocation above,
with plugin autoload disabled and no pytest cache, was **15 passed in
51.01 s**, exit 0. WSL pytest NOT RUN, no dependency acquisition.
No actual provider, writer, permission, caller registration, activation,
publication, deployment or hosted CI in these proofs. The existing
#265 main CI/CodeQL acceptance is separate and does not test this
candidate. Prior bounded-proof and historical-hosted-cause limitations
remain; fresh independent exact-current-base review and separate owner
publication approval are required.
