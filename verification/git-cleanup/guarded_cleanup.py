"""Synthetic-only guarded cleanup reference. No arbitrary-repository entry point.

Construction creates a new disposable Git fixture. The in-process authority,
clock, lease and journal are deliberately not claims about actual user sessions,
CI policy, provider writers, durable recovery, or live deletion permission.
"""
from __future__ import annotations

import os
import tempfile
import uuid
from dataclasses import dataclass, replace
from pathlib import Path

from check import directory_identity, fixture, registered_fixture, run
from decision import decide, git, worktrees

BRANCH = "refs/heads/topic"
POLICY = "synthetic-ci-v1"


@dataclass(frozen=True)
class Job:
    name: str
    job_id: int
    conclusion: str


@dataclass(frozen=True)
class Ci:
    repository_id: int
    pr: int
    target: str
    integration: str
    policy: str
    workflow: int
    run: int
    attempt: int
    jobs: tuple[Job, ...]


@dataclass(frozen=True)
class Evidence:
    owner: str
    authorized: bool
    dependency_free: bool
    all_writers_known: bool
    sessions: tuple
    ci: Ci


@dataclass(frozen=True)
class Plan:
    epoch: int
    phase: str
    issued: int
    expires: int
    target_tip: str
    head: str


@dataclass(frozen=True)
class VerifiedStep:
    kind: str
    capability: object
    head: str
    worktree: str


@dataclass(frozen=True)
class Receipt:
    decision: str
    reason: str
    phase: str
    steps: tuple[str, ...]
    evidence: str = "SYNTHETIC_ONLY"
    apply_authorized: bool = False
    remote_writes: int = 0


def ci_matches(actual, expected):
    if type(actual) is not Ci or type(actual.jobs) is not tuple:
        return False
    integers = (actual.repository_id, actual.pr, actual.workflow, actual.run, actual.attempt)
    if any(type(value) is not int or value <= 0 for value in integers):
        return False
    if any(type(value) is not str for value in (actual.target, actual.integration, actual.policy)):
        return False
    if any(type(job) is not Job or type(job.job_id) is not int or job.job_id <= 0
           or type(job.name) is not str or type(job.conclusion) is not str
           for job in actual.jobs):
        return False
    return actual == expected


def evidence_reason(evidence, expected_ci):
    # Only internal synthetic authority produces these facts. This function
    # does not authenticate caller-supplied evidence for a real repository.
    if (type(evidence) is not Evidence or type(evidence.owner) is not str
            or evidence.owner != "synthetic-owner"):
        return "OWNERSHIP_UNKNOWN"
    if evidence.authorized is not True:
        return "AUTHORIZATION_UNKNOWN"
    if evidence.dependency_free is not True:
        return "DEPENDENCY_UNKNOWN_OR_PRESENT"
    if evidence.all_writers_known is not True:
        return "WRITER_EXCLUSION_UNKNOWN"
    if (type(evidence.sessions) is not tuple
            or any(type(session) is not tuple or any(type(v) is not str for v in session)
                   for session in evidence.sessions)
            or evidence.sessions != (("synthetic-owner", "linked", "idle"),)):
        return "SESSION_UNKNOWN_OR_ACTIVE"
    if not ci_matches(evidence.ci, expected_ci):
        return "CI_AUTHORITY_UNKNOWN"
    return None


class RepoLease:
    """Exclusive directory in fixture common Git directory; cooperative only."""
    def __init__(self, path: Path):
        self.path = path
        self.marker = path / "owner"
        self.token = uuid.uuid4().hex
        self.identity = None

    def acquire(self):
        try:
            self.path.mkdir()
        except OSError:
            return False
        try:
            self.identity = directory_identity(self.path)
            with self.marker.open("x", encoding="ascii") as stream:
                stream.write(self.token)
            return self.held()
        except (OSError, AssertionError):
            # Ambiguous creation: preserve the lock, never take over.
            return False

    def held(self):
        try:
            return (self.identity is not None
                    and directory_identity(self.path) == self.identity
                    and not self.marker.is_symlink()
                    and self.marker.is_file() and self.marker.stat().st_size == 32
                    and self.marker.read_text(encoding="ascii") == self.token)
        except (OSError, AssertionError, UnicodeError):
            return False

    def release(self):
        if not self.held():
            return False
        try:
            self.marker.unlink()
            self.path.rmdir()
            return True
        except OSError:
            return False


