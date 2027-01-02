"""A durable synthetic worker-restart reference, never a live Git executor.

An in-memory supervisor creates and retains the only minted disposable fixture,
journal key and monotonic anchor. Fresh worker processes have no repository path,
key, or command authority. The bounded broker performs only existing fixture
operations and two verified, atomically persisted checkpoints. Losing the
supervisor (including power loss) is not recoverable authorization.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import multiprocessing
import os
import secrets
import stat
from dataclasses import asdict

from check import directory_identity, registered_fixture
from guarded_cleanup import FixtureWorld, Plan, RepoLease

STAGES = ("PENDING", "WORKTREE_PREPARED", "WORKTREE_VERIFIED", "LOCAL_PREPARED", "COMPLETE")
MAX_BYTES = 4096
FAULTS = (None, "before_prepare", "after_prepare", "after_execute", "after_verify",
          "lost_session", "lost_lease", "wrong_message")
ZERO = "0" * 64
atomic_replace = os.replace


def canonical(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, sort_keys=True,
                      separators=(",", ":")).encode("ascii")


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def hex_digest(value):
    return (type(value) is str and len(value) == 64
            and all(letter in "0123456789abcdef" for letter in value))


def pairs_unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate")
        result[key] = value
    return result


def fail_constant(_value):
    raise ValueError("nonfinite")


def signed(record, key):
    tag = hmac.new(key, canonical(record), hashlib.sha256).hexdigest()
    return canonical({"record": record, "mac": tag})


def decode(raw, key, fixture):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("journal size")
    value = json.loads(raw.decode("ascii"), object_pairs_hook=pairs_unique,
                       parse_constant=fail_constant)
    if (type(value) is not dict or set(value) != {"record", "mac"}
            or not hex_digest(value["mac"]) or canonical(value) != raw):
        raise ValueError("journal envelope")
    record = value["record"]
    if (type(record) is not dict
            or set(record) != {"version", "fixture", "seq", "stage", "previous"}
            or type(record["version"]) is not int or record["version"] != 1
            or record["fixture"] != fixture
            or type(record["seq"]) is not int or not 0 <= record["seq"] < len(STAGES)
            or record["stage"] != STAGES[record["seq"]]
            or not hex_digest(record["previous"])
            or (record["seq"] == 0) != (record["previous"] == ZERO)):
        raise ValueError("journal binding")
    own_mac = hmac.new(key, canonical(record), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(value["mac"], own_mac):
        raise ValueError("journal authentication")
    return record


def regular_identity(info):
    if (not stat.S_ISREG(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & 0x400):
        raise ValueError("journal not ordinary file")
    return info.st_dev, info.st_ino, info.st_size


class Journal:
    """Only constructed from the minted supervisor fixture, not disk input."""

    def __init__(self, world):
        if type(world) is not FixtureWorld:
            raise ValueError("not a minted fixture")
        registered_fixture(world.root, world.repo, world.wt, world.obs)
        self.world = world
        self.directory = world.root / "durable-journal"
        self.directory.mkdir()
        self.identity = directory_identity(self.directory)
        self.path = self.directory / "state.json"
        self.key = secrets.token_bytes(32)
        self.fixture = self.binding()
        self.anchor = None
        self.poisoned = False
        self.write(0, ZERO)

    def binding(self):
        world = self.world
        record = registered_fixture(world.root, world.repo, world.wt, world.obs)
        return digest(canonical({
            "root": str(world.root), "repository": str(world.repo),
            "worktree": str(world.wt), "directory": self.identity,
            "resources": record.identities, "linked_resource": record.worktree_identity,
            "origin": world.obs.remote_url, "head": world.obs.merged_head,
            "target": world.obs.integration, "policy": asdict(world.policy),
        }))

    def registered(self):
        if (self.directory != self.world.root / "durable-journal"
                or directory_identity(self.directory) != self.identity
                or self.path != self.directory / "state.json"
                or self.binding() != self.fixture):
            raise ValueError("journal fixture binding changed")

    def read_raw(self):
        self.registered()
        before = regular_identity(self.path.lstat())
        if not 0 < before[2] <= MAX_BYTES:
            raise ValueError("journal size")
        with self.path.open("rb") as stream:
            if regular_identity(os.fstat(stream.fileno())) != before:
                raise ValueError("journal file changed")
            raw = stream.read(MAX_BYTES + 1)
        if (regular_identity(self.path.lstat()) != before or len(raw) != before[2]):
            raise ValueError("journal file changed")
        return raw

    def read(self):
        if self.poisoned:
            raise ValueError("journal persistence uncertain")
        raw = self.read_raw()
        if digest(raw) != self.anchor:
            raise ValueError("journal rollback or changed anchor")
        return decode(raw, self.key, self.fixture)

    def write(self, seq, previous):
        self.registered()
        record = {"version": 1, "fixture": self.fixture, "seq": seq,
                  "stage": STAGES[seq], "previous": previous}
        raw = signed(record, self.key)
        temporary = self.directory / ("pending-" + secrets.token_hex(16))
        try:
            # File content flush before atomic same-directory replace.
            with temporary.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            # Existing destination must be the exact admitted ordinary file.
            if self.anchor is None:
                if os.path.lexists(self.path):
                    raise ValueError("unexpected genesis file")
            elif digest(self.read_raw()) != self.anchor:
                raise ValueError("journal changed before replace")
            atomic_replace(temporary, self.path)
            # POSIX directory metadata is also flushed. Windows does not provide
            # a portable Python directory fsync; process restart only is claimed.
            if os.name == "posix":
                fd = os.open(self.directory, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            if self.read_raw() != raw or decode(raw, self.key, self.fixture) != record:
                raise ValueError("journal write readback")
            self.anchor = digest(raw)
        except (OSError, ValueError, AssertionError):
            # Preserve uncertain artifacts; no retry, rollback or takeover.
            self.poisoned = True
            raise

    def advance(self, expected, new):
        present = self.read()
        if (present["stage"] != expected or STAGES.index(new) != present["seq"] + 1):
            raise ValueError("journal transition")
        self.write(present["seq"] + 1, self.anchor)


def worker(conn, fault):
    """No path, key, Git argv, authority or other input to a fresh process."""
    try:
        if fault == "before_prepare":
            os._exit(71)
        if fault == "wrong_message":
            conn.send_bytes(b"unexpected")
            return
        for message, crash in ((b"prepare", "after_prepare"),
                               (b"execute", "after_execute"),
                               (b"verify", "after_verify")):
            conn.send_bytes(message)
            if not conn.poll(180) or conn.recv_bytes(16) != b"ok":
                return
            if fault == crash:
                os._exit(71)
    except (OSError, EOFError):
        return
    finally:
        conn.close()


class DurableFixture:
    """Retains only trusted supervisor authority upon worker restart."""

    def __init__(self):
        self.world = FixtureWorld()
        try:
            self.journal = Journal(self.world)
        except (OSError, ValueError, AssertionError, TypeError):
            self.world.__exit__()
            raise
        self.lock = self.journal.directory / "cooperative-worker.lock"
        self.last_exit = None
        self.worker_count = 0
        self.apply_count = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.world.__exit__()

    def recover(self):
        # Disk alone cannot establish ownership. The still-live supervisor
        # checks its original fixture registration, key and latest anchor.
        record = self.journal.read()
        stage = record["stage"]
        if stage in ("WORKTREE_PREPARED", "LOCAL_PREPARED"):
            return "UNCERTAIN", None
        world = self.world
        # Drop all previous per-worker plan and receipt objects. Only exact
        # authenticated verified journal stages mint new in-memory receipts.
        world._issued = None
        world._capability = object()
        world._phase = {"PENDING": "PENDING", "WORKTREE_VERIFIED": "WORKTREE_REMOVED",
                        "COMPLETE": "COMPLETE"}[stage]
        world._steps = ()
        world._worktree_receipt = None
        world._local_receipt = None
        if stage in ("WORKTREE_VERIFIED", "COMPLETE"):
            world._worktree_receipt = world._step("worktree")
            world._steps += ("WORKTREE_VERIFIED_REMOVED",)
        if stage == "COMPLETE":
            world._local_receipt = world._step("local")
            world._steps += ("LOCAL_VERIFIED_REMOVED",)
        plan = world.plan()
        if stage == "COMPLETE":
            return ("COMPLETE" if plan.reason == "ALREADY_COMPLETE" else "HOLD"), None
        return (stage, plan) if type(plan) is Plan else ("HOLD", None)

    def step(self, fault=None):
        if fault not in FAULTS or self.lock != self.journal.directory / "cooperative-worker.lock":
            return "HOLD"
        try:
            self.journal.registered()
        except (OSError, ValueError, AssertionError, TypeError):
            return "HOLD"
        lease = RepoLease(self.lock)
        if not lease.acquire():
            return "HOLD"
        outcome = "HOLD"
        try:
            outcome = self._leased_step(lease, fault)
        except (OSError, RuntimeError, EOFError, ValueError, AssertionError, TypeError):
            outcome = "HOLD"
        finally:
            if not lease.release():
                outcome = "HOLD"
        return outcome

    def _leased_step(self, lease, fault):
        stage, plan = self.recover()
        if stage not in ("PENDING", "WORKTREE_VERIFIED"):
            return stage if stage == "COMPLETE" else "HOLD"
        prepared, verified = (("WORKTREE_PREPARED", "WORKTREE_VERIFIED")
                              if stage == "PENDING" else ("LOCAL_PREPARED", "COMPLETE"))
        ctx = multiprocessing.get_context("spawn")
        parent, child = ctx.Pipe()
        process = ctx.Process(target=worker, args=(child, fault))
        proof = None
        outcome = "HOLD"
        process.start()
        self.worker_count += 1
        child.close()
        try:
            for expected in (b"prepare", b"execute", b"verify"):
                if not parent.poll(15) or parent.recv_bytes(16) != expected:
                    break
                if not lease.held():
                    break
                if expected == b"prepare":
                    self.journal.advance(stage, prepared)
                    if fault == "lost_session":
                        self.world.change(sessions=(("synthetic-owner", "linked", "active"),))
                    if fault == "lost_lease":
                        lease.marker.write_text("foreign synthetic session", encoding="ascii")
                elif expected == b"execute":
                    if self.journal.read()["stage"] != prepared:
                        break
                    self.apply_count += 1
                    proof = self.world.apply(plan, "partial" if stage == "PENDING" else None)
                else:
                    if proof is None or self.journal.read()["stage"] != prepared:
                        break
                    # Actual existing fixture verifier and fresh readback are
                    # required after the effect before any verified checkpoint.
                    fresh = self.world.plan()
                    if stage == "PENDING":
                        accepted = (proof.reason == "INTERRUPTED_AFTER_WORKTREE"
                                    and proof.steps == ("WORKTREE_VERIFIED_REMOVED",)
                                    and type(fresh) is Plan and fresh.phase == "WORKTREE_REMOVED")
                    else:
                        accepted = (proof.decision == "SYNTHETIC_COMPLETE"
                                    and proof.remote_writes == 0
                                    and fresh.reason == "ALREADY_COMPLETE")
                    if not accepted:
                        break
                    self.journal.advance(prepared, verified)
                    outcome = verified
                parent.send_bytes(b"ok")
        finally:
            parent.close()
            process.join(5)
            if process.is_alive():
                process.terminate()
                process.join(5)
            self.last_exit = process.exitcode
            if not process.is_alive():
                process.close()
        # Acknowledged verified state survives a worker death, not an
        # uncertain PREPARED state. No retry occurs within an invocation.
        return outcome if self.last_exit in (0, 71) else "HOLD"
