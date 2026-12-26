"""Bounded refinement check for the actual benchmark command collector."""
import hashlib
import inspect
import itertools
import os
import subprocess
import sys
import time
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'scripts' / 'build_deepseek_review_benchmark.py'
SOURCE_SHA256 = '8acf41578fa6ae211124de44dcad90bcbb5772a24abfe913221caa85d8f94c72'

def need(value, reason):
    if not value:
        raise AssertionError(reason)

def admit_source(path, expected_path, expected_digest):
    need(path.resolve(strict=True) == expected_path.resolve(strict=True), 'wrong source path')
    need(hashlib.sha256(path.read_bytes()).hexdigest() == expected_digest, 'source digest changed')


admit_source(SOURCE, SOURCE, SOURCE_SHA256)
sys.path.insert(0, str(ROOT / 'scripts'))
import build_deepseek_review_benchmark as b
admit_source(Path(b.__file__), SOURCE, SOURCE_SHA256)


def source_controls():
    admit_source(Path(b.__file__), SOURCE, SOURCE_SHA256)
    with tempfile.TemporaryDirectory() as td:
        other = Path(td) / SOURCE.name
        other.write_bytes(SOURCE.read_bytes())
        for path, digest in ((other, SOURCE_SHA256), (SOURCE, '0' * 64)):
            try:
                admit_source(path, SOURCE, digest)
            except AssertionError:
                continue
            raise AssertionError('source admission mutant survived')
    return 3


def expected(events, limit, budget, exit_code, exit_delay):
    # Independent prefix oracle: one scheduler tick per observed event,
    # EOF plus completion delay must fit; first excess prefix is rejected.
    count = 0
    for index, event in enumerate((*events, -1), 1):
        if index > budget:
            return "timeout", b""
        if event == -1:
            if index + exit_delay > budget:
                return "timeout", b""
            return ("invalid", b"") if exit_code else ("ok", b"x" * count)
        count += max(event, 0)
        if count > limit:
            return "invalid", b""
    raise AssertionError("oracle must terminate")

class Runtime:
    def __init__(self, events, code, delay):
        self.events = list((*events, -1))
        self.clock = 0
        self.code = code
        self.delay = delay
        self.closed = False
        self.reaped = False
        self.killed = False
        self.read_count = 0
        self.stdout = self

    def monotonic(self):
        return self.clock

    def sleep(self, interval):
        need(0 < interval <= 0.01, "poll sleep out of scope")

    def fileno(self):
        return 42

    def read(self, count):
        need(count > 0, "invalid read bound")
        self.clock += 1
        self.read_count += 1
        event = self.events.pop(0)
        if event == -1:
            return b""
        if event == 0:
            return None
        if event == -2:
            raise BlockingIOError()
        if event == -3:
            raise OSError('synthetic read error')
        if event == -4:
            raise KeyboardInterrupt()
        # A cap-sentinel read may truncate an event. Any truncation
        # occurs only when the expected next prefix is already oversized.
        if event > count:
            self.events.insert(0, event - count)
        return b"x" * min(count, event)

    def close(self):
        self.closed = True

    def poll(self):
        return self.code if self.reaped else None

    def kill(self):
        self.killed = True

    def wait(self, timeout):
        need(timeout is not None and timeout >= 0, "unbounded wait")
        if self.killed:
            need(timeout <= 1, "unbounded cleanup")
            self.reaped = True
            return -9
        if self.delay > timeout:
            self.clock += timeout
            raise subprocess.TimeoutExpired(["synthetic"], timeout)
        self.clock += self.delay
        self.reaped = True
        return self.code

def invoke(candidate, events, limit, budget, code, delay, setup_error=False):
    r = Runtime(events, code, delay)
    g = candidate.__globals__
    originals = {name: g[name] for name in ("time", "os", "subprocess")}
    def start(command, **opts):
        need(opts["bufsize"] == 0 and opts["stdout"] == subprocess.PIPE
             and opts["stdin"] == opts["stderr"] == subprocess.DEVNULL,
             "unexpected process contract")
        return r
    g["time"] = SimpleNamespace(monotonic=r.monotonic, sleep=r.sleep)
    def set_blocking(fd, mode):
        need(fd == 42 and mode is False, 'blocking pipe')
        if setup_error:
            raise OSError('synthetic pipe setup error')
    g['os'] = SimpleNamespace(set_blocking=set_blocking)
    g["subprocess"] = SimpleNamespace(Popen=start, PIPE=subprocess.PIPE, DEVNULL=subprocess.DEVNULL,
                                      TimeoutExpired=subprocess.TimeoutExpired)
    try:
        try:
            data = candidate(["synthetic"], {}, limit, budget)
            actual = ("ok", data)
        except subprocess.TimeoutExpired:
            actual = ("timeout", b"")
        except b.PilotError:
            actual = ("invalid", b"")
        except KeyboardInterrupt:
            actual = ('interrupt', b'')
        need(r.closed and r.reaped, "direct reader/child not cleaned")
        return actual
    finally:
        g.update(originals)

