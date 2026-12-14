# AO-001 offline model-provider prototype (follow-up to #52)

Base for the additive patch: `895db722c7ef1020bce5907b622724136e37bf35`.
For the actual Windows ceremony, retain the parent kit's pinned runtime
`5d6892c436e2e0d2843c4417c08da512acaa9a74` and overlay the kit (including this
folder) as new files. Do not change tracked files in that runtime checkout.
This folder is not a telemetry API, price calculator, installer or replacement
for the parent collector. No API key or upstream model is needed.

## Evidence and upstream compatibility

- [Codex configuration](https://developers.openai.com/codex/config-reference):
  custom provider, `base_url`, Responses wire API, no OpenAI authentication,
  HTTP/SSE (disable WebSocket), zero request and stream retries.
- [IDE configuration](https://developers.openai.com/codex/ide/settings): CLI
  and IDE share configuration layers; actual extension support must still be
  demonstrated using its own process and version. No login or fallback allowed.
- [Hooks](https://developers.openai.com/codex/hooks): `PostModelRequest` gives
  status and optional attempt usage; it is diagnostic, not a security boundary.
- [Upstream SDK mock](https://github.com/openai/codex/blob/main/sdk/python/tests/app_server_harness.py):
  HTTP Responses SSE, output items and completion usage.
- [Upstream originator implementation](https://github.com/openai/codex/blob/main/codex-rs/login/src/auth/default_client.rs):
  exact `codex_cli_rs` and `codex_vscode` values. Only those two are accepted by
  this prototype. Other versions/values are BLOCKED until explicitly reviewed.
- Existing `scripts/probe-codex-callback.py`, `docs/probe-codex-callback.md`
  and `tests/fixtures/codex-post-model-request.json` at the patch base document
  a prior CLI probe and synthetic usage. Preserve its key finding: turn ID and
  client request ID are not unique attempt IDs. Prior CLI 0.167.0 evidence is
  historical, not evidence for the current Windows build or VS Code.

## Design

Each of the four parent cases gets two independent *closed* attempt directories.
A directory is created exclusively with a random attempt ID and the parent's
pseudonymous case ID. One server instance binds only to IPv4 loopback on an
OS-chosen port. It emits a fixed harmless assistant message and completion usage
from the existing synthetic probe: 12000 input, 8000 cache read, 0 cache write,
2500 output, 1000 reasoning, 14500 total. It returns no tool calls. `/v1/models`
is a minimal discovery response. A completed, well-formed, body-free, credential-free
`GET /v1/models` is explicitly not a model attempt; one successful Responses
exchange can coexist with discovery. Both routes reject parser-marked header
defects, folded/control-bearing fields, and any occurrence of authorization,
proxy authorization or transfer encoding (even empty or repeated). A model
request needs exactly one decimal body length in range and one recognized
originator. Every other observed request line is
counted once, even when the HTTP parser or dispatcher rejects it before any
method handler runs. Predispatch rejection uses a generic non-completed record
(status 400 as an evidence category, not an assertion about the wire code).
A second counted request, wrong model, wrong originator, credential-bearing
request, incomplete stream or malformed request blocks the window. Idle
connections or bytes the server never reads as a request line are not inferred
to be requests; the operator must still confirm isolation and completeness.
No forwarding or redirects.

The provider records sanitized request/response identities, outcome, ordinal,
originator class and usage, never HTTP bodies or headers. It has no code that
invokes or fabricates receiver callbacks. The optional acceptance-only receiver
wrapper independently records a unique start/finish pair and forwards the exact
stdin bytes once to the single preapproved `agentops-capture.exe codex` receiver.
It does not use the network, read provider request records, or manufacture usage.
Before forwarding, it checks that CODEX_HOME and AGENTOPS_DATA_DIR point to the
same disposable case and that config.json specifies test plus a loopback HTTP API.
It logs no prompt, response, personal path, raw identity or credential. Keep
capture fail-open; the *acceptance verdict*, not the Codex turn, fails closed.
The wrapper is bounded (4 MB); an oversized callback is unsupported and blocks
acceptance. It is not a production replacement for the native capture command.

The attempt gate requires exactly one counted request (a completed Responses
exchange), one completed receiver
invocation, matching full synthetic usage, a closed server window, and separately
reviewed effective hooks, isolation and actual client identity. Use one fresh
client turn/process/window for each attempt. Do not infer mapping from equal token
counts, wall-clock proximity, shared turn ID or client request ID. `originator`
is a useful observed field, not proof of process identity: the operator must
independently witness the actual executable/extension and receiver process.
Each attempt is intentionally isolated so equal payloads remain distinct.

The suite gate calls the unchanged #52 verifier first (checksums, SQL, outbox,
per-attempt event delta, cost, reboot/logon, scheduler, retry and cleanup), then
joins all 8 independently reviewed traces to the exact parent observations. It
rejects cross-case/phase identity reuse and any fixture/native mixing. The
synthetic model is not a real tariff: use `unpriced` or `unsupported` with null
amount only, after inspecting the test pricing setup. Unknown usage blocks this
specific positive test, and is never substituted with zero. The legacy verifier
remains a structural check only; this additional gate is mandatory for the
provider-backed acceptance route. Neither can authenticate operator assertions.

## Portable checks (no external services)

From this directory, Python 3.12+ (stdlib only):

```powershell
python test_provider.py
python formal.py
```

The first exercises a real loopback HTTP socket and synthetic callback input,
including duplicate, wrong-origin, invalid, missing and mismatched observations.
The second exhaustively enumerates a bounded state model (0..2 requests and
callbacks, independent evidence gates), finds witnesses for eight omitted guards,
and checks 1024 concrete evidence vectors with the real gate. It also checks
all 820 traces of up to three synthetic parser outcomes against the actual
handler accounting, independently deriving the expected ordinals and completion
flags; a negative control drops a pre-dispatch rejection and must disagree.
The parsed-header model checks 648 vectors across route, parser status,
credential/encoding presence or ambiguity, and body-length framing. Five
weakened-policy controls must disagree with the independent model.
This finite check does not prove socket/parser behavior for every malformed byte
sequence, the whole Codex runtime, or Windows behavior. It uses fixture mode only.

On a real checkout containing the parent kit, additionally run the integration
check `python test_parent_integration.py`. This uses the existing #52 fixture
builder and verifier, never Windows or PostgreSQL. No new CI workflow is added.

## Native procedure: NOT run by this patch

Only after explicit approval of the #52 native ceremony. Use an offline disposable
Windows VM/account with the actual installed Windows CLI and separate preinstalled
VS Code extension, a synthetic project, a fresh Codex home and test-only Agent Ops
data. Deny all external egress at VM/OS level before launching any client; verify
the boundary independently. No real credentials, credential helpers, inherited
proxies, originator overrides, managed-policy bypass, MCP servers or other agents.
Do not weaken enterprise policy to make a client work. If required sign-in,
managed policy, discovery or provider configuration fails, leave the surface
BLOCKED. The mock cannot prevent an unrelated client from trying another URL;
network isolation is mandatory, not a flag or a claim made by the mock.

After collecting the parent `plan` and `baseline`, choose an unused private
owner-only directory under the case (no symlinks/reparse points). Read just the
HMAC case ID from `private/state.json`; do not export that state file or suite key.
For each attempt, use a separate terminal for the provider:

```powershell
$caseId = (Get-Content -Raw "$case\private\state.json" | ConvertFrom-Json).evidence.case_id
python "$kit\offline-provider\provider.py" "$case\private\provider-attempt1" `
  --case-id $caseId --surface cli --recovery reboot --phase attempt1 --mode operator_observation
```

The server prints a config candidate. It never writes a Codex config or installs
a hook/task. An authorized operator may review/merge the candidate in the fresh
case Codex home only, using the exact returned port. Preserve other approved
settings, test paths and hook trust review. The model name is `agentops-offline-model`.
Record actual CLI/extension/host versions via the parent kit. Close any previous
client processes before changing the config or starting another window. For CLI,
use the real pinned installed binary with `codex exec --ephemeral --sandbox read-only`
from the synthetic project, after verifying effective configuration and trust.
Send one fixed harmless prompt such as `Reply OK.`; never use a real repository
or prompt. Do not use a trust-bypass flag. For VS Code, use the real extension UI
in a separate local Windows process/profile with the approved isolated CODEX_HOME,
preinstalled extension and independent user-data directory. Confirm it is local,
not WSL, remote, cloud or a pre-existing VS Code process that inherited another
home. Send one new chat prompt in the extension. `codex.exe` launched from the
VS Code terminal is CLI evidence, not IDE evidence. Do not spoof originator.

Only in the separately approved manual hook setup from #52, the one effective
PostModelRequest receiver can be a wrapper around the exact existing receiver:

```text
<absolute isolated python.exe> <absolute kit path>/offline-provider/receiver.py <absolute attempt directory> --receiver <absolute pinned .venv/Scripts/agentops-capture.exe>
```

This is a command *candidate*, not an installer. Review Windows quoting, the
existing receiver timeout and hook trust using the actual client `/hooks` screen.
Do not add a second PostModelRequest hook alongside it. Preserve other lifecycle
receivers; keep `CODEX_HOME` and `AGENTOPS_DATA_DIR` set to the same isolated case.
The wrapper writes separate start/finish markers, but process/receiver count is
also reviewed independently; any unobserved process, late callback, timeout,
write failure or unexpected trace blocks the run. A fresh case should be used
if the original state/observations cannot be recovered consistently.

After the turn and receiver have finished, close the client, review the independent
process trace, stop the provider with Ctrl+C (normal stop writes the count seal),
and copy `review.template.json` to `review.json` inside the attempt directory.
Copy the exact binding from `binding.json`. Only set flags for actually witnessed
conditions; record effective receiver counts and expected unpriced/unsupported
status. Do not set flags merely because a test ran. Generate the parent observation:

```powershell
python "$kit\offline-provider\gate.py" observation `
  "$case\private\provider-attempt1" "$case\attempt1.json"
```

Only a consistent and reviewed attempt generates the original #52 observation
format. A nonzero exit or missing output means BLOCKED. Then use the existing
`Collect-Windows.ps1` attempt1 phase with that observation. Repeat with a fresh
server and `provider-attempt2`, `--phase attempt2`, then collect attempt2.
Keep both private trace directories; do not export raw OS process logs or data.
Complete the remaining #52 backlog, reboot/logon, scheduled retry, SQL and cleanup
phases exactly as documented. Restore the original isolated config and hooks for
parent fingerprint verification. If the approved setup cannot make this wrapper
compatible, use an independently reviewed equivalent trace adapter in a separate
patch; do not invent a callback or weaken the verifier.

After all four cases are exported, run the combined gate. Example (PowerShell):

```powershell
$gateArgs = @('suite')
foreach ($name in @('cli-reboot','cli-logon','vscode-reboot','vscode-logon')) {
  $c = Join-Path $suite $name
  $gateArgs += @('--case', (Join-Path $c 'evidence.json'))
  foreach ($phase in @('attempt1','attempt2')) {
    $gateArgs += @('--attempt', (Join-Path $c "private\provider-$phase"))
  }
}
python "$kit\offline-provider\gate.py" @gateArgs
```

Exit 0 in operator mode means `PROVIDER_EVIDENCE_CONSISTENT_REVIEW_REQUIRED` and
`native_attested: false`. It is NOT native approval. Fixture mode requires explicit
`--fixture` and cannot yield a native result. Missing files, mismatches or any
ambiguous source return exit 1/BLOCKED. Review evidence independently, including
native process/egress, exact versions, all four scheduler recovery paths and
SQL, before closing AO-001. Hashes detect inconsistency, not malicious fabrication;
private logs and operator assertions are not cryptographic attestations. Delete
disposable artifacts after reviewed export per parent kit. No production access,
real paid model, installation, scheduler dispatch, push or merge is performed here.
