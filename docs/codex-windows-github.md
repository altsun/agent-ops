# Codex configuration and GitHub connectivity on Windows

The current [project configuration](../.codex/config.toml) keeps Windows MXC
and `approvals_reviewer = "auto_review"` but no longer defines or selects
`repo-secrets`. The repository therefore no longer denies reads of matching
environment or credential paths by itself. Keep secrets outside the workspace
or enforce equivalent protections separately.

Codex CLI 0.172.0-alpha.2 loaded the old profile and auto-review during the earlier
investigation. A configuration layer that defines `[permissions]` without
`default_permissions` reproduced the feature-override precedence error.
If Work still reports that error, check the configuration layers loaded by
that client and restart it after correcting the layer. The affected Work
layer remains unverified. If Desktop still reports an undefined `repo-secrets`,
check for a stale reference in a client-specific configuration layer; changing
the repository does not change those layers.

## Git conflict recovery

The stash based on `e9dee48` removed the default profile selection. Main
commit `ea76160` kept the selection and added auto-review in the same area.
If applying the stash leaves `.codex/config.toml` unmerged, inspect its
diff and retain the current configuration from main, not the old profile.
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

With the revised project configuration, a fresh app-server thread started
without overrides reported `:workspace` and `auto_review`. Under default
permissions, DNS and Git both exited 1 (`Access is denied` and
`getaddrinfo() thread failed to start`, respectively). With `require_escalated`,
both exited 0: DNS returned `20.6.7.17` and Git read remote `HEAD`. Desktop's
direct creation path still reported a configuration-layer reference to
`repo-secrets`; the successful thread was initialized through app-server.

These observations show a difference between execution sessions, not that
the old profile was the sole cause. The
Windows component responsible for denying DNS and the effect of changing
approval mode in an existing chat remain unverified. Repeat the checks in
a fresh chat when diagnosing recurrence. Keep global Git configuration
out of the diagnosis.
