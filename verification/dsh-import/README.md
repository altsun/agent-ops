# DeepSeek Harness import bounded verification

Run from the repository root:

```powershell
uv run python verification/dsh-import/check.py
```

`check.py` is the risk-based L3 formal-verification companion to the offline DSH
import and its opt-in Windows polling task. It uses finite/exhaustive bounded
model checking, an independent relational oracle, non-vacuity witnesses and
targeted mutation negative controls. It is **not** an unbounded proof of the
Python, Node, SQLite or PowerShell implementations; the integration tests and
Windows smoke evidence in [validation](../../docs/validation.md) cover those
interfaces.

## 1. Token normalization model

Specification (from the installed DeepSeek Harness `0.3.0-rc.4` `TokenUsage`
JSDoc and `dsh-token-meter` turn-usage rules): DSH
`inputTokens`/`cacheReadTokens`/`cacheWriteTokens` are disjoint prompt buckets,
`outputTokens` is output, optional `reasoningTokens` is an output subset, and
optional `totalTokens` is the exact full-call total. Canonical
`input_tokens` must be the complete prompt. A mapping returns `None` unless
exactly one complete prompt is supported by every authoritative value present:

- every present counter is an integer in `[0, 2^53 - 1]`;
- `reasoningTokens <= outputTokens` when reasoning is present;
- the known prompt sum does not overflow;
- when `totalTokens` is present, `totalTokens - outputTokens` is non-negative
  and at least the known prompt; if both cache buckets are present it equals
  the known prompt exactly;
- without `totalTokens`, both cache buckets must be present to derive it, and
  the derived total must not overflow;
- absent cache fields remain `null` (unknown), never zero.

The oracle is written as a set of candidate complete prompts: it adds
`totalTokens - outputTokens` when a total exists, adds the cache sum when both
cache buckets exist, and accepts only a singleton candidate satisfying the
range and lower-bound constraints. It does not call the implementation, copy
its branches, or derive expected values from its output. The implementation is
the Python `map_dsh_usage`; both are compared on every generated input.

Bounds and cases: `inputTokens` and `outputTokens` range over
`{0, 1, 2, 3, MAX-1, MAX}`; each optional cache/reasoning field ranges over
`None` plus those six values; `totalTokens` ranges over
`{None, 0..6, MAX-1, MAX}`. That is 123,480 exhaustive bounded combinations,
plus invalid-type/range representatives on every field and missing required
counters: **123,532 inputs**.

Assumptions and limits: integer inputs are piecewise arithmetic, and the small
plus `MAX` boundary representatives exercise equality, inequality and overflow
boundaries; this is bounded model checking, not a proof over all 64-bit values.
The model covers the pure decision function, not Node serialization or the
storage layer.

Independent oracle result: **0 mismatches**.

Mutation/negative controls (each mutant is evaluated on all bounded inputs and
must be rejected; zero survivors):

| Mutant | Result |
|---|---|
| treat missing cache read as zero | rejected: 1,355 counterexamples |
| ignore inconsistent `totalTokens` | rejected: 8,116 counterexamples |
| allow reasoning greater than output | rejected: 4,318 counterexamples |
| ignore non-zero cache writes | rejected: 4,512 counterexamples |

Non-vacuity witnesses: complete buckets with total accepted (`input 3099`,
`cache read 14080`, `output 153`, total `17332` -> canonical input `17179`);
total with an unknown cache bucket accepted with that bucket `null`; all-zero
usage accepted; `MAX-1` prompt + `MAX` total boundary accepted; inconsistent
total, reasoning-over-output and insufficient-cache/no-total cases rejected as
unknown.

## 2. Idempotent replay model

Finite state: up to two source records `{A, B}`, each absent or first captured
with content variant `{v0, v1}` and capture-time variant `{0, 1}`. Actions are
all 8 `(record, content, capture-time)` imports. The abstract transition mirrors
the existing-payload branch of `import_dsh_sessions`: first capture inserts;
same content (ignoring `captured_at`) is a duplicate that leaves state
unchanged; different content for the same stable ID is a conflict that leaves
state unchanged.

The full state space is explored to closure from the empty outbox: **25
reachable abstract states**, 8 actions, 200 explored state/action pairs. For
every transition the checker verifies no duplicate source record, existing
records are never changed/removed, duplicate and conflict outcomes preserve
state, and a new capture adds exactly the observed payload without losing
unrelated records. The script also requires all three outcomes `captured`,
`duplicate`, `conflict` to be observed and checks explicit path witnesses.

Assumptions: the production code's deterministic UUIDv5 event ID depends only
on device/session/sequence, and its duplicate comparison ignores `captured_at`
as modeled. The real SQLite outbox tests in `tests/test_dsh_import.py` cover
that branch end to end. The model does not prove filesystem/process crash
behavior or concurrency; those are outside this change.

Mutation controls (all rejected, none survived): overwrite capture time on
duplicate (counterexample `existing_record_changed`), overwrite content on
conflict (`existing_record_changed`), and create a new row for a duplicate
(`duplicate_source_record`).

## 3. Scheduler ownership model

Finite state: three task states `{absent, owned, foreign}` and five operations
`{preview_install, apply_install, preview_uninstall, apply_uninstall, status}`,
so all **15 state/operation pairs** are enumerated.

Properties verified for every pair: a foreign task is never modified or
removed; non-preview operations on a foreign task are refused; preview leaves
state unchanged; installing on absent/owned yields owned; uninstalling
absent/owned yields absent; status leaves state unchanged. Reachable witnesses
exist for every state and for install idempotence, uninstall, status, preview,
foreign refusal of install and uninstall, and unowned-description rejection.
The model's shared assumption with the implementation is the PowerShell
ownership guard currently embedded in `task_script`/`dsh_task_script`; the real
Windows registration/trigger smoke is recorded in `docs/validation.md`.

Mutation controls (all rejected, none survived): remove the ownership guard
(counterexample `foreign/apply_install`) and let a preview mutate task state
(counterexample `absent/preview_install`).

## Artifacts and scope

- Checker: `verification/dsh-import/check.py`; it prints PASS lines for every
  model, control and witness and exits non-zero on any assertion failure.
- CI wrapper: `tests/test_dsh_verification.py` runs the checker as a subprocess
  in the normal Python test suite so stale evidence fails closed.
- These bounded models verify decision/transition logic; they do not replace
  the existing independent DSH oracle tests, real Node zstd reader tests,
  SQLite integration tests, the Windows Task Scheduler smoke check, or the
  Task Scheduler and background launcher unit tests. No unbounded formal proof
  or proof-assistant certificate is claimed.
