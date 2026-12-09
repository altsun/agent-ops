# Native Codex delivery acceptance / Nghiệm thu luồng Codex

AO-001, first pass. No production behavior, hook configuration, scheduled task
or deployment changes. Two different guarantees must stay separate:

- **Delivery retry:** one persisted event ID contributes to SQL usage and cost
  at most once, even if the process loses its ACK and reopens SQLite. The outbox
  must not mark an event acknowledged before the server commits it.
- **Capture identity:** separate callbacks get separate IDs. For the observed
  payload shape with no stable attempt identity, identical callbacks could mean
  one attempt delivered twice or two real attempts. The collector cannot tell
  those apart from the payload alone. Do not deduplicate by turn, timestamp,
  token counts or payload fingerprint. Record a duplicate receiver setup as a
  failed native acceptance criterion, not as evidence of transport failure.

## Rerun offline

```sh
uv run python verification/native-acceptance/check.py
uv run pytest -m "not e2e" tests/test_native_acceptance.py tests/test_codex_callback_replay.py tests/test_recovery.py tests/test_scheduler.py
# With a disposable local PostgreSQL database ending in _test and ENVIRONMENT=test:
npm run test:e2e
```

The first command explores **36 states and 96 transitions** for two durable
events, identity-preserving delivery, lease expiry/restart and ACK loss.
It checks safety and reachability of a drained queue once failures stop (not a
latency guarantee). **Three deliberately broken transitions** are rejected:
double-counting retries, acknowledging before commit, and treating an abandoned
lease as delivered. Six decisions exhaust the observable ambiguity of a pair
with no attempt ID. This models a finite state space, not the OS scheduler,
arbitrary concurrency or actual callback-generation semantics. The checker
also tests 16 literal privacy-marker cases (ASCII, Unicode, Windows
backslashes, nested values and keys, and absent markers) plus an old-check
negative control per escaped path variant. Matching the same JSON encoding
on both sides detects the complete literal path, not transformed or partial
paths; this is a fixture assertion, not a general privacy audit.

The real regression uses the existing synthetic CLI-shaped callback, invokes
the capture entry point twice on identical input, reopens the real SQLite
outbox, and compares real API/SQL usage and cost before and after replaying
the two original IDs. The report uses example rates only. A separate portable
test checks fail-open capture on malformed input without disturbing the existing
queue. These tests do not invoke VS Code or Codex, and cannot prove native
restart/logon, network recovery on a real device, or billing correctness.

Local evidence on Linux: Python 3.12, Node.js 24, and a disposable loopback
PostgreSQL 17.4. The client suite passed 480 tests (four existing skips);
three E2E and 49 TypeScript tests passed, along with lint, type checks and
build. This sandbox used `node --import tsx scripts/run-e2e.ts` after schema
generation to avoid the tsx CLI's Unix-socket wrapper; both invoke the same
E2E runner.

## Native acceptance still pending / Còn chờ chạy trên Windows thật

After Dương approves the selected test account and machine, use isolated
data/config roots and the existing synthetic test endpoint. Keep real provider
credentials, prompts, paths, production database and global hooks out of the
test. See [native installation gates](../../docs/native-installation.md).

| Case | Required evidence |
| --- | --- |
| CLI and VS Code separately | Record the actual client/version, receiver count per synthetic attempt, event IDs and usage semantics. Each surface must pass independently. |
| Reboot, logoff/logon | With a backlog already persisted, verify automatic sync after the owner logs back in; no claim of delivery before logon for an interactive-token task. Do not use manual sync to make the case pass. |
| Offline, then recover | Queue survives restart; IDs stay the same; SQL sees one contribution per ID after recovery. Record elapsed time after logon/connection returns. |
| Global/user/project hook overlap | Inspect effective hook registrations without changing them. Verify one receiver for an attempt on each tested surface. If multiple receivers fire or there is no reliable attempt identity, report the blocker; do not coalesce events. |
| Cleanup | Verify any rehearsal registration and test files are removed without changing the user's existing hook/task. |

**Tiếng Việt:** Đã tách chống cộng trùng do **gửi lại cùng event ID** khỏi
việc một request bị nhiều hook thu hai lần. Với payload không có attempt ID
đáng tin cậy, hai tình huống không phân biệt được; không dùng hash hoặc số token
để gộp. Mô hình và test ngoại tuyến dùng dữ liệu giả. Chưa nghiệm thu CLI,
VS Code, reboot/logon hay hành vi lịch tác vụ trên máy Windows thật.
