# Agent Plugins 1.1 portable hook preview

This is a synthetic, read-only contract preview, not an installed plugin. Run the offline
verifier, not an install command. The existing Agent Ops 1.0 Codex observer and
its approval/OTLP hooks are unchanged.

One spec-level event is supported: `SessionStart`. The handler consumes its JSON
envelope from stdin and emits only a fixed `additional_context` JSON value, or no
bytes. It never echoes session IDs, working directories or extension data. It
does not read project files, write files, send telemetry, change trust, or authorize
tools. The sample uses an executable token and separate arguments, and contains
no client-specific extension, shell wrapper, or credential.

Portable `SessionStart` is only specified for new root sessions, not resume or
child sessions. Scheduling and trust are the client's responsibility; the
handler is not able to detect whether a client honors that rule. The native
Codex `PostModelRequest` and `PermissionRequest` hooks are intentionally not
mapped to different portable events.

See [verification](verification/README.md) for the offline model, official schemas,
and native-client acceptance limits.
