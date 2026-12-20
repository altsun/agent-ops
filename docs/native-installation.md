# Native installation release gates

No Codex hooks or trust settings were changed by this implementation. A separately
owned DeepSeek Harness polling task can be installed explicitly (see below).
Native CLI and VS Code usage mapping remains unverified; unknown usage stays null.
The official hook contract does not establish inner token field semantics sufficiently
to guess a mapper: https://learn.chatgpt.com/docs/hooks (checked 2026-11-08).

First verify exact binary/surface versions and collect a sanitized native callback
with checksum. Verify attempt boundaries, cache/input and reasoning/output subsets
and trusted callback execution independently for CLI and VS Code. A version probe
does not prove compatibility. Do not install until that review is complete.

```powershell
uv run agentops hooks probe C:/absolute/path/codex.exe
uv run agentops hooks plan C:/selected/codex-home/hooks.json C:/installed/agentops-capture.exe ./hooks-candidate.json
uv run agentops hooks install C:/selected/codex-home C:/installed/agentops-capture.exe
uv run agentops scheduler plan C:/installed/agentops.exe ./sync-task.xml
uv run agentops scheduler install C:/installed/agentops.exe
```

Installation commands preview by default. `--no-dry-run` is an explicit install
operation: use only with permission for the selected machine/scope. Choose the
correct Codex home for that execution environment; review other active global,
project and inline hook sources to prevent duplicate receivers. Automatic discovery
and deduplication across all native config layers is not yet verified. The installer
merges only its owned hooks.json groups, writes backups and refuses modified owned
groups. It never modifies config.toml or native trust state. The exact definitions
still require native `/hooks` review. Diagnostics must be read independently of
installed/trusted/observed status; `doctor` conservatively reports unverified.

The Windows scheduler script uses an owner-account interactive token, least
privilege, a device-specific task name, ownership description, five-minute repeat,
two-minute execution limit and IgnoreNew to avoid overlapping scheduled instances.
It contains no token or password. Empty queues make no HTTP requests. Native task
registration and automatic execution have not been run; preview/script unit tests
are not an OS scheduler smoke test. Interactive-token tasks require an owner login.

```powershell
uv run agentops scheduler status
uv run agentops scheduler uninstall
uv run agentops hooks uninstall C:/selected/codex-home
```

Uninstall previews by default; apply only with explicit `--no-dry-run`. Task operations
refuse another owner's task description. Hook uninstall removes only unchanged owned
groups and keeps user handlers. Windows/WSL use separate device IDs and local stores.
No macOS scheduler support is claimed.

## DeepSeek Harness polling task

`agentops scheduler install-dsh` is a separate, opt-in Windows owner task for
`import-dsh` (v4 DSH session logs only). It is not the Codex sync task and does
not install hooks or change trust. Preview is the default; apply only with
explicit permission to register the task for the signed-in user:

```powershell
uv run agentops scheduler install-dsh C:/installed/agentops.exe `
  --sessions-root C:/Users/you/.dsh/sessions `
  --data-dir C:/path/to/initialized/agentops-data `
  --node "C:/Program Files/nodejs/node.exe"
uv run agentops scheduler install-dsh C:/installed/agentops.exe `
  --sessions-root C:/Users/you/.dsh/sessions `
  --data-dir C:/path/to/initialized/agentops-data `
  --node "C:/Program Files/nodejs/node.exe" --no-dry-run
uv run agentops scheduler status-dsh --data-dir C:/path/to/initialized/agentops-data
uv run agentops scheduler uninstall-dsh --data-dir C:/path/to/initialized/agentops-data --no-dry-run
```

The task is named `agent-ops-dsh-<device-id>` with owned description
`agent-ops managed dsh import <device-id>`. It runs hidden via the installed
`pythonw.exe -m agentops.background`, repeats every five minutes with
`IgnoreNew`, `StartWhenAvailable` and a four-minute limit, under the current
owner's interactive token and least privilege. Its explicit environment sets
`AGENTOPS_DATA_DIR` to `--data-dir`; arguments run `import-dsh --root
<sessions-root> [--node <node.exe>]`. It reads local logs only and performs no
network call, so central upload still needs configured credentials and a sync
task or explicit `telemetry sync --once`. Interactive-token tasks require the
owner to be logged on; reboot/logon behavior is not covered by the one-shot
trigger smoke check.
