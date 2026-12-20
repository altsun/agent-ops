"""Optional demonstration of deny-only PermissionRequest behavior.

This is NOT an authorization boundary: only requests requiring approval reach
PermissionRequest, and matching command text cannot analyze arbitrary shell code.
Never return allow. No network, file writes, credentials or provider calls.
"""

import json
import re
import sys

MAX_EVENT_BYTES = 131072
# Intentionally narrow negatives. Not a replacement for repository/host permissions.
DENIED = re.compile(
    r"(?:^|[;&|\n]\s*)[ \t]*(?:git\s+push\b|gh\s+pr\s+(?:create|merge)\b|"
    r"git\s+merge\b|vercel\b[^\n;]*\s+--prod\b|railway\s+up\b)",
    re.IGNORECASE,
)


def decide(request: object) -> dict:
    if not isinstance(request, dict) or request.get("hook_event_name") != "PermissionRequest":
        return {}
    if request.get("tool_name") not in ("Bash", "apply_patch"):
        return {}
    data = request.get("tool_input")
    command = data.get("command") if isinstance(data, dict) else None
    if isinstance(command, str) and DENIED.search(command):
        return {"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                       "decision": {"behavior": "deny",
                                                    "message": "Manual-only operation blocked"}}}
    # No allow decision: Codex must use its normal permission prompt.
    return {}


def main() -> None:
    raw = sys.stdin.buffer.read(MAX_EVENT_BYTES + 1)
    if len(raw) > MAX_EVENT_BYTES:
        # Do not infer permission from malformed input. Native hook failure is not
        # guaranteed to block; independent host permissions remain essential.
        sys.exit(2)
    try:
        result = decide(json.loads(raw))
    except (ValueError, UnicodeDecodeError):
        sys.exit(2)
    sys.stdout.write(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
