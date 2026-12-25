"""Finite, independent prefix-sum oracle for callback output admission."""
import hashlib
import inspect
import itertools
import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

from agentops import callback_probe as probe
from agentops.callback_probe import _append_bounded

Admission = Callable[[bytearray, bytes, int], bool]


def evaluate(candidate: Admission) -> dict[str, int]:
    """Compare actual transition calls to a prefix-sum specification.

    Expected accepted contents follow directly from concatenation of the
    longest prefix whose total bytes are at most the declared budget.
    Zero-length chunks are permitted at this helper boundary.
    """
    cases = accepted = refused = mismatches = 0
    exact = over = 0
    for cap in range(9):
        for count in range(5):
            for sizes in itertools.product(range(4), repeat=count):
                chunks = [bytes([i + 1]) * size for i, size in enumerate(sizes)]
                expected = bytearray()
                got = bytearray()
                for shift, chunk in enumerate(chunks):
                    total = sum(sizes[:shift + 1])
                    allowed = total <= cap
                    if allowed:
                        expected.extend(chunk)
                        accepted += 1
                        exact += int(total == cap)
                    else:
                        refused += 1
                        over += int(total == cap + 1)
                    answer = candidate(got, chunk, cap)
                    if answer != allowed or got != expected or len(got) > cap:
                        mismatches += 1
                    if not allowed:
                        break
                cases += 1
    return dict(cases=cases, accepted=accepted, refused=refused,
                exact=exact, over=over, mismatches=mismatches)


def mutate(source: str, name: str) -> Admission:
    target = {
        "reject_exact": ("len(chunk) > limit - len(buffer)", "len(chunk) >= limit - len(buffer)"),
        "allow_one_extra": ("len(chunk) > limit - len(buffer)",
                            "len(chunk) > limit - len(buffer) + 1"),
        "mutate_before_reject": (
            "        return False", "        buffer.extend(chunk)\n        return False"
        ),
        "drop_valid": ("    buffer.extend(chunk)\n    return True", "    return True"),
    }[name]
    if source.count(target[0]) != 1:
        raise SystemExit(f"Mutation source anchor missing or ambiguous: {name}")
    ns: dict[str, Admission] = {}
    exec(compile(source.replace(*target), f"<{name}>", "exec"), ns)
    return ns["_append_bounded"]


class SyntheticPipe:
    def __init__(self, events):
        self.events = list(events) + [b""]
        self.closed = 0
        self.nonblocking = False

    def fileno(self):
        return 123

    def read(self, n):
        if not self.nonblocking:
            raise OSError("not nonblocking")
        if n == 0:
            return b""
        value = self.events.pop(0)
        if value == "error":
            raise OSError("synthetic read error")
        if value is None:
            return None
        if len(value) > n:
            self.events.insert(0, value[n:])
        return value[:n]

    def close(self):
        self.closed += 1


class SyntheticChild:
    def __init__(self, events, exit_state):
        self.stdout = SyntheticPipe(events)
        self.exit_state = exit_state
        self.code = None
        self.killed = 0
        self.waited = 0

    def poll(self):
        return self.code

    def kill(self):
        self.killed += 1
        self.code = -9

    def wait(self, timeout):
        self.waited += 1
        if self.code is not None:
            return self.code
        if self.exit_state == "timeout":
            raise subprocess.TimeoutExpired(["fixture"], timeout)
        self.code = self.exit_state
        return self.code


def capture_oracle(events, cap, exit_state):
    payload = b""
    for value in events:
        if value == "error":
            return "read", None, 1
        if value is None:
            continue
        payload += value
        if len(payload) > cap:
            return "overflow", None, 1
    if exit_state == "timeout":
        return "timeout", None, 1
    if exit_state != 0:
        return "nonzero", None, 0
    return "accepted", payload, 0


