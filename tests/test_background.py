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


def test_background_applies_leading_environment_overrides(monkeypatch):
    command = ["synthetic executable.exe", "import-dsh", "--env", "not-an-override"]
    monkeypatch.setattr(sys, "argv", [
        "background", "--env", "AGENTOPS_DATA_DIR=C:/synthetic data",
        "--env", "SYNTHETIC_SETTING=a=b", *command])

    def run(args, **kwargs):
        assert args == command
        assert kwargs["env"]["AGENTOPS_DATA_DIR"] == "C:/synthetic data"
        assert kwargs["env"]["SYNTHETIC_SETTING"] == "a=b"
        assert "PATH" in kwargs["env"]  # Unrelated inherited values are preserved.
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(subprocess, "run", run)
    assert main() == 0


@pytest.mark.parametrize("arguments", [
    ["--env"], ["--env", "MISSING_EQUALS"], ["--env", "lowercase=value"],
    ["--env", "1INVALID=value"],
])
def test_background_rejects_malformed_environment_overrides(arguments):
    from agentops.background import _parse_environment

    with pytest.raises(ValueError, match="invalid_environment_assignment"):
        _parse_environment(arguments)
