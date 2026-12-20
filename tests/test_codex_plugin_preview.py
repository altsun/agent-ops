import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "prototypes" / "agentops-observer"


def test_manifest_hooks_and_no_activation():
    manifest = json.loads((ROOT / "plugin.json").read_text())
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    hooks_path = manifest["extensions"]["com.openai"]["hooks"]
    assert hooks_path == "./hooks/hooks.json"
    hooks = json.loads((ROOT / hooks_path).read_text())["hooks"]
    assert set(hooks) == {"PostModelRequest", "PermissionRequest"}
    post = hooks["PostModelRequest"][0]["hooks"][0]
    assert post["command"] == "agentops-capture codex"
    assert post["commandWindows"] == "agentops-capture.exe codex"
    assert post["timeout"] <= 3
    permission = hooks["PermissionRequest"][0]["hooks"][0]
    # Codex starts Windows hook commands directly, without a shell. The cmd.exe
    # wrapper is required to expand %PLUGIN_ROOT% before Python sees the path.
    assert permission["commandWindows"] == (
        'cmd.exe /d /c py -3 "%PLUGIN_ROOT%\\hooks\\approval_gate.py"'
    )
    assert "SessionStart" not in hooks
    # Manifest exists only under prototypes, no activation in .codex or config.
    assert "hooks" not in manifest or hooks_path.startswith("./")


def test_permission_gate_is_deny_only():
    entry = runpy.run_path(str(ROOT / "hooks" / "approval_gate.py"))
    decide = entry["decide"]
    for command in ("git push origin main", "  git push origin main",
                    "gh pr merge 123", "gh pr create --title x"):
        response = decide({"hook_event_name": "PermissionRequest", "tool_name": "Bash",
                           "tool_input": {"command": command}})
        assert response["hookSpecificOutput"]["decision"]["behavior"] == "deny"
    for command in ("git status", "pytest -q"):
        assert decide({"hook_event_name": "PermissionRequest", "tool_name": "Bash",
                       "tool_input": {"command": command}}) == {}
    assert decide({"hook_event_name": "PostModelRequest", "tool_name": "Bash",
                   "tool_input": {"command": "git push"}}) == {}
    assert decide({"hook_event_name": "PermissionRequest", "tool_name": "Unknown",
                   "tool_input": {"command": "git push"}}) == {}
