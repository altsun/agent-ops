import subprocess
import sys

import pytest

from agentops.background import main


@pytest.mark.parametrize("platform,flags", [("win32", 0x08000000), ("linux", 0)])
def test_background_hides_child_and_preserves_exit_code(monkeypatch, platform, flags):
    command = ["synthetic executable.exe", "argument with spaces"]
    monkeypatch.setattr(sys, "argv", ["background", *command])
    monkeypatch.setattr(sys, "platform", platform)
    if platform == "win32":
        monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", flags, raising=False)
    else:
        monkeypatch.delattr(subprocess, "CREATE_NO_WINDOW", raising=False)

    def run(args, **kwargs):
        assert args == command
        assert kwargs == dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=flags,
                              check=False)
        return subprocess.CompletedProcess(args, 7)

    monkeypatch.setattr(subprocess, "run", run)
    assert main() == 7