class FixtureWorld:
    """Owns only resources created afresh by this test process.

    No parameter accepts a repository path, ref, command, or raw prior receipt.
    Plan identity and partial receipts are in-process capabilities, not durable
    authorization. A restart or unknown absence is not recoverable here.
    """
    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="agentops-guarded-cleanup-")
        self.root = Path(self.tmp.name).resolve()
        self.repo, self.wt, self.obs = fixture(self.root / "case-guarded")
        self.repo, self.wt = self.repo.resolve(), self.wt.resolve()
        self.policy = Ci(1, 1, "main", self.obs.integration, POLICY, 42, 71, 1,
                         (Job("linux", 80, "success"), Job("windows", 81, "success")))
        self.evidence = Evidence("synthetic-owner", True, True, True,
                                 (("synthetic-owner", "linked", "idle"),), self.policy)
        self.epoch = 0
        self.tick = 100
        self._phase = "PENDING"
        self._steps = ()
        self._capability = object()
        self._worktree_receipt = None
        self._local_receipt = None
        self._issued = None
        self.lock_path = self.repo / ".git" / "guarded-fixture-cleanup.lock"

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.tmp.cleanup()

    @property
    def phase(self):
        return self._phase

    @property
    def steps(self):
        return self._steps

    def _step(self, kind):
        return VerifiedStep(kind, self._capability, self.obs.merged_head, str(self.wt))

    def _journal_valid(self):
        if self._phase == "PENDING":
            return (self._steps == () and self._worktree_receipt is None
                    and self._local_receipt is None)
        if self._phase == "WORKTREE_REMOVED":
            return (self._steps == ("WORKTREE_VERIFIED_REMOVED",)
                    and self._worktree_receipt == self._step("worktree")
                    and self._local_receipt is None)
        if self._phase == "COMPLETE":
            return (self._steps == ("WORKTREE_VERIFIED_REMOVED", "LOCAL_VERIFIED_REMOVED")
                    and self._worktree_receipt == self._step("worktree")
                    and self._local_receipt == self._step("local"))
        return self._phase == "UNCERTAIN"

    def change(self, **fields):
        # Synthetic fixture-only authoritative state mutation; each change
        # invalidates older plans, even if the value is later restored.
        self.evidence = replace(self.evidence, **fields)
        self.epoch += 1

    def answer(self, reason, decision="HOLD"):
        return Receipt(decision, reason, self.phase, tuple(self.steps))

    def _registered(self):
        registered_fixture(self.root, self.repo, self.wt, self.obs)

    def _actual(self, expected_phase):
        self._registered()
        if expected_phase not in ("PENDING", "WORKTREE_REMOVED") or not self._journal_valid():
            return "JOURNAL_UNVERIFIED", None
        observed = decide(self.repo, self.obs)
        if observed["decision"] != "ELIGIBLE":
            return observed["reason"], None
        if observed["target_tip"] != self.obs.integration:
            return "TARGET_CHANGED", None
        if (observed["local_tip"] != self.obs.merged_head
                or observed["remote_tip"] != self.obs.merged_head):
            return "CANDIDATE_CHANGED", None
        paths = [Path(path).resolve() for path in observed["worktrees"]]
        if expected_phase == "PENDING" and paths != [self.wt]:
            return "WORKTREE_OR_RECEIPT_UNKNOWN", None
        if expected_phase == "WORKTREE_REMOVED" and (paths or os.path.lexists(self.wt)):
            return "WORKTREE_OR_RECEIPT_UNKNOWN", None
        return None, observed

    def _complete_verified(self):
        self._registered()
        if self.phase not in ("WORKTREE_REMOVED", "COMPLETE") or not self._journal_valid():
            return False
        # Terminal replay must not read a changed/configured network destination.
        if Path(self.obs.remote_url).resolve() != (self.repo.parent / "origin.git").resolve():
            return False
        if run(self.repo, "remote", "get-url", "origin") != self.obs.remote_url:
            return False
        if git(self.repo, "show-ref", "--exists", BRANCH).returncode != 2:
            return False
        if os.path.lexists(self.wt) or any(
            Path(item["worktree"]).resolve() == self.wt or item.get("branch") == BRANCH
            for item in worktrees(self.repo)
        ):
            return False
        # The minted destination is a local bare fixture. Inspect it without transport.
        refs = run(self.repo.parent / "origin.git", "show-ref", "--verify",
                   "refs/heads/main", BRANCH).splitlines()
        return set(refs) == {
            self.obs.integration + " refs/heads/main", self.obs.merged_head + " " + BRANCH,
        }

    def plan(self):
        self._issued = None
        try:
            self._registered()
            if not self._journal_valid():
                return self.answer("JOURNAL_UNVERIFIED")
            if os.path.lexists(self.lock_path):
                return self.answer("LEASE_BUSY_OR_UNKNOWN")
            if type(self.tick) is not int or self.tick < 0:
                return self.answer("PLAN_TIME_INVALID")
            reason = evidence_reason(self.evidence, self.policy)
            if reason:
                return self.answer(reason)
            if self.phase == "UNCERTAIN":
                return self.answer("DISCOVERY_REQUIRED")
            if self.phase == "COMPLETE":
                if self._complete_verified():
                    return self.answer("ALREADY_COMPLETE", "SYNTHETIC_COMPLETE")
                return self.answer("COMPLETION_DRIFT")
            # Ref lookup must distinguish existence, absence and error before
            # destructive fixture work; ambiguous older Git is a hard HOLD.
            if git(self.repo, "show-ref", "--exists", BRANCH).returncode != 0:
                return self.answer("REF_EXISTENCE_UNVERIFIED")
            reason, observed = self._actual(self.phase)
            if reason:
                return self.answer(reason)
            self._issued = Plan(self.epoch, self.phase, self.tick, self.tick + 30,
                                observed["target_tip"], observed["local_tip"])
            return self._issued
        except (OSError, RuntimeError, ValueError, AssertionError):
            return self.answer("OBSERVATION_FAILED")

    def _revalidate(self, plan, lease):
        if not lease.held():
            return "LEASE_LOST"
        if not self._journal_valid():
            return "JOURNAL_UNVERIFIED"
        if type(self.tick) is not int or self.tick < plan.issued or self.tick > plan.expires:
            return "PLAN_TIME_INVALID"
        reason = evidence_reason(self.evidence, self.policy)
        if reason:
            return reason
        if self.epoch != plan.epoch:
            return "PLAN_EVIDENCE_CHANGED"
        reason, observed = self._actual(self.phase)
        if reason:
            return reason
        if observed["target_tip"] != plan.target_tip or observed["local_tip"] != plan.head:
            return "PLAN_TIP_CHANGED"
        return None

    def apply(self, plan, fault=None):
        if type(plan) is not Plan or plan is not self._issued or plan.phase != self.phase:
            return self.answer("PLAN_NOT_ISSUED")
        self._issued = None  # one invocation, even if it fails before a write
        if not self._journal_valid():
            return self.answer("JOURNAL_UNVERIFIED")
        if type(self.tick) is not int or self.tick < plan.issued or self.tick > plan.expires:
            return self.answer("PLAN_TIME_INVALID")
        reason = evidence_reason(self.evidence, self.policy)
        if reason:
            return self.answer(reason)
        if self.epoch != plan.epoch:
            return self.answer("PLAN_EVIDENCE_CHANGED")
        if fault not in (None, "late_file", "partial", "ci_after_remove", "session_after_remove",
                         "lease_lost", "cas_race", "verify_failure", "after_verified_delete"):
            return self.answer("UNKNOWN_SYNTHETIC_FAULT")
        try:
            self._registered()
        except (OSError, AssertionError):
            return self.answer("OWNERSHIP_UNKNOWN")
        if self.lock_path != self.repo / ".git" / "guarded-fixture-cleanup.lock":
            return self.answer("OWNERSHIP_UNKNOWN")
        lease = RepoLease(self.lock_path)
        if not lease.acquire():
            return self.answer("LEASE_BUSY_OR_UNKNOWN")
        try:
            outcome = self._apply_locked(plan, lease, fault)
        except (OSError, RuntimeError, ValueError, AssertionError):
            # A command may have acted before failing. Retain prior verified
            # steps and prohibit further action without separate discovery.
            self._phase = "UNCERTAIN"
            outcome = self.answer("DISCOVERY_REQUIRED")
        if not lease.release():
            return (outcome if outcome.reason == "LEASE_LOST"
                    else self.answer("LEASE_RELEASE_UNCONFIRMED"))
        return outcome

    def _apply_locked(self, plan, lease, fault):
        reason = self._revalidate(plan, lease)
        if reason:
            return self.answer(reason)
        if self.phase == "PENDING":
            if fault == "late_file":
                (self.wt / "late.txt").write_text("synthetic valuable file", encoding="utf-8")
            if git(self.repo, "worktree", "remove", str(self.wt)).returncode:
                self._phase = "UNCERTAIN"
                return self.answer("WORKTREE_REMOVE_FAILED")
            if os.path.lexists(self.wt) or any(
                Path(item["worktree"]).resolve() == self.wt for item in worktrees(self.repo)
            ):
                self._phase = "UNCERTAIN"
                return self.answer("WORKTREE_ABSENCE_UNVERIFIED")
            self._worktree_receipt = self._step("worktree")
            self._phase = "WORKTREE_REMOVED"
            self._steps += ("WORKTREE_VERIFIED_REMOVED",)
            if fault == "partial":
                return self.answer("INTERRUPTED_AFTER_WORKTREE")
            if fault == "ci_after_remove":
                self.change(ci=replace(self.policy, attempt=2))
            if fault == "session_after_remove":
                self.change(sessions=(("synthetic-owner", "linked", "active"),))
            if fault == "lease_lost":
                lease.marker.write_text("unknown synthetic owner", encoding="ascii")
        reason = self._revalidate(plan, lease)
        if reason:
            return self.answer(reason)
        if fault == "cas_race":
            # Real noncooperating ref advance in the disposable fixture only.
            new = run(self.repo, "commit-tree", plan.head + "^{tree}", "-p",
                      plan.head, "-m", "synthetic concurrent commit")
            run(self.repo, "update-ref", BRANCH, new, plan.head)
        if git(self.repo, "update-ref", "-d", BRANCH, plan.head).returncode:
            self._phase = "UNCERTAIN"
            return self.answer("CAS_REF_CHANGED_OR_FAILED")
        if fault == "verify_failure" or not self._complete_verified():
            self._phase = "UNCERTAIN"
            return self.answer("LOCAL_ABSENCE_UNVERIFIED")
        self._local_receipt = self._step("local")
        self._phase = "COMPLETE"
        self._steps += ("LOCAL_VERIFIED_REMOVED",)
        if fault == "after_verified_delete":
            return self.answer("INTERRUPTED_AFTER_VERIFIED_LOCAL")
        return self.answer("LOCAL_REMOVED_REMOTE_RETAINED", "SYNTHETIC_COMPLETE")
