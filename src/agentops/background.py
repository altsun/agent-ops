"""Launch a scheduled console command without creating a Windows console."""

import os
import re
import subprocess
import sys


def _parse_environment(arguments: list[str]) -> tuple[list[str], dict[str, str] | None]:
    """Consume leading ``--env NAME=value`` overrides before the command."""
    overrides: dict[str, str] | None = None
    remaining = list(arguments)
    while remaining and remaining[0] == "--env":
        if len(remaining) < 2:
            raise ValueError("invalid_environment_assignment")
        name, separator, value = remaining[1].partition("=")
        if not separator or not re.fullmatch(r"[A-Z_][A-Z0-9_]*", name):
            raise ValueError("invalid_environment_assignment")
        if overrides is None:
            overrides = dict(os.environ)
        overrides[name] = value
        remaining = remaining[2:]
    return remaining, overrides


def main() -> int:
    command, environment = _parse_environment(sys.argv[1:])
    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NO_WINDOW
    if environment is None:
        return subprocess.run(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, creationflags=creationflags, check=False).returncode
    return subprocess.run(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=creationflags, check=False,
        env=environment).returncode


if __name__ == "__main__":
    sys.exit(main())
