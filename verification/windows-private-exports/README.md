# Windows private JSONL publication (candidate) / Kiểm chứng Windows

**Evidence status:** Windows native acceptance **NOT RUN** in the Linux authoring
environment. Do not interpret `FIXTURE_ONLY` or `POSIX_FIXTURE_ONLY` as evidence
of NTFS behavior. No production, live telemetry, credentials, API or DB access.

## Contract and threat model

- On Windows both exporters call the same native backend. The Node script uses
  an explicitly selected trusted absolute `python.exe` (`AGENTOPS_WINDOWS_PYTHON`),
  a local pipe, isolated Python startup, and no inherited database credentials.
  Python CLI uses the same class in-process. No fallback to `open` or `chmod`.
- Direct fixed local NTFS volume only. Reject UNC, mapped/substituted drives,
  alternate data streams, device names, ambiguous components, directory reparse
  points, null/unsupported ACLs, unknown ACE types, and unsafe directories.
- Inspect each ancestor by handle and hold it without delete sharing. Ancestors
  may grant ordinary traversal/list rights or creation of other directory entries;
  untrusted mutation of the checked directory, delete-child or security control is
  rejected. The immediate parent must have no effective untrusted allow ACE.
- Trust the current process user, SYSTEM, built-in Administrators and Windows
  TrustedInstaller for directory control. File DACL is exactly one explicit
  current-user full-control ACE with protected inheritance and current-user owner.
  `CreateFileW(CREATE_NEW)` supplies that descriptor atomically. Verify by handle
  before writing, and again before publication. One link, regular non-reparse file.
- Flush, then `SetFileInformationByHandle(FileRenameInfo, replace=false)`. A
  pre-existing final path (including hard links/reparse points) is not followed or
  overwritten. On prepublication failure, mark only our open handle for deletion.
  A crash/failed disposition can leave an owner-only stage; never erase an unknown
  path. An error after rename is ambiguous completion, not permission to replace.
- Threat model: ordinary different local principals on an uncompromised Windows
  system; assumes no previously obtained unauthorized directory mutation handles,
  no concurrent changes by trusted principals, and trusted interpreter/repository.
  Same-user malware, administrators/privileges, backup agents, kernel/filter
  drivers, drive remapping by trusted users, offline disk access and filesystem
  bugs are not covered. No proof against arbitrary Windows namespace races.
  Conservative ACL policy may refuse legitimate Windows folders: choose a new
  private location rather than weakening checks. Do not use on network/cloud FS.
- POSIX code retains PR #55 mode, exclusive link and cleanup semantics. Existing
  JSONL and local SQLite backup/redirected stdout are unchanged.

## Bounded formal verification (offline)

```powershell
python verification/windows-private-exports/model.py
```

The actual pure policy functions are compared with independent bit-by-bit
oracles over 6,528 directory-policy and 63 file-policy cases. Eleven path
examples are checked. An abstract transition system explores all 256 Boolean
combinations of trusted directory, ACL, reparse point, link count, flush,
explicit commit, collision and failure. It checks safety before writing and
nonreplacement/commit/flush/failure before publication. Six deliberately weakened
controls must fail (directory policy, protected DACL, write-before-ACL,
EOF-as-commit, replacement, multiple links). This is bounded model checking;
the transition model is not a refinement proof of Win32 calls.

The verifier also executes the repository's actual Windows management bridge
function against a symbolic writer (stdlib-only AST extraction) and an
independent failure-precedence oracle. All 128 traces check that an admission
failure exposes no writer, that write or report failure cannot publish, and
that one publish is attempted only after the body completes, before closing
the stage. Three bridge mutations must fail: early publish, publish in a
finally block, and omission of publish. On Linux all 128 bridge cases and all
nine total controls passed; the model says nothing about OS-level ACL decisions.

## Regression fixtures

```sh
python verification/windows-private-exports/exercise.py --posix-fixture
uv run python verification/private-exports/check.py
```

The first command runs 3 Python and 4 Node scenarios with mock HTTP/SQL and
synthetic events. In partial source checkouts it explicitly stubs project imports;
it does not prove actual event validation. The second is the original #55 suite,
requiring the complete checkout and dependencies. Node 22.12+ with type stripping
and Python 3.12+ required; Node 24 recommended for consistency with #55.

