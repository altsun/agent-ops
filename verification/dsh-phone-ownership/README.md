# DSH phone-store ownership

**L3 (concurrency and data integrity).** One cooperating launcher per local phone
store. Reservation must precede all preparation/mirroring and hold through Host
teardown. A contender must not write. Normal confirmed shutdown permits a new
owner; uncertain shutdown leaves a reservation and fails closed.

```sh
uv sync --locked
uv run --no-sync python -B verification/dsh-phone-ownership/check.py
uv run --no-sync python -B verification/dsh-phone-ownership/check-mutants.py
uv run --no-sync pytest -q tests/test_dsh_qr.py
```

The independent oracle is a state table with one abstract owner, no owner, or
an orphan. It does not use paths, file contents, JSON, or the reservation
implementation. The checker compared 1,296 complete length-four schedules
(5,184 transitions) with the production filesystem helper. All five outcomes
were reachable. Separate OS subprocess witnesses confirmed that contention is
refused, normal release admits a new launcher, and uncertainty blocks a new
launcher. Two disposable, source-level mutants were rejected: nonexclusive
creation and dropping an uncertain reservation. The CLI fixture uses synthetic
stores and fake Host/transport objects to check write ordering, unchanged owner
data during contention and ownership through teardown; it does not start DSH.

Linux CPython 3.12.16: model, mutants, and all 45 QR tests passed. Native Windows
and a real DSH Host were not run locally; ordinary Windows CI tests the CLI
with synthetic objects. Guarantee is for cooperating launchers on a local
filesystem with exclusive directory creation. Stop older or manually launched
Hosts first. We do not claim filesystem security against other writers, nor
prove that an unmanaged descendant can never outlive its tracked process; see
the runbook for a stale reservation. No credentials or actual workspace data
are used by these checks.
