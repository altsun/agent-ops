"""Exercise the opt-in entry point with synthetic SQLite and Codex JSON only."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from agentops.callback_probe import (
    MAX_CLI_STDOUT,
    PROMPT,
    ProbeError,
    _capture_cli_stdout,
    open_readonly,
    run_cli,
)
from agentops.storage import DDL

SOURCE = Path(__file__).resolve().parents[1] / "src"
SYNTHETIC_USAGE = {
    "semantics": "attempt_delta",
    "input_tokens": 21,
    "cached_input_tokens": 0,
    "output_tokens": 3,
    "reasoning_output_tokens": None,
}
OUTSIDE_PROJECT = "other-project"


class CallbackProbeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.data = self.work / "data # ñ"
        self.data.mkdir()
        self.db = self.data / "events.db"
        source_paths = [str(SOURCE), os.environ.get("PYTHONPATH", "")]
        self.env = {
            **os.environ,
            "PYTHONPATH": os.pathsep.join(filter(None, source_paths)),
            "AGENTOPS_DATA_DIR": str(self.data),
        }
        (self.work / ".agentops.yaml").write_text(
            "schema_version: 1\nproject: {id: synthetic-project, slug: fixture}\n",
            encoding="utf-8",
        )
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript(DDL)

    def save(self, row_id, session, turn, created, usage=SYNTHETIC_USAGE, **override):
        payload = {
            "source": "codex_native_hook",
            "project_id": "synthetic-project",
            "event_kind": "model.request.finished",
            "native_session_id": session,
            "native_turn_id": turn,
            "native_agent_id": "private-agent",
            "status": "success",
            "model": "synthetic-model",
            "usage": usage,
            "prompt": "PRIVATE_SYNTHETIC_PROMPT",
            **override,
        }
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute(
                "INSERT INTO outbox(event_id,payload_json,created_at,next_attempt_at) "
                "VALUES(?,?,?,?)",
                (row_id, json.dumps(payload), created, created),
            )

    def run_probe(self, *args, input_text=""):
        return subprocess.run(
            [sys.executable, "-m", "agentops.callback_probe", *args],
            cwd=self.work, env=self.env, text=True, input=input_text,
            capture_output=True, timeout=8, check=False,
        )

    def start_vscode(self):
        child = subprocess.Popen(
            [sys.executable, "-m", "agentops.callback_probe", "vscode", "--live", "--settle", "0"],
            cwd=self.work, env=self.env, text=True,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        self.addCleanup(child.wait)
        self.addCleanup(child.kill)
        assert child.stderr is not None
        self.assertIn("Open a new Codex chat", child.stderr.readline())
        self.assertEqual("Send this once:", child.stderr.readline().strip())
        self.assertEqual(PROMPT, child.stderr.readline().strip())
        return child

    def test_live_opt_in_and_missing_database_never_start_codex(self):
        result = self.run_probe("cli", "--codex", "missing-executable")
        self.assertEqual(result.returncode, 2)
        self.assertIn("--live is required", result.stderr)
        self.db.unlink()
        result = self.run_probe("cli", "--live", "--codex", "missing-executable")
        self.assertEqual(result.returncode, 1)
        self.assertIn("read the existing", result.stderr)
        self.assertFalse(self.db.exists())

    def test_connection_cannot_write(self):
        db = open_readonly(self.db)
        self.addCleanup(db.close)
        db.execute("PRAGMA query_only=OFF")
        with self.assertRaisesRegex(sqlite3.OperationalError, "readonly"):
            db.execute("CREATE TABLE writes_must_fail(id INT)")

    def test_vscode_scope_usage_states_and_duplicate_heuristic(self):
        old = time.time() - 10
        self.save("old", "previous-session", "same-turn", old)
        before = self.db.read_bytes()
        child = self.start_vscode()
        self.assertEqual(self.db.read_bytes(), before)
        now = time.time()
        self.save("one", "fresh-session", "same-turn", now)
        self.save("two", "fresh-session", "same-turn", now)
        self.save("three", "fresh-session", "another-turn", now)
        self.save("four", "fresh-session", "unknown-turn", now, usage=None)
        self.save("five", "other-session", "other-turn", now, project_id=OUTSIDE_PROJECT)
        self.save("six", "other-session", "other-turn", now, event_kind="turn.stopped")
        self.save("seven", "other-session", "other-turn", now, source="synthetic_test")
        after = self.db.read_bytes()
        out, err = child.communicate("\n", timeout=5)
        self.assertEqual(child.returncode, 0, err)
        data = json.loads(out)
        self.assertEqual(data["outbox_states"], {"pending": 4})
        self.assertEqual(data["callback_count"], 4)
        self.assertEqual(data["suspected_duplicate_group_sizes"], [2])
        cached = data["token_usage"]["cached_input_tokens"]
        self.assertEqual(cached["callbacks_with_value"], 3)
        self.assertEqual(cached["known_callback_sum"], 0)
        self.assertEqual(cached["comparison"], "unavailable")
        self.assertIsNone(data["token_usage"]["reasoning_output_tokens"]["known_callback_sum"])
        self.assertNotIn("fresh-session", out)
        self.assertNotIn("PRIVATE_SYNTHETIC_PROMPT", out + err)
        self.assertEqual(self.db.read_bytes(), after)

    def test_vscode_refuses_ambiguous_or_existing_sessions(self):
        self.save("old", "existing-session", "prior-turn", time.time() - 10)
        child = self.start_vscode()
        self.save("one", "existing-session", "current-turn", time.time())
        out, err = child.communicate("\n", timeout=5)
        self.assertEqual(child.returncode, 2)
        self.assertEqual(out, "")
        self.assertIn("not a fresh session", err)
        child = self.start_vscode()
        self.save("two", "new-session-a", "current-turn", time.time())
        self.save("three", "new-session-b", "current-turn", time.time())
        out, err = child.communicate("\n", timeout=5)
        self.assertEqual(child.returncode, 2)
        self.assertEqual(out, "")
        self.assertIn("Cannot isolate one new session", err)

    def test_cli_selects_confirmed_session_and_compares_all_known_usage(self):
        child_code = f"""
