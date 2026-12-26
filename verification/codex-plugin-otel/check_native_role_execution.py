"""Independent subprocess controls for the linked-role verifier's execution mode."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
FOLDER = Path(__file__).resolve().parent
ROLE = "check_native_role_path.py"
MAPPING = "check_native_mapping.py"
DIAGNOSTIC = "native role-path verification requires assertions enabled"
ROLE_PASS = "PASS 288 bounded cases;"
MAPPING_PASS = "NATIVE_MAPPING_PASS 128 states x 2 sources; controls=4/4; native=false"

# The oracle labels input modes by documented Python optimization semantics,
# independently of the verifier's guard implementation.
CASES = (
    ("normal", (), None, True),
    ("explicit-zero", (), "0", True),
    ("flag-O", ("-O",), None, False),
    ("flag-OO", ("-OO",), None, False),
    ("environment-1", (), "1", False),
    ("environment-2", (), "2", False),
    ("flag-wins-over-zero", ("-O",), "0", False),
)


def child_bootstrap():
    # The subprocess is an absolute Python executable and uses local fixtures.
    return {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR")
            if os.name == "nt" and key in os.environ}


def invoke(path: Path, flags: tuple[str, ...], optimize: str | None):
    env = child_bootstrap()
    fixture_root = path.resolve(strict=True).parents[2]
    env["PYTHONPATH"] = str(fixture_root / "src")
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if optimize is not None:
        env["PYTHONOPTIMIZE"] = optimize
    return subprocess.run(
        [sys.executable, "-B", *flags, str(path)],
        cwd=fixture_root, env=env, capture_output=True, text=True, timeout=30,
        check=False,
    )


def matches_role(result, allowed: bool) -> bool:
    pass_seen = any(line.startswith(ROLE_PASS)
                    for line in result.stdout.splitlines())
    if allowed:
        return result.returncode == 0 and pass_seen and not result.stderr.strip()
    return (
        result.returncode != 0 and not pass_seen
        and result.stderr.strip() == DIAGNOSTIC
        and not result.stdout.strip()
    )


def require(condition: bool, label: str) -> None:
    if not condition:
        raise RuntimeError(label)


def main() -> None:
    for label, flags, optimize, allowed in CASES:
        result = invoke(FOLDER / ROLE, flags, optimize)
        require(matches_role(result, allowed), f"wrong execution outcome: {label}")
    print("ROLE_EXECUTION_PASS 7 modes: 2 accepted, 5 rejected")

    # Existing mapping verifier uses explicit checks, not Python assert
    # statements; prove the companion retains its result under optimization.
    for flags, optimize in (((), None), (("-O",), None), ((), "1")):
        result = invoke(FOLDER / MAPPING, flags, optimize)
        require(result.returncode == 0 and MAPPING_PASS in result.stdout
                and not result.stderr.strip(), "mapping regression")
    print("MAPPING_EXECUTION_PASS 3 modes")

    # Guard mutation: run an isolated copy with only the guard disabled.
    # The optimized false PASS must be observed, not an unrelated crash.
    target = "if not __debug__:"
    source = (FOLDER / ROLE).read_text(encoding="utf-8")
    require(source.count(target) == 1, "guard mutation target changed")
    with TemporaryDirectory(prefix="agentops-role-guard-") as directory:
        sandbox = Path(directory)
        fixtures = sandbox / "verification" / "codex-plugin-otel"
        fixtures.mkdir(parents=True)
        (fixtures / ROLE).write_text(
            source.replace(target, "if False:"), encoding="utf-8"
        )
        shutil.copyfile(FOLDER / MAPPING, fixtures / MAPPING)
        src = sandbox / "src" / "agentops"
        src.mkdir(parents=True)
        shutil.copyfile(ROOT / "src/agentops/__init__.py", src / "__init__.py")
        shutil.copyfile(ROOT / "src/agentops/otlp_preview.py", src / "otlp_preview.py")
        for flags, optimize in ((("-O",), None), ((), "1")):
            mutant = invoke(fixtures / ROLE, flags, optimize)
            require(matches_role(mutant, True), "guard mutant did not false-PASS")
            require(not matches_role(mutant, False), "guard mutant escaped oracle")
    print("ROLE_GUARD_MUTANT_REJECTED 2 optimized modes")


if __name__ == "__main__":
    main()
