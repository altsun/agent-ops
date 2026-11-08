import subprocess
import sys

from agentops.background import main


def test_background_hides_child_and_preserves_exit_code(monkeypatch):
    command = ["synthetic executable.exe", "argument with spaces"]
    monkeypatch.setattr(sys, "argv", ["background", *command])
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

    def run(args, **kwargs):
        assert args == command
        assert kwargs == dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, creationflags=0x08000000,
                              check=False)
        return subprocess.CompletedProcess(args, 7)

    monkeypatch.setattr(subprocess, "run", run)
    assert main() == 7