The generic pytest test `test_paginated_export_checksum_and_ids` exercises the
real backend on POSIX, and a separate platform-neutral fixture exercises the
Windows routing branch with an in-memory writer and an exclusive synthetic-file
publish in `tmp_path`. Both fixtures check paginated
JSONL, cursor and checksum semantics, no early publication, and no replacement.
This substitution is test-only; it is **not** evidence of native ACL behavior.

GitHub Actions run [48992716924](https://github.com/altsun/agent-ops/actions/runs/48992716924)
rejected its inherited pytest temp-directory chain with
`windows_export_unsafe_directory`. That is a real compatibility limit of the
conservative production policy, not a flaky test or permission to relax it.
A Windows user needs a destination whose full local NTFS path meets the
policy. Passing the generic pytest test neither validates that runner's temp
directory nor satisfies the native acceptance gate.

## Native NTFS acceptance (not executed by author)

From a full trusted checkout with installed Python dependencies and local Node:

```powershell
$python = (Resolve-Path .venv\Scripts\python.exe).Path
.\verification\windows-private-exports\run.ps1 -Python $python -Node node
```

A unique empty fixture directory is created under LocalAppData (or explicitly
chosen `-Parent`); ACLs are changed only inside that new directory. No admin
rights, network, installed hook or scheduled task required. If the parent is
rejected by the policy, use a new trusted local NTFS location; do not modify
existing ACLs to make the test green. The script removes its junction and fixture
root on normal exit. On interruption, inspect and remove only that unique fixture.

Native harness uses the real Python exporter with canonical synthetic event and
mock report reader, and real Node backup with a local `pg` stub. An independent
PowerShell ACL observer checks staging before first event/DB query, midstream,
and final file. It checks data/digest, failure cleanup, destination race, existing
hard link, inherited ACL negative control, unsafe leaf and ancestor, junction,
explicit pipe commit vs EOF/malformed packets, and attempts a second live stage
hard link (reports OS refusal separately from application rejection). A false
success, missing ACL observation, missing junction support or unexpected failure
must exit nonzero. The native result proves only the exercised NTFS cases, not
access by another OS account. For stronger acceptance, run an independent
standard-user access-denial test in a disposable Windows VM under two synthetic
accounts; no account creation or ACL changes to real data are automated here.

Expected result after all native checks: `NATIVE_FILESYSTEM_SYNTHETIC_PASS`.
Record Windows build, NTFS volume, Python and Node versions, result and patch SHA;
no absolute personal paths, SIDs, real telemetry or secrets in PR evidence.

### Authoring evidence

Linux Python 3.13.5 / Node 22.16.0: `model.py` and `exercise.py --posix-fixture`
passed. The native harness was not run. Full repository pytest/Ruff/mypy and TS
project typecheck were not run because the complete checkout and pinned dev
packages are unavailable. Verify them before push/merge. This patch is based on
main `d6aca83f6c25948bc15d1b5624b015e3370669a8`; three edited originals were
verified by exact Git blob hash against the GitHub connector.

### Preflight and independent fixture receipts

Run `PYTHONPATH=src python verification/windows-private-exports/check-preflight.py`.
The 24 path cases preserve ordinary drive-absolute file paths and reject
directory-form strings before normalization. Staging names remain short,
same-directory, and distinct from the final filename even in a mocked name
collision. The preflight fails closed on existing/inaccessible targets and
allows a known missing target. It is an early exit only: CREATE_NEW, handle
ACL checks, and the final non-replacing publish remain mandatory.

The simulated Node server records start/success pairs separately from the
backup exit status. Required witnesses must include the intended failure
point and no unfinished ACL check. Negative controls reject a missing
milestone, a failed/misordered inspection, and source activity after an
early rejection. Python's fixture also counts completed observations.
The bounded checker and the POSIX fixture (3 Python and 4 Node scenarios)
passed. They do not establish native Windows ACL or filesystem behavior;
run the existing native acceptance harness separately before merge.
