"""Launch a scheduled console command without creating a Windows console."""

import subprocess
import sys


def main() -> int:
    return subprocess.run(
        sys.argv[1:], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
        check=False,
    ).returncode


if __name__ == "__main__":
    sys.exit(main())
