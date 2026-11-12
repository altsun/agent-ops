---
name: codex-setup-refresh-fix
description: Diagnose and repair Codex Windows execution failures containing "setup refresh had errors", "helper_unknown_error", or "Failed to create unified exec process". Use for local helper and sandbox setup failures, not application build errors or API authentication failures.
---

# Fix Codex setup refresh

Restore execution under the existing permission profile. Treat `setup refresh had errors` as a wrapper error: do not assume a single root cause. Respond in the user's language.

## Establish the failing boundary

- Identify the affected surface (desktop app, CLI, IDE), OS, installed version, and the failing tool. Use available local metadata; do not install another Codex distribution just to obtain a version.
- Run one harmless command through the failing execution tool, for example PowerShell `Get-Location`. A failure before process creation points to the helper/setup layer, not repository code. If it succeeds, retry the original harmless operation and investigate its actual error.
- Resolve `CODEX_HOME` from the environment, falling back to the current user's `.codex` directory. Inspect a bounded tail of `.sandbox/sandbox.log` if present, and the affected app's setup/runtime log if discoverable. Correlate the failure timestamp and identify the first underlying error, target component, and OS error code. A missing log is not proof of a healthy setup.
- Do not dump configuration, process command lines, environment variables, session transcripts, prompts, responses, or credentials. Exclude denied paths and redact personal paths from reports. Read only relevant non-secret configuration fields when needed.
- If the execution helper itself is broken, do not loop on shell calls. Use another available, authorized diagnostic surface; otherwise give a minimal read-only PowerShell command for the user to run in an external terminal. Do not present that manual handoff as a completed fix.

## Repair only the evidenced cause

| Evidence | Smallest appropriate next action |
| --- | --- |
| Sharing violation / OS error 32 on a runtime file | Identify the owning process using available Windows tooling. Verify its PID, executable path, and relation to the affected Codex runtime. Let active work finish, then close that specific helper or app cleanly and retry. Never kill all Node, Python, or Codex processes. If ownership cannot be established, use a coordinated app restart rather than guessing. |
| Access denied / OS error 5 / ACL validation failure | Inspect permissions on the exact target and effective managed policy. Distinguish an intentional restriction from broken provisioning. Use supported setup repair when indicated; do not grant Everyone access, take ownership recursively, or weaken isolation. |
| Logon failure / OS error 1385 / UAC or enterprise provisioning rejection | Preserve managed policy. Describe the exact logon-right or provisioning failure and use supported administrator/IT setup only with the necessary authorization. |
| Missing runtime binary or incomplete update | Verify the referenced path and installed version. Use the installed app's supported update/repair workflow; never fetch arbitrary binaries, delete the whole OpenAI directory, or reinstall unrelated tools. |
| Missing or moved workspace path | Verify the workspace exists and reopen the correct workspace. Do not rewrite repository files to repair helper setup. |
| No underlying cause established | Collect a short redacted diagnostic excerpt and consult current official guidance. Do not label a speculative action as a confirmed repair. |

Complete reversible diagnostics and targeted repairs already authorized by the user. Before an action interrupts active chats, kills a process, changes ACLs/system provisioning, or requires an app restart, explain the concrete target and impact; obtain authorization if it is not already covered. Do not stop the host of the current chat and then claim to have verified recovery.

Never disable the sandbox, change approval policy, remove denied-read rules, reset user data, delete authentication/configuration, or install global hooks/tasks as a shortcut. Preserve the existing sandbox mode. A different mode is a separately explained user choice, subject to managed policy, not an automatic repair.

## Verify and stop

After each targeted change, retry the harmless probe through the original failing tool with the original permission profile. If it passes, retry the original operation only if safe and within scope. An external or elevated shell succeeding does not prove the original sandbox is fixed.

Retry once per distinct evidenced repair. If the same cause persists, stop repeating it, report the remaining cause and next supported action. Report separately: evidence, changes, probe result, and any user action still needed. Say "fixed" only after observing success in the affected execution path.

## Official references

Check current guidance before version-dependent commands or configuration changes. These pages explain troubleshooting and Windows sandbox behavior; they do not establish a universal fix for this wrapper error.

- https://developers.openai.com/codex/app/troubleshooting
- https://developers.openai.com/codex/windows