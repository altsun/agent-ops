"""Opt-in, local-only observation of already-installed Codex callbacks."""

import argparse
import json
import math
import os
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from pathlib import Path
from typing import Any

from yaml import YAMLError

from agentops.capture import project_at
from agentops.paths import data_root

PROMPT = "Reply with exactly CALLBACK_OK. Do not use tools, delegate, or read or change files."
COUNTERS = (
    "input_tokens", "cached_input_tokens", "output_tokens",
    "reasoning_output_tokens", "cache_write_input_tokens",
)
MAX_ROWS = 256
MAX_CLI_STDOUT = 8 * 1024 * 1024
CLI_READ_CHUNK = 64 * 1024
CLI_CLEANUP_TIMEOUT = 1.0
CLI_POLL_INTERVAL = 0.01
SQL = """
SELECT json_extract(payload_json,'$.native_session_id') AS session_id,
       json_extract(payload_json,'$.native_turn_id') AS turn_id,
       json_extract(payload_json,'$.native_agent_id') AS agent_id,
       json_extract(payload_json,'$.model') AS model,
       json_extract(payload_json,'$.status') AS status,
       json_extract(payload_json,'$.usage') AS usage,
       state
FROM outbox
WHERE created_at >= ?
  AND json_extract(payload_json,'$.project_id') = ?
  AND json_extract(payload_json,'$.source') = 'codex_native_hook'
  AND json_extract(payload_json,'$.event_kind') = 'model.request.finished'
"""
BEFORE = """
SELECT 1 FROM outbox
WHERE created_at < ?
  AND json_extract(payload_json,'$.source') = 'codex_native_hook'
  AND json_extract(payload_json,'$.native_session_id') = ?
LIMIT 1
"""


class ProbeError(Exception):
    """An operational error whose message is safe to print."""


