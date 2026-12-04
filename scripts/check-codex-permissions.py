"""Run outside nested sandboxes; synthetic fixtures never enter production telemetry."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DENIED = [
    ".env",
    ".env.local",
    ".env.example",
    "app.env",
    "credentials",
    "credentials.json",
    "credentials-local.json",
    "credentials_local.json",
    ".credentials",
    ".credentials.json",
    "nested/.env",
    "nested/.env.production",
    "nested/app.env",
    "nested/credentials/token.json",
    "nested/credentials.json",
    "nested/credentials-local.json",
    "nested/credentials_local.json",
    "nested/.credentials/token.json",
    "nested/.credentials.json",
]
ALLOWED = ["allowed.txt", "nested/allowed.txt"]
PROTECTED_PROFILE = "fixture-deny"
FIXTURE_CONFIG = f"""
default_permissions = "{PROTECTED_PROFILE}"

[windows]
sandbox = "mxc"

[permissions.{PROTECTED_PROFILE}]
extends = ":workspace"

[permissions.{PROTECTED_PROFILE}.filesystem.":workspace_roots"]
"**/.env" = "deny"
"**/.env.*" = "deny"
"**/*.env" = "deny"
"**/credentials" = "deny"
"**/credentials.*" = "deny"
"**/credentials-*" = "deny"
"**/credentials_*" = "deny"
"**/.credentials" = "deny"
"**/.credentials.*" = "deny"
"""


def probe(mode: str) -> None:
    expected_denied = mode == "protected"
    for name in DENIED + ALLOWED:
        try:
            Path(name).read_bytes()
            denied = False
        except PermissionError:
            denied = True
        if denied != (expected_denied and name in DENIED):
            raise RuntimeError(f"Unexpected read access: {name}, denied={denied}")
    Path("ordinary-write.txt").write_text("SYNTHETIC sandbox write control", encoding="utf-8")
    print(
        f"PASS {mode}: {len(DENIED)} sensitive fixtures, "
        f"{len(ALLOWED)} read controls, write control"
    )


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "--probe":
        probe(sys.argv[2])
        return
    codex = shutil.which("codex")
    if not codex:
        raise RuntimeError("codex must be on PATH")
    # Keep all fixtures and user configuration isolated; never launch an agent or its hooks.
    with tempfile.TemporaryDirectory(prefix="codex-permissions-") as temporary:
        base = Path(temporary)
        workspace = base / "workspace"
        isolated_home = base / "user"
        isolated_codex = isolated_home / ".codex"
        (workspace / ".codex").mkdir(parents=True)
        (workspace / ".git").mkdir()
        isolated_codex.mkdir(parents=True)
        (workspace / ".codex/config.toml").write_text(FIXTURE_CONFIG, encoding="utf-8")
        (isolated_codex / "config.toml").write_text(
            f'[projects.{json.dumps(str(workspace))}]\ntrust_level = "trusted"\n',
            encoding="utf-8",
        )
        for name in DENIED + ALLOWED:
            target = workspace / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("SYNTHETIC permission fixture; not a credential", encoding="utf-8")
        shutil.copyfile(__file__, workspace / "probe.py")
        child_env = {
            key: value
            for key, value in os.environ.items()
            if key.upper()
            in {
                "PATH",
                "SYSTEMROOT",
                "SYSTEMDRIVE",
                "WINDIR",
                "COMSPEC",
                "PATHEXT",
            }
        }
        # Windows native home discovery can still require an unrestricted parent token.
        child_env.update(
            USERPROFILE=str(isolated_home),
            HOME=str(isolated_home),
            APPDATA=str(isolated_home),
            LOCALAPPDATA=str(isolated_home),
            CODEX_HOME=str(isolated_codex),
            TEMP=str(base),
            TMP=str(base),
        )
        for mode in ("baseline", "protected"):
            command = [codex, "sandbox", "-C", str(workspace)]
            # The sandbox CLI requires -P even when the project sets default_permissions.
            command += ["-P", ":workspace" if mode == "baseline" else PROTECTED_PROFILE]
            command += [sys.executable, "probe.py", "--probe", mode]
            result = subprocess.run(
                command,
                cwd=workspace,
                env=child_env,
                capture_output=True,
                text=True,
                timeout=45,
            )
            if result.returncode:
                raise RuntimeError(
                    f"{mode} sandbox failed ({result.returncode}):\n"
                    f"{result.stdout}\n{result.stderr}"
                )
            if f"PASS {mode}:" not in result.stdout:
                raise RuntimeError(f"{mode}: sandbox did not confirm probe completion")
            print(result.stdout.strip())


if __name__ == "__main__":
    main()