import json
import os
import sqlite3
import time
from pathlib import Path
events = [
    ("one", "cli-session", {SYNTHETIC_USAGE!r}),
    ("two", "cli-session", {SYNTHETIC_USAGE!r}),
    ("three", "other-session", {SYNTHETIC_USAGE!r}),
]
with sqlite3.connect(Path(os.environ["AGENTOPS_DATA_DIR"]) / "events.db") as db:
    for row_id, session, usage in events:
        payload = json.dumps({{
            "source": "codex_native_hook", "project_id": "synthetic-project",
            "event_kind": "model.request.finished", "native_session_id": session,
            "native_turn_id": "same-turn", "usage": usage
        }})
        db.execute(
            "INSERT INTO outbox(event_id,payload_json,created_at,next_attempt_at) VALUES(?,?,?,?)",
            (row_id, payload, time.time(), time.time()),
        )
print(json.dumps({{"type":"thread.started", "thread_id":"cli-session"}}))
print(json.dumps({{"type":"item.completed", "item":{{"text":"PRIVATE_SYNTHETIC_RESPONSE"}}}}))
print(json.dumps({{"type":"turn.completed", "usage":{SYNTHETIC_USAGE!r}}}))
"""
        env = dict(self.env, FAKE_CODEX_CHILD=child_code)
        # A cross-platform, subprocess-backed fake at the only inference boundary.
        harness = """
import os, subprocess
from unittest.mock import patch
from agentops.callback_probe import PROMPT, main
popen = subprocess.Popen
def fake(command, **kwargs):
    assert command == ["fake-codex", "exec", "--ephemeral", "--json", "--sandbox",
                       "read-only", "-c", 'approval_policy="never"', PROMPT]
    return popen([__import__("sys").executable, "-c", os.environ["FAKE_CODEX_CHILD"]], **kwargs)
with patch("agentops.callback_probe.subprocess.Popen", side_effect=fake):
    raise SystemExit(main(["cli", "--codex", "fake-codex", "--live", "--settle", "0"]))