def open_readonly(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    try:
        db.execute("PRAGMA query_only = ON")
        db.row_factory = sqlite3.Row
        db.execute("SELECT event_id FROM outbox LIMIT 0")
    except BaseException:
        db.close()
        raise
    return db


def _append_bounded(buffer: bytearray, chunk: bytes, limit: int) -> bool:
    """Admit a complete chunk without ever keeping more than limit bytes."""
    if len(chunk) > limit - len(buffer):
        return False
    buffer.extend(chunk)
    return True


def _capture_cli_stdout(
    command: list[str], timeout: float, *, limit: int = MAX_CLI_STDOUT
) -> bytes:
    """Capture one direct child in memory, with a finite byte and time budget."""
    if (type(limit) is not int or not 0 < limit <= MAX_CLI_STDOUT
            or not math.isfinite(timeout) or not 0 < timeout <= 300):
        raise ProbeError("Invalid Codex output or time budget.")
    deadline = time.monotonic() + timeout
    try:
        proc = subprocess.Popen(
            command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, bufsize=0,
        )
    except (OSError, ValueError) as exc:
        raise ProbeError("Codex did not start or finish in time.") from exc

    stream = proc.stdout
    output = bytearray()
    try:
        if stream is None:
            raise ProbeError("Codex JSON output could not be read. Child output was discarded.")
        try:
            # Python 3.12+ supports nonblocking pipes on Windows as well as POSIX.
            # A single reader owns the handle; no background thread can retain
            # the buffer if a descendant keeps its write end open after timeout.
            os.set_blocking(stream.fileno(), False)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ProbeError("Codex did not start or finish in time.")
                try:
                    chunk = stream.read(min(CLI_READ_CHUNK, limit - len(output) + 1))
                except BlockingIOError:
                    chunk = None
                if chunk is None:
                    time.sleep(min(CLI_POLL_INTERVAL, remaining))
                    continue
                if not chunk:
                    break
                if not _append_bounded(output, chunk, limit):
                    raise ProbeError(
                        "Codex JSON output exceeded the byte limit. Child output was discarded."
                    )
        except (OSError, ValueError) as exc:
            raise ProbeError(
                "Codex JSON output could not be read. Child output was discarded."
            ) from exc
        try:
            returncode = proc.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as exc:
            raise ProbeError("Codex did not start or finish in time.") from exc
        if time.monotonic() > deadline:
            raise ProbeError("Codex did not start or finish in time.")
        if returncode != 0:
            raise ProbeError("Codex did not complete successfully. Child output was discarded.")
        return bytes(output)
    finally:
        output.clear()
        if stream is not None:
            try:
                stream.close()
            except OSError:
                pass
        if proc.poll() is None:
            try:
                proc.kill()
                proc.wait(timeout=CLI_CLEANUP_TIMEOUT)
            except (OSError, subprocess.TimeoutExpired):
                pass


def run_cli(executable: str, timeout: float) -> tuple[str, dict[str, Any]]:
    output = _capture_cli_stdout(
        [executable, "exec", "--ephemeral", "--json", "--sandbox", "read-only",
         "-c", 'approval_policy="never"', PROMPT],
        timeout,
    )

    sessions = []
    turns = []
    for line in output.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "thread.started":
            sessions.append(event.get("thread_id"))
        elif event.get("type") == "turn.completed":
            turns.append(event.get("usage"))
    session = sessions[0] if len(sessions) == 1 else None
    if not isinstance(session, str) or not session.strip():
        raise ProbeError("Codex JSON did not identify exactly one session.")
    if len(turns) != 1:
        raise ProbeError("Codex JSON did not identify exactly one completed turn.")
    return session, turns[0] if isinstance(turns[0], dict) else {}


def observe(
    db: sqlite3.Connection,
    started: float,
    project: str,
    session: str | None,
    settle: float,
) -> list[sqlite3.Row]:
    # A finite callback observation window, not a guarantee about later deliveries.
    time.sleep(settle)
    params: tuple[str | float | int, ...] = (started, project)
    sql = SQL
    if session is not None:
        sql += " AND json_extract(payload_json,'$.native_session_id') = ?"
        params += (session,)
    rows = db.execute(sql + " ORDER BY created_at, event_id LIMIT ?", (*params, MAX_ROWS + 1))
    result = rows.fetchall()
    if len(result) > MAX_ROWS:
        raise ProbeError("Too many candidate callbacks. Run the probe in an isolated project.")
    if session is None and result:
        candidates = {row["session_id"] for row in result}
        if len(candidates) != 1 or None in candidates or "" in candidates:
            raise ProbeError("Cannot isolate one new session. Close other chats and try again.")
        (candidate,) = candidates
        if db.execute(BEFORE, (started, candidate)).fetchone() is not None:
            raise ProbeError("A candidate is not a fresh session. Start a new VS Code chat.")
    return result


def count(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def summarize(rows: list[sqlite3.Row], cli_usage: dict[str, Any] | None) -> dict[str, Any]:
    counters: dict[str, list[int | None]] = {key: [] for key in COUNTERS}
    fingerprints: Counter[tuple[Any, ...]] = Counter()
    for row in rows:
        try:
            usage = json.loads(row["usage"]) if row["usage"] else None
        except (TypeError, ValueError):
            usage = None
        if not isinstance(usage, dict) or usage.get("semantics") != "attempt_delta":
            usage = {}
        values = tuple(count(usage.get(key)) for key in COUNTERS)
        for field, value in zip(COUNTERS, values, strict=True):
            counters[field].append(value)
        if row["turn_id"] and values[0] is not None and values[2] is not None:
            fingerprint = (row["turn_id"], row["agent_id"], row["model"], row["status"], *values)
            fingerprints[fingerprint] += 1

    comparison = {}
    for field, values_list in counters.items():
        known = [v for v in values_list if v is not None]
        total = sum(known) if known else None
        expected = count(cli_usage.get(field)) if cli_usage is not None else None
        comparison[field] = {
            "known_callback_sum": total,
            "callbacks_with_value": len(known),
            "cli_turn_total": expected,
            "comparison": ("match" if total == expected else "mismatch")
            if expected is not None and len(known) == len(rows) and total is not None
            else "unavailable",
        }
    return {
        "callback_count": len(rows),
        "outbox_states": dict(sorted(Counter(row["state"] for row in rows).items())),
        "suspected_duplicate_group_sizes": sorted(n for n in fingerprints.values() if n > 1),
        "token_usage": comparison,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("surface", choices=("cli", "vscode"))
    parser.add_argument(
        "--live", action="store_true",
        help="Opt in to one real Codex turn (manually submitted in VS Code mode).",
    )
    parser.add_argument("--codex", default="codex", help="CLI executable (default: codex).")
    parser.add_argument("--timeout", type=int, default=90, choices=range(1, 301),
                        metavar="SECONDS", help="Time limit for CLI (1–300; default 90).")
    parser.add_argument("--settle", type=int, default=3, choices=range(0, 31),
                        metavar="SECONDS", help="Wait after completion (0–30; default 3).")
    args = parser.parse_args(argv)
    if not args.live:
        parser.error("--live is required; a real Codex turn can use quota or incur cost")
    try:
        project = project_at(Path.cwd())["project"]["id"]
        if not isinstance(project, str) or not project:
            raise ValueError("invalid_project_id")
    except (OSError, ValueError, KeyError, AttributeError, TypeError, YAMLError):
        print("Run from a registered project with telemetry enabled.", file=sys.stderr)
        return 1
    try:
        with closing(open_readonly(data_root() / "events.db")) as db:
            started = time.time()
            if args.surface == "cli":
                session, expected = run_cli(args.codex, args.timeout)
            else:
                print(
                    "Open a new Codex chat in VS Code for this project. "
                    "Do not run other Codex chats in this project during the probe.\n"
                    f"Send this once:\n{PROMPT}\n"
                    "After the reply finishes, press Enter here.",
                    file=sys.stderr, flush=True,
                )
                if sys.stdin.readline() == "":
                    raise ProbeError("No completion confirmation received on stdin.")
                session, expected = None, None
            rows = observe(db, started, project, session, args.settle)
    except KeyboardInterrupt:
        print("Probe interrupted.", file=sys.stderr)
        return 130
    except ProbeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error):
        print("Could not read the existing local SQLite outbox. Check setup and retry.",
              file=sys.stderr)
        return 1
    report = summarize(rows, expected)
    print(json.dumps({"surface": args.surface, **report}, indent=2))
    if not rows:
        print("No matching SQLite callback; check hook trust, timing and spool separately.",
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
