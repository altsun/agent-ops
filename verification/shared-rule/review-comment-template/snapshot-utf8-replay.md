# Windows UTF-8 snapshot rollback fixture follow-up

This is a verification-only correction to the L1 review-comment policy PR.
No catalog runtime, hash function, snapshot writer/reader, policy bytes,
previous verification checker, or previous receipt changed. The first
signed PR revision was `f33636abdb2c4a9a06ef4126c2c159d013f450e3`, reviewed
base `06dbf42369d21fee2977f19682443a79553a5c4e`. The existing review-comment
proof and its historical receipt remain intact.

## Observed failure and root cause

Ordinary hosted [run 52468709086, Windows job 162314913021](https://github.com/altsun/agent-ops/actions/runs/52468709086/job/162314913021)
failed `uv run --locked --no-sync pytest -m "not e2e"`: the LF and CRLF
instances of `test_profiles_exclusion_snapshot_and_revision` both raised
`ValueError: snapshot_content_hash_mismatch` at catalog.py:231. Summary:
2 failed, 837 passed, 17 skipped, 3 deselected (exit 1). This historical
run remains failed.

The fixture loaded the saved snapshot with `Path.read_text()` and no
encoding. The catalog writes UTF-8 JSON (`ensure_ascii=False`), and the new
severity circles introduce non-ASCII snapshot content. The locale-default
Windows cp1252 decoder can produce different Unicode data despite successful
JSON syntax parsing. The content hash guard correctly refused it. The actual
CLI rollback already reads the snapshot with `encoding="utf-8"`
(`src/agentops/cli.py`); no runtime fix or guard relaxation is warranted.

## Model and actual regression control

Invariant: a correctly stored UTF-8 snapshot, irrespective of catalog checkout
LF/CRLF and ambient text encoding, reproduces the original resolved object
and permits exact rollback; a decoder-corrupted object retaining the original
revision must fail the existing content-hash check. No production format
or digest algorithm is modified.

The existing parameterized synthetic real-Git fixture uses both LF and CRLF
checkouts, exclusion and previous-snapshot rollback. Its independent
known-answer oracle is the original in-memory resolved object, observed
before serialization; byte-based JSON parsing also provides a distinct
decode path. The corrected explicit UTF-8 parse must equal both. The
negative control deliberately decodes the same saved bytes as Latin-1
(a total single-byte mapping independent of host locale), requires that the
result actually differs while retaining the revision, and passes that
object to the real `distribute` guard. Only the intended exact mismatch
is accepted as rejection. The control checks that AGENTS.md, lock, and
historical snapshot bytes are unchanged and the previously excluded skill
is not restored. Correct UTF-8 replay then restores the excluded skill and
the original revision as before. This tests the relevant real rollback
interface under the isolated fixture, not a mathematical proof of arbitrary
filesystem or decoding behavior.

## Native Windows replay

Python 3.12.0 and pytest 9.2.0 from an existing dependency environment,
with candidate `src` first in PYTHONPATH (confirmed imported catalog module
from the isolated candidate); no package installs, real user data, or
network-dependent tests. For rerun, use the repository's existing dev
environment and set PYTHONPATH to the candidate's src (process-only).

- Before correction, on exact signed prior HEAD:
  `python -X utf8=0 -B -m pytest -q tests/test_catalog.py::test_profiles_exclusion_snapshot_and_revision`.
  Verified `utf8_mode=0`, locale `cp1252`; **2 failed**, same exact mismatch
  reason as hosted CI (exit 1, 3.69s). This is the pre-fix/old-decoder control.
- After correction:
  same command, **2 passed** (LF and CRLF, exit 0, 4.75s), each with the
  actual positive known-answer and wrong-decoder negative control.
- `python -X utf8=1 -B -m pytest -q tests/test_catalog.py::test_profiles_exclusion_snapshot_and_revision`:
  **2 passed** (exit 0, 4.84s), both locale-independent fixtures.
- `python -X utf8=0 -B -m pytest -q tests/test_catalog.py`:
  **28 passed, 2 skipped** (exit 0, 54.46s). Skips are not credited as passes.
- `python -I -B verification/shared-rule/review-comment-template/check.py`
  and the same command with `-O`: exit 0, identical output to the frozen
  prior `receipt.windows.json`; 560 worlds/4 admissions, FP/FN 0, 17/17
  intended source mutant refusals.
- `python verification/shared-rule/check.py`: exit 0, existing 64 worlds,
  three mutations, 12 profile cases and missing-registration control.
- Existing Ruff 0.17.8
  `ruff check tests/test_catalog.py verification/shared-rule/review-comment-template/check.py`
  and staged Git diff whitespace check: exit 0.

Limits: both checkout-EOL fixtures tested with two UTF-8 mode settings, including
native cp1252. The explicit negative decode is independent of locale, not a
survey of all Windows code pages. No new production behavior or UI change
(screenshot evidence NOT APPLICABLE). No claim of all-file mutation absence
beyond the named synthetic paths/skill check. No full hosted rerun, scanner,
paid API, real configuration, consumer rollout, deploy, or security approval
is established by this local correction.