def worlds(candidate, stop_early=False):
    counts = {"ok": 0, "invalid": 0, "timeout": 0}
    for events, limit, budget, code, delay in itertools.product(
            itertools.product((-2, 0, 1, 2), repeat=3), range(5), range(1, 6), (0, 3), range(3)):
        want = expected(events, limit, budget, code, delay)
        got = invoke(candidate, events, limit, budget, code, delay)
        if want != got:
            raise AssertionError(f"counterexample {events,limit,budget,code,delay}: {want[0]} != {got[0]}")
        counts[want[0]] += 1
    need(all(counts.values()), "vacuous outcome")
    return counts

def extra_controls():
    need(invoke(b.bounded_command, (1, -3, 1), 4, 5, 0, 0) == ('invalid', b''),
         'partial data survived read error')
    need(invoke(b.bounded_command, (1, -4, 1), 4, 5, 0, 0) == ('interrupt', b''),
         'interrupt swallowed or reader leaked')
    need(invoke(b.bounded_command, (1, 1, 1), 4, 5, 0, 0, setup_error=True) == ('invalid', b''),
         'setup error admitted data')
    invalid = [(-1, 1), (b.MAX_GIT_BLOB_BYTES + 1, 1), (True, 1), (1, 0), (1, -1), (1, 301), (1, float('nan')), (1, float('inf')), (1, True)]
    for cap, delay in invalid:
        try:
            b.bounded_command([], {}, cap, delay)
        except b.PilotError:
            continue
        raise AssertionError('invalid budget admitted')
    return len(invalid) + 3


def mutation_controls():
    source = inspect.getsource(b.bounded_command)
    changes = {
        "deadline": ("if remaining <= 0:", "if False:"),
        "byte_cap": ("if len(chunk) > max_bytes - len(output):", "if False:"),
        "exit_status": ('require(code == 0, "local git object or command unavailable")',
                        'require(True, "local git object or command unavailable")'),
        "cleanup": ("stream.close()", "pass"),
        "skip_kill": ("child.kill()", "pass"),
        "blocking": ("os.set_blocking(stream.fileno(), False)", "os.set_blocking(stream.fileno(), True)"),
    }
    for label, (old, new) in changes.items():
        need(source.count(old) == 1, "mutation site changed")
        namespace = dict(b.__dict__)
        exec(compile(source.replace(old, new), "<synthetic mutant>", "exec"), namespace)
        try:
            worlds(namespace["bounded_command"], True)
        except AssertionError:
            continue
        raise AssertionError("mutation survived: " + label)
    return len(changes)

def actual_witness():
    # No Git or model client; synthetic descendant owns inherited stdout
    # briefly, exits on its own. No persistent process or private data.
    env = {k: os.environ[k] for k in ("SYSTEMROOT", "WINDIR", "PATH") if k in os.environ}
    program = ("import subprocess,sys; subprocess.Popen([sys.executable,'-c',"
               "'import time; time.sleep(1.5)'], stdout=sys.stdout, stderr=subprocess.DEVNULL)")
    started = time.monotonic()
    try:
        b.bounded_command([sys.executable, "-c", program], env, 8, timeout=0.2)
    except subprocess.TimeoutExpired:
        elapsed = time.monotonic() - started
    else:
        raise AssertionError("inherited-writer witness accepted")
    need(elapsed < 1.1, "collector waited for descendant EOF")
    print(f"actual inherited-writer deadline witness: {elapsed:.3f}s (0.2s configured)")
    for limit, text, exit_code in ((0, b"", 0), (2, b"xy", 0), (1, b"xy", 0), (2, b"x", 3)):
        command = [sys.executable, "-c", f"import os; os.write(1,{text!r}); raise SystemExit({exit_code})"]
        try:
            data = b.bounded_command(command, env, limit)
        except b.PilotError:
            need(len(text) > limit or exit_code != 0, "valid output refused")
        else:
            need(data == text and len(text) <= limit and exit_code == 0, "invalid output admitted")

if __name__ == "__main__":
    print('source admission controls:', source_controls())
    print("bounded worlds:", worlds(b.bounded_command))
    print("mutants rejected:", mutation_controls())
    print("additional read/setup/budget controls:", extra_controls())
    actual_witness()
