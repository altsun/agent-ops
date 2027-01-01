"""V15-only portable shell fixture; old pinned history is not modified."""
import hashlib
import importlib.util
import os
from pathlib import Path
import shlex
import stat
import sys

HERE = Path(__file__).resolve().parent
HISTORICAL_SHA = "41ef17deec18fbb0c44ac1548fb2bc5faefc2d1e61e2a2c60739061a0ab7f070"


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def load_historical():
    path = HERE / "check-v10-registration.py"
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    need(hashlib.sha256(raw).hexdigest() == HISTORICAL_SHA, "historical portable shell identity")
    spec = importlib.util.spec_from_file_location("v15_portable_historical", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


HISTORICAL = load_historical()
FIELDS = frozenset({
    "LEDGER_CONDITIONAL_SETUP_B64", "LEDGER_CONDITIONAL_PREFLIGHT_B64",
    "LEDGER_DUAL_DIAGNOSTIC_B64",  # old-input rejection witness only
    "GITHUB_ACTOR_ID", "GITHUB_ACTOR", "GITHUB_TRIGGERING_ACTOR",
    "GITHUB_REPOSITORY", "GITHUB_REPOSITORY_ID", "GITHUB_REF", "GITHUB_EVENT_NAME",
    "GITHUB_RUN_ATTEMPT", "GITHUB_JOB", "GITHUB_WORKFLOW_REF", "GITHUB_ACTIONS",
    "RUNNER_ENVIRONMENT", "GITHUB_SERVER_URL", "GITHUB_API_URL", "GITHUB_GRAPHQL_URL",
    "GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_WORKFLOW_SHA", "RUNNER_TEMP", "GITHUB_OUTPUT",
    "ARTIFACT_ID", "ARTIFACT_DIGEST", "SSLKEYLOGFILE", "RUNNER_DEBUG",
    "ACTIONS_STEP_DEBUG", "ACTIONS_RUNNER_DEBUG",
})


class PortableV15Shell(HISTORICAL.PortableShell):
    """Reuse exact selected Bash and fixture-private interpreter witness.

    The old MSI-only executable alias guard remains unchanged and is never
    called here. This new fixture creates an exclusive temporary directory,
    never inspects or augments a workstation's global Python3 alias.
    """

    def __init__(self, root):
        need(not root.exists() and not root.is_symlink(), "fresh fixture-private shim root")
        resolved = root.parent.resolve(strict=True) / root.name
        super().__init__(resolved)
        self.expected_root = resolved
        self.expected_py = Path(sys.executable).resolve(strict=True)
        self.expected_shim = ("#!/bin/sh\nexec " + shlex.quote(self.expected_py.as_posix())
                              + ' "$@"\n').encode("utf-8")
        self.expected_env = dict(self.env)
        self.verify_shim()
        # Actual shell resolution, not just the resulting interpreter:
        # the fixture-private alias must win even if a global alias exists.
        command = '/usr/bin/cygpath -am "$(command -v python3)"' if os.name == "nt" else '/usr/bin/readlink -f "$(command -v python3)"'
        observed = HISTORICAL.checked_command([self.bash, "--noprofile", "--norc", "-c", command], self.env)
        need(Path(observed).resolve(strict=True) == self.shim, "shell selected nonprivate python3")

    def verify_shim(self):
        need(self.root == self.expected_root and self.root.resolve(strict=True) == self.expected_root
             and self.root.is_dir() and not self.root.is_symlink(), "private shim root drift")
        need(self.shim == self.expected_root / "python3" and not self.shim.is_symlink()
             and self.shim.resolve(strict=True) == self.shim, "shim path or symlink")
        info = self.shim.stat()
        need(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "shim not private regular file")
        need(self.shim.read_bytes() == self.expected_shim, "exact private python3 shim bytes")
        need(Path(sys.executable).resolve(strict=True) == self.expected_py
             and self.expected_py.is_file(), "running interpreter drift")
        need(self.env == self.expected_env and self.env["PATH"].split(os.pathsep)[0] == str(self.root),
             "fixture child environment drift")

    def child_env(self, e):
        self.verify_shim()
        need(set(e) <= FIELDS | {"GITHUB_TOKEN"}, "unexpected synthetic V15 shell env key")
        env = dict(self.expected_env)
        env.update({key: str(value) for key, value in e.items() if key in FIELDS})
        need("GITHUB_TOKEN" not in env and "BASH_ENV" not in env and "ENV" not in env
             and "PYTHONPATH" not in env and "PYTHONHOME" not in env, "no inherited shell/token")
        return env