"""
        result = subprocess.run([sys.executable, "-c", harness], cwd=self.work, env=env,
                                capture_output=True, text=True, timeout=8, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["callback_count"], 2)
        self.assertEqual(data["suspected_duplicate_group_sizes"], [2])
        usage = data["token_usage"]
        self.assertEqual(usage["input_tokens"]["known_callback_sum"], 42)
        self.assertEqual(usage["input_tokens"]["comparison"], "mismatch")
        self.assertEqual(usage["cached_input_tokens"]["comparison"], "match")
        self.assertEqual(usage["reasoning_output_tokens"]["comparison"], "unavailable")
        self.assertNotIn("PRIVATE_SYNTHETIC_RESPONSE", result.stdout + result.stderr)

    def test_vscode_no_matching_row_is_inconclusive(self):
        child = self.start_vscode()
        out, err = child.communicate("\n", timeout=5)
        self.assertEqual(child.returncode, 2)
        report = json.loads(out)
        self.assertEqual(report["callback_count"], 0)
        self.assertIsNone(report["token_usage"]["input_tokens"]["known_callback_sum"])
        self.assertIn("No matching SQLite callback", err)

    def test_ambiguous_cli_turn_metadata_is_not_reported_as_a_match(self):
        logs = b'{"type":"thread.started","thread_id":"id"}\n' + (
            b'{"type":"turn.completed","usage":{}}\n' * 2
        )
        with patch("agentops.callback_probe._capture_cli_stdout", return_value=logs):
            with self.assertRaisesRegex(ProbeError, "exactly one completed turn"):
                run_cli("fake-codex", 1)


class CallbackOutputBoundTest(unittest.TestCase):
    def test_invalid_limits_never_launch(self):
        with patch("agentops.callback_probe.subprocess.Popen") as launch:
            for limit, timeout in ((0, 1), (-1, 1), (MAX_CLI_STDOUT + 1, 1),
                                   (True, 1), (10, 0), (10, float("nan")), (10, 301)):
                with self.subTest(limit=limit, timeout=timeout):
                    with self.assertRaisesRegex(ProbeError, "Invalid Codex output or time budget"):
                        _capture_cli_stdout(["never-start"], timeout, limit=limit)
            launch.assert_not_called()

    def test_real_synthetic_child_exact_limit_and_overflow(self):
        for length in (0, 1, 63, 64, 65, 128 * 1024 + 1):
            with self.subTest(length=length):
                limit = 64 if length <= 65 else 128 * 1024
                command = [
                    sys.executable, "-c",
                    f"import sys; sys.stdout.buffer.write(b'x' * {length}); "
                    "sys.stderr.write('PRIVATE_SYNTHETIC_STDERR')",
                ]
                if length <= limit:
                    result = _capture_cli_stdout(command, 5, limit=limit)
                    self.assertEqual(result, b"x" * length)
                else:
                    with self.assertRaisesRegex(ProbeError, "exceeded the byte limit"):
                        _capture_cli_stdout(command, 5, limit=limit)

    def test_multiple_chunks_exact_limit(self):
        length = 128 * 1024
        command = [
            sys.executable, "-c",
            f"import sys; sys.stdout.buffer.write(b'a' * {length - 1} + b'z')",
        ]
        self.assertEqual(
            _capture_cli_stdout(command, 5, limit=length), b"a" * (length - 1) + b"z"
        )

    def test_timeout_terminates_direct_synthetic_child(self):
        started = time.monotonic()
        children = []
        popen = subprocess.Popen

        def capture(*args, **kwargs):
            child = popen(*args, **kwargs)
            children.append(child)
            return child

        with patch("agentops.callback_probe.subprocess.Popen", side_effect=capture):
            with self.assertRaisesRegex(ProbeError, "did not start or finish in time"):
                _capture_cli_stdout([sys.executable, "-c", "import time; time.sleep(15)"],
                                    0.5, limit=64)
        self.assertLess(time.monotonic() - started, 4)
        self.assertEqual(len(children), 1)
        self.assertIsNotNone(children[0].poll())

    def test_nonzero_exit_does_not_return_valid_looking_output(self):
        command = [
            sys.executable, "-c",
            "import sys; sys.stdout.write('PRIVATE_SYNTHETIC_STDOUT'); sys.exit(7)",
        ]
        with self.assertRaisesRegex(ProbeError, "did not complete successfully") as exc:
            _capture_cli_stdout(command, 5, limit=64)
        self.assertNotIn("PRIVATE_SYNTHETIC_STDOUT", str(exc.exception))

    def test_spawn_failure_has_safe_diagnostic(self):
        with patch("agentops.callback_probe.subprocess.Popen",
                   side_effect=OSError("PRIVATE_SYNTHETIC_PATH")):
            with self.assertRaisesRegex(ProbeError, "did not start or finish in time") as exc:
                _capture_cli_stdout(["never-start"], 1, limit=64)
        self.assertNotIn("PRIVATE_SYNTHETIC_PATH", str(exc.exception))

    def test_run_cli_rejects_valid_prefix_followed_by_overflow(self):
        prefix = (b'{"type":"thread.started","thread_id":"fixture"}\n'
                  b'{"type":"turn.completed","usage":{}}\n')
        payload = prefix + b"synthetic trailing output"
        capture = _capture_cli_stdout

        def synthetic(command, timeout):
            self.assertEqual(command[0], "fake-codex")
            return capture(
                [sys.executable, "-c", f"import sys; sys.stdout.buffer.write({payload!r})"],
                timeout, limit=len(prefix),
            )

        with patch("agentops.callback_probe._capture_cli_stdout", side_effect=synthetic):
            with self.assertRaisesRegex(ProbeError, "exceeded the byte limit"):
                run_cli("fake-codex", 5)


    def test_held_open_writer_after_child_exit_does_not_retain_pipe(self):
        # Use a real anonymous pipe, not a real Codex process. The simulated
        # direct child already exited, but another writer still holds the pipe.
        for _ in range(3):
            read_fd, write_fd = os.pipe()
            stream = os.fdopen(read_fd, "rb", buffering=0)
            proc = Mock(stdout=stream)
            proc.poll.return_value = 0
            try:
                os.write(write_fd, b"synthetic prefix")
                with patch("agentops.callback_probe.subprocess.Popen", return_value=proc):
                    with self.assertRaisesRegex(ProbeError, "did not start or finish in time"):
                        _capture_cli_stdout(["fake-codex"], 0.1, limit=64)
                self.assertTrue(stream.closed)
                proc.kill.assert_not_called()
                proc.wait.assert_not_called()
            finally:
                stream.close()
                os.close(write_fd)

    def test_eof_before_exit_still_enforces_deadline(self):
        read_fd, write_fd = os.pipe()
        os.close(write_fd)
        stream = os.fdopen(read_fd, "rb", buffering=0)
        proc = Mock(stdout=stream)
        proc.poll.return_value = None
        proc.wait.side_effect = [subprocess.TimeoutExpired(["fixture"], 1), -9]
        with patch("agentops.callback_probe.subprocess.Popen", return_value=proc):
            with self.assertRaisesRegex(ProbeError, "did not start or finish in time"):
                _capture_cli_stdout(["fake-codex"], 1, limit=64)
        self.assertTrue(stream.closed)
        proc.kill.assert_called_once()
        self.assertEqual(proc.wait.call_count, 2)

    def test_nonblocking_setup_failure_and_interrupt_close_pipe(self):
        for failure in (OSError("PRIVATE_SYNTHETIC_PATH"), KeyboardInterrupt()):
            read_fd, write_fd = os.pipe()
            stream = os.fdopen(read_fd, "rb", buffering=0)
            proc = Mock(stdout=stream)
            proc.poll.return_value = None
            try:
                with patch("agentops.callback_probe.subprocess.Popen", return_value=proc), \
                     patch("agentops.callback_probe.os.set_blocking", side_effect=failure):
                    if isinstance(failure, KeyboardInterrupt):
                        with self.assertRaises(KeyboardInterrupt):
                            _capture_cli_stdout(["fake-codex"], 1, limit=64)
                    else:
                        with self.assertRaisesRegex(ProbeError, "could not be read") as exc:
                            _capture_cli_stdout(["fake-codex"], 1, limit=64)
                        self.assertNotIn("PRIVATE_SYNTHETIC_PATH", str(exc.exception))
                self.assertTrue(stream.closed)
                proc.kill.assert_called_once()
                proc.wait.assert_called_once()
            finally:
                stream.close()
                os.close(write_fd)
