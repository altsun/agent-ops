"""Bounded offline check of the two file-based JSONL exporters on POSIX."""

import hashlib
import json
import os
import stat
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from agentops.management import export_events

ROOT = Path(__file__).resolve().parents[2]
STAMP = "2026-12-12T00:00:00Z"
RACE_BYTES = b"synthetic concurrent export"
MASKS = (0o000, 0o022, 0o027, 0o077)
FIXTURE = json.loads((ROOT / "tests/fixtures/event.json").read_text(encoding="utf-8"))
assert FIXTURE["synthetic"] is True

# The real backup script runs unchanged. pg is replaced locally with this
# synthetic adapter; it cannot connect to a network or read a real DB.
PG_STUB = """
import {readdir, stat, writeFile} from 'node:fs/promises';
import {basename, dirname, join} from 'node:path';
const output = process.argv[2];
const scenario = process.env.EXPORT_FIXTURE_SCENARIO;
async function inspect() {
  const files = (await readdir(dirname(output))).filter(x =>
    x.startsWith(basename(output) + '.') && x.endsWith('.tmp'));
  if (files.length !== 1 ||
      ((await stat(join(dirname(output), files[0]))).mode & 0o077) !== 0) {
    throw Error('fixture_private_mode_failed');
  }
}
export default {Pool: class {
  async connect() {
    await inspect();
    if (scenario === 'connect-failure') throw Error('synthetic connection error');
    let fetched = false;
    return {
      async query(sql) {
        await inspect();
        if (sql.startsWith('FETCH') && !fetched) {
          fetched = true;
          return {rowCount: 1, rows: [{row: '{"value":"SYNTHETIC_METADATA"}'}]};
        }
        if (sql === 'CLOSE backup_rows' && scenario === 'page-failure') {
          throw Error('synthetic query error');
        }
        if (sql === 'COMMIT' && scenario === 'concurrent-output') {
          await writeFile(output, 'synthetic concurrent export', {flag: 'wx', mode: 0o600});
        }
        return {rowCount: 0, rows: []};
      },
      release() {},
    };
  }
  async end() {}
}};
"""


def assert_private(path: Path) -> None:
    assert stat.S_IMODE(path.stat().st_mode) & 0o077 == 0, "not_owner_only"


def observe_python(scenario: str, root: Path) -> None:
    output = root / "events.jsonl"
    calls = 0

    def report(endpoint, params):
        nonlocal calls
        assert endpoint == "/v1/events/export"
        calls += 1
        staged, = root.glob(".events.jsonl.*.tmp")
        assert_private(staged)
        assert not output.exists()
        if calls == 2:
            assert params["as_of"] == STAMP and params["cursor"] == "page-two"
            if scenario == "page-failure":
                raise RuntimeError("synthetic report error")
            if scenario == "concurrent-output":
                output.write_bytes(RACE_BYTES)
            return {"events": [], "as_of": STAMP, "next_cursor": None}
        return {"events": [FIXTURE["event"]], "as_of": STAMP, "next_cursor": "page-two"}

    with patch("agentops.management.read_report", report):
        try:
            result = export_events(output, STAMP, STAMP)
        except FileExistsError:
            assert scenario == "concurrent-output"
            assert output.read_bytes() == RACE_BYTES
        except RuntimeError:
            assert scenario == "page-failure"
            assert not output.exists()
        else:
            assert scenario == "success"
            assert_private(output)
            raw = output.read_bytes()
            assert json.loads(raw) == FIXTURE["event"]
            assert result == {
                "events": 1, "sha256": hashlib.sha256(raw).hexdigest(), "as_of": STAMP,
            }
    assert calls == 2 and not list(root.glob("*.tmp"))


def observe_typescript(scenario: str, root: Path, mutate: bool = False) -> None:
    backup = (ROOT / "scripts/backup.ts").read_text(encoding="utf-8")
    if mutate:
        assert "open(temp,'wx',0o600)" in backup
        backup = backup.replace("open(temp,'wx',0o600)", "open(temp,'wx',0o666)")
    (root / "backup.mts").write_text(backup, encoding="utf-8")
    fake_pg = root / "node_modules/pg"
    fake_pg.mkdir(parents=True)
    (fake_pg / "package.json").write_text('{"type":"module","main":"index.js"}', encoding="utf-8")
    (fake_pg / "index.js").write_text(PG_STUB, encoding="utf-8")
    output = root / "db.jsonl"
    # Only fixture configuration is given to the subprocess.
    result = subprocess.run(
        ["node", str(root / "backup.mts"), str(output)], check=False,
        capture_output=True, text=True, timeout=10, env={
            "PATH": os.environ["PATH"], "DATABASE_URL": "synthetic:never-connect",
            "EXPORT_FIXTURE_SCENARIO": scenario,
        },
    )
    assert not list(root.glob("*.tmp"))
    assert "SYNTHETIC_METADATA" not in result.stdout + result.stderr
    if scenario == "success":
        assert result.returncode == 0
        assert_private(output)
        raw = output.read_bytes()
        assert json.loads(raw)["row"] == {"value": "SYNTHETIC_METADATA"}
        assert json.loads(result.stdout)["sha256"] == hashlib.sha256(raw).hexdigest()
    else:
        assert result.returncode != 0
        if scenario == "concurrent-output":
            assert output.read_bytes() == RACE_BYTES
        else:
            assert not output.exists()


def rejected(run) -> None:
    try:
        run()
    except AssertionError:
        return
    raise AssertionError("weakened file creation escaped verification")


if __name__ == "__main__":
    if os.name != "posix":
        raise SystemExit("POSIX permissions checker: run on Linux or macOS")
    cases = 0
    for mask in MASKS:
        prior = os.umask(mask)
        try:
            for exporter, scenarios in (
                (observe_python, ("success", "page-failure", "concurrent-output")),
                (observe_typescript, (
                    "success", "connect-failure", "page-failure", "concurrent-output",
                )),
            ):
                for scenario in scenarios:
                    with TemporaryDirectory() as directory:
                        exporter(scenario, Path(directory))
                        cases += 1
        finally:
            os.umask(prior)

    from tempfile import mkstemp

    def public_stage(*args, **kwargs):
        fd, name = mkstemp(*args, **kwargs)
        os.fchmod(fd, 0o644)
        return fd, name

    prior = os.umask(0o022)
    try:
        with TemporaryDirectory() as directory, patch(
            "agentops.management.mkstemp", public_stage
        ):
            rejected(lambda: observe_python("success", Path(directory)))
        with TemporaryDirectory() as directory:
            rejected(lambda: observe_typescript("success", Path(directory), mutate=True))
    finally:
        os.umask(prior)

    print(f"PASS: {cases} private export paths; two weakened permission controls rejected.")
