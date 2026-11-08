"""Launch a scheduled console command without creating a Windows console."""

import subprocess
import sys


def main() -> int:
    creationflags = 0
    if sys.platform == "win32":
        creationflags = subprocess.CREATE_NO_WINDOW
    return subprocess.run(
        sys.argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creationflags,
        check=False,
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