def capture_cases(candidate):
    cases = mismatches = 0
    witnesses = {}
    for cap in range(1, 5):
        for length in range(4):
            for events in itertools.product((b"a", b"bc", b"def", None, "error"), repeat=length):
                for exit_state in (0, 7, "timeout"):
                    expected = capture_oracle(events, cap, exit_state)
                    child = SyntheticChild(events, exit_state)
                    now = [0.0]
                    def set_blocking(fd, value, child=child):
                        if fd != 123 or value is not False:
                            raise OSError("unexpected pipe setup")
                        child.stdout.nonblocking = True

                    def sleep(seconds, now=now):
                        now[0] += seconds

                    with (
                        patch.object(probe.subprocess, "Popen", return_value=child) as launch,
                        patch.object(probe.os, "set_blocking", side_effect=set_blocking),
                        patch.object(probe.time, "monotonic", side_effect=lambda now=now: now[0]),
                        patch.object(probe.time, "sleep", side_effect=sleep),
                    ):
                        result = None
                        try:
                            result = candidate(["fixture"], 1, limit=cap)
                            category = "accepted"
                        except probe.ProbeError as exc:
                            msg = str(exc)
                            category = ("overflow" if "byte limit" in msg else
                                        "read" if "could not be read" in msg else
                                        "nonzero" if "successfully" in msg else "timeout")
                        except (IndexError, OSError, ValueError):
                            category = "unexpected"
                    match = ((category, result, child.killed) == expected
                             and child.stdout.closed == 1 and child.stdout.nonblocking
                             and launch.call_count == 1 and child.code is not None)
                    mismatches += int(not match)
                    witnesses[expected[0]] = witnesses.get(expected[0], 0) + 1
                    cases += 1
    return dict(cases=cases, mismatches=mismatches, witnesses=witnesses)


def capture_mutant(source, anchor, replacement):
    if source.count(anchor) != 1:
        raise SystemExit("Capture mutation anchor missing or ambiguous")
    namespace = dict(vars(probe))
    exec(compile(source.replace(anchor, replacement), "<capture-mutant>", "exec"), namespace)
    return namespace["_capture_cli_stdout"]


SOURCE_SHA256 = "d7a6719e4041dcbd74910af7ac03666cfec23ade075952826ea040821da01d44"


def require_source(actual, expected, digest):
    try:
        if actual.resolve(strict=True) != expected.resolve(strict=True):
            raise SystemExit("Imported module is not the repository candidate")
        value = hashlib.sha256(expected.read_bytes()).hexdigest()
    except OSError as exc:
        raise SystemExit("Repository candidate is unavailable") from exc
    if value != digest:
        raise SystemExit("Repository candidate digest mismatch")
    return value


def source_controls(expected):
    with tempfile.TemporaryDirectory() as directory:
        copy = Path(directory) / "callback_probe.py"
        copy.write_bytes(expected.read_bytes())
        invalid = ((copy, expected, SOURCE_SHA256),
                   (expected, expected, "0" * 64),
                   (copy.with_suffix(".missing"), expected, SOURCE_SHA256))
        refused = 0
        for args in invalid:
            try:
                require_source(*args)
            except SystemExit:
                refused += 1
        if refused != len(invalid):
            raise SystemExit("Source admission negative control survived")
        return refused


def main() -> None:
    expected = Path(__file__).resolve().parents[2] / "src/agentops/callback_probe.py"
    digest = require_source(Path(probe.__file__), expected, SOURCE_SHA256)
    source_negatives = source_controls(expected)
    receipt = evaluate(_append_bounded)
    controls = ("accepted", "refused", "exact", "over")
    if receipt["mismatches"] or not all(receipt[k] for k in controls):
        raise SystemExit("Candidate mismatch or vacuous controls")
    source = inspect.getsource(_append_bounded)
    mutants = {}
    for name in ("reject_exact", "allow_one_extra", "mutate_before_reject", "drop_valid"):
        mutants[name] = evaluate(mutate(source, name))["mismatches"]
    if not all(mutants.values()):
        raise SystemExit("Mutation survived")
    capture = capture_cases(probe._capture_cli_stdout)
    if capture["mismatches"] or set(capture["witnesses"]) != {
        "accepted", "read", "overflow", "timeout", "nonzero"
    }:
        raise SystemExit("Capture oracle mismatch or vacuous outcome")
    capture_source = inspect.getsource(probe._capture_cli_stdout)
    capture_mutants = {}
    for name, anchor, replacement in (
        ("truncate_at_exact", "limit - len(output) + 1", "limit - len(output)"),
        ("skip_exit_status", "if returncode != 0:", "if False:"),
        ("skip_nonblocking", "os.set_blocking(stream.fileno(), False)", "pass"),
        ("skip_close", "stream.close()", "pass"),
        ("skip_kill", "proc.kill()", "pass"),
    ):
        capture_mutants[name] = capture_cases(
            capture_mutant(capture_source, anchor, replacement)
        )["mismatches"]
    if not all(capture_mutants.values()):
        raise SystemExit("Capture mutation survived")
    print(json.dumps({
        "source_sha256": digest, "source_negative_controls": source_negatives,
        "prefix_model": receipt, "mutants": mutants,
        "capture_model": capture, "capture_mutants": capture_mutants,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
