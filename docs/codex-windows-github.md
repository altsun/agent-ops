# Codex configuration and GitHub connectivity on Windows

Keep `default_permissions = "repo-secrets"` and
`approvals_reviewer = "auto_review"` above the first table in
[`.codex/config.toml`](https://github.com/altsun/agent-ops/blob/ea7616090434f3c56963d5253063b0d721441331/.codex/config.toml). The first setting selects the
profile that denies reads of matching environment and credential paths. The
second selects the reviewer for eligible approval requests. The profile
requires the Windows MXC backend.

Codex CLI 0.172.0-alpha.2 loaded both settings together during the earlier
investigation. A configuration layer that defines `[permissions]` without
`default_permissions` reproduced the feature-override precedence error.
If Work still reports that error, check the configuration layers loaded by
that client and restart it after correcting the layer. The affected Work
layer remains unverified.

## Git conflict recovery

The stash based on `e9dee48` removed the default profile selection. Main
commit `ea76160` kept the selection and added auto-review in the same area.
If applying the stash leaves `.codex/config.toml` unmerged, inspect its
diff and retain both settings and the current permission rules from main.
Stage the resolved file with `git add -- .codex/config.toml` and verify that
`git diff --name-only --diff-filter=U` prints nothing. Check the stash for
other changes before considering any cleanup.

## Read-only connectivity checks

Run these from the repository root. The Git ownership exception applies to
this invocation only.

```powershell
Resolve-DnsName github.com -Type A -DnsOnly
curl.exe -I --max-time 10 https://github.com
$repoPath = (Get-Location).Path.Replace('\', '/')
git -c "safe.directory=$repoPath" ls-remote origin HEAD
```

On December 4, 2026, both default and escalated execution in the affected
session returned DNS `Access is denied`, curl exit code 6, and Git
`getaddrinfo() thread failed to start`. DNS failed before HTTPS or GitHub
authentication. An earlier comparison reproduced the same failure from a
different repository directory in the affected chat. A separate project
chat succeeded with escalation. A fresh agent-ops chat failed under default
execution and resolved DNS and read GitHub HEAD under escalation, before
the repository added the explicit reviewer setting.

These observations show a difference between execution sessions. The
Windows component responsible for denying DNS and the effect of changing
approval mode in an existing chat remain unverified. Repeat the checks in
a fresh chat when diagnosing recurrence. Keep global Git configuration
out of the diagnosis.
