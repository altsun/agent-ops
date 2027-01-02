"""Independent bounded authority oracle and actual disposable Git fault controls."""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import types
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from itertools import product
from pathlib import Path

import guarded_cleanup as gc
from decision import git

HERE = Path(__file__).parent
H = "a" * 40


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def evidence(module):
    ci = module.Ci(1, 1, "main", H, "synthetic-ci-v1", 42, 71, 1,
                   (module.Job("linux", 80, "success"), module.Job("windows", 81, "success")))
    valid = module.Evidence("synthetic-owner", True, True, True,
                            (("synthetic-owner", "linked", "idle"),), ci)
    return valid, ci


def variations(module):
    valid, ci = evidence(module)
    return valid, ci, (
        ("owner", {"owner": "foreign"}, "OWNERSHIP_UNKNOWN"),
        ("auth", {"authorized": False}, "AUTHORIZATION_UNKNOWN"),
        ("dependency", {"dependency_free": False}, "DEPENDENCY_UNKNOWN_OR_PRESENT"),
        ("writer", {"all_writers_known": False}, "WRITER_EXCLUSION_UNKNOWN"),
        ("session", {"sessions": (("synthetic-owner", "linked", "active"),)},
         "SESSION_UNKNOWN_OR_ACTIVE"),
        ("ci", {"ci": replace(ci, integration="b" * 40)}, "CI_AUTHORITY_UNKNOWN"),
    )


def model():
    valid, ci, variants = variations(gc)
    labels = frozenset(name for name, _, _ in variants)
    total = positive = fp = fn = 0
    for bits in product((False, True), repeat=len(variants)):
        present = frozenset(v[0] for v, yes in zip(variants, bits, strict=True) if yes)
        fields = {}
        for (_, bad, _), yes in zip(variants, bits, strict=True):
            if not yes:
                fields.update(bad)
        actual = gc.evidence_reason(replace(valid, **fields), ci) is None
        expected = present == labels
        fp += int(actual and not expected)
        fn += int(expected and not actual)
        total += 1
        positive += int(actual)
    check(total == 64 and positive == 1 and fp == fn == 0, "authority model mismatch")
    for _name, bad, expected in variants:
        check(gc.evidence_reason(replace(valid, **bad), ci) == expected, "specific reason")
    malformed = [
        replace(ci, repository_id=True), replace(ci, pr=1.0), replace(ci, workflow=42.0),
        replace(ci, run=71.0), replace(ci, attempt=True), replace(ci, target="other"),
        replace(ci, policy="submitted-policy"), replace(ci, jobs=()),
        replace(ci, jobs=(ci.jobs[0], ci.jobs[0])),
        replace(ci, jobs=(replace(ci.jobs[0], job_id=80.0), ci.jobs[1])),
        replace(ci, jobs=(replace(ci.jobs[0], conclusion="skipped"), ci.jobs[1])),
        replace(ci, jobs=(replace(ci.jobs[0], conclusion="pending"), ci.jobs[1])),
    ]
    for bad in malformed:
        check(gc.evidence_reason(replace(valid, ci=bad), ci) == "CI_AUTHORITY_UNKNOWN",
              "typed exact CI binding")
    # Independent set-based transition oracle: one admissible mutation at a
    # phase with all necessary conditions plus prior verified worktree absence.
    # It is a reference model, not a claim about all concurrent processes.
    required = frozenset(("issued", "fresh", "owned", "ci", "session", "lease", "before"))
    transitions = 0
    for phase in ("PENDING", "WORKTREE_REMOVED", "COMPLETE", "UNCERTAIN"):
        for flags in product((False, True), repeat=len(required)):
            known = frozenset(k for k, flag in zip(sorted(required), flags, strict=True) if flag)
            allowed = required <= known and phase in ("PENDING", "WORKTREE_REMOVED")
            derived = (len(known) == len(required) and phase not in ("COMPLETE", "UNCERTAIN"))
            check(allowed == derived, "state reference mismatch")
            transitions += 1
    return {"authority_worlds": total, "admitted": positive, "typed_ci_negatives": len(malformed),
            "reason_controls": len(variants), "FP": fp, "FN": fn, "transition_model": transitions}


def remote_preserved(world):
    value = gc.run(world.repo, "ls-remote", "origin", gc.BRANCH).split()
    check(value == [world.obs.merged_head, gc.BRANCH], "remote fixture branch modified")


def untouched(world):
    check(world.wt.exists()
          and gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head
          and world.steps == (), "fixture changed before admission")
    remote_preserved(world)


def complete(world, result):
    check(result.decision == "SYNTHETIC_COMPLETE"
          and result.steps == ("WORKTREE_VERIFIED_REMOVED", "LOCAL_VERIFIED_REMOVED")
          and result.remote_writes == 0 and result.apply_authorized is False,
          "completion receipt")
    check(git(world.repo, "show-ref", "--exists", gc.BRANCH).returncode == 2
          and not os.path.lexists(world.wt), "completion postconditions")
    remote_preserved(world)


def phase_controls():
    cases = 0
    with gc.FixtureWorld() as world:
        # Fixture authority refusals and typed provenance produce no writes.
        initial = world.evidence
        for fields, reason in (
            ({"owner": "foreign"}, "OWNERSHIP_UNKNOWN"),
            ({"authorized": False}, "AUTHORIZATION_UNKNOWN"),
            ({"dependency_free": False}, "DEPENDENCY_UNKNOWN_OR_PRESENT"),
            ({"all_writers_known": None}, "WRITER_EXCLUSION_UNKNOWN"),
            ({"sessions": (("synthetic-owner", "linked", "active"),)}, "SESSION_UNKNOWN_OR_ACTIVE"),
            ({"ci": replace(world.policy, attempt=True)}, "CI_AUTHORITY_UNKNOWN"),
        ):
            world.change(**fields)
            check(world.plan().reason == reason, reason)
            untouched(world)
            world.evidence = initial
            world.epoch += 1
            cases += 1
        plan = world.plan()
        check(type(plan) is gc.Plan, "positive plan (Git --exists required)")
        check(world.apply(replace(plan)).reason == "PLAN_NOT_ISSUED", "forged plan")
        untouched(world)
        cases += 1
        world.change(authorized=True)  # same value, new coordinator epoch
        check(world.apply(plan).reason == "PLAN_EVIDENCE_CHANGED", "epoch replay")
        untouched(world)
        cases += 1
        for tick in (99, 131):
            plan = world.plan()
            world.tick = tick
            check(world.apply(plan).reason == "PLAN_TIME_INVALID", "clock fence")
            world.tick = 100
            untouched(world)
            cases += 1
        # Actual filesystem mkdir exclusion for competing synthetic writers.
        plan = world.plan()
        contenders = [gc.RepoLease(world.lock_path) for _ in range(8)]
        barrier = threading.Barrier(len(contenders))
        def acquire(lease):
            barrier.wait(timeout=5)
            return lease.acquire()
        with ThreadPoolExecutor(max_workers=len(contenders)) as executor:
            won = list(executor.map(acquire, contenders))
        check(sum(won) == 1, "lease race winners")
        winner = contenders[won.index(True)]
        check(world.apply(plan).reason == "LEASE_BUSY_OR_UNKNOWN", "busy lease")
        check(world.plan().reason == "LEASE_BUSY_OR_UNKNOWN", "preview busy lease")
        check(winner.held() and winner.release(), "loser changed lease")
        untouched(world)
        cases += 1
        plan = world.plan()
        normal_lock = world.lock_path
        world.lock_path = world.root / "unregistered-lock"
        check(world.apply(plan).reason == "OWNERSHIP_UNKNOWN"
              and not world.lock_path.exists(), "wrong lock path")
        world.lock_path = normal_lock
        untouched(world)
        cases += 1
        plan = world.plan()
        complete(world, world.apply(plan))
        check(world.apply(plan).reason == "PLAN_NOT_ISSUED", "completed plan replay")
        original_run = gc.run
        attempts = []

        def observe(repo, *args):
            if repo == world.repo.parent / "origin.git" and args[0] == "show-ref":
                attempts.append(args)
            return original_run(repo, *args)

        gc.run = observe
        try:
            again = world.plan()
        finally:
            gc.run = original_run
        check(again.reason == "ALREADY_COMPLETE" and again.decision == "SYNTHETIC_COMPLETE",
              "idempotent completion")
        check(attempts == [("show-ref", "--verify", "refs/heads/main", gc.BRANCH)],
              "completion did not use exact fixture destination")
        complete(world, again)
        cases += 2
        # A synthetic origin configuration drift must HOLD before any remote read.
        gc.run(world.repo, "remote", "set-url", "origin", str(world.root / "missing-origin.git"))
        attempts.clear()
        gc.run = observe
        try:
            drifted = world.plan()
        finally:
            gc.run = original_run
        check(drifted.reason == "COMPLETION_DRIFT" and not attempts,
              "terminal origin drift was observed remotely")
        check(git(world.repo, "show-ref", "--exists", gc.BRANCH).returncode == 2
              and not os.path.lexists(world.wt), "terminal drift changed prior completion")
        gc.run(world.repo, "remote", "set-url", "origin", world.obs.remote_url)
        remote_preserved(world)
        cases += 1

    for fault, reason in (
        ("partial", "INTERRUPTED_AFTER_WORKTREE"),
        ("ci_after_remove", "CI_AUTHORITY_UNKNOWN"),
        ("session_after_remove", "SESSION_UNKNOWN_OR_ACTIVE"),
    ):
        with gc.FixtureWorld() as world:
            plan = world.plan()
            result = world.apply(plan, fault)
            check(result.reason == reason and result.steps == ("WORKTREE_VERIFIED_REMOVED",)
                  and not world.wt.exists()
                  and gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head,
                  "verified partial receipt")
            check(world.apply(plan).reason == "PLAN_NOT_ISSUED", "partial replay")
            remote_preserved(world)
            if fault == "ci_after_remove":
                check(world.plan().reason == "CI_AUTHORITY_UNKNOWN", "fresh CI still unknown")
                world.change(ci=world.policy)
            if fault == "session_after_remove":
                check(world.plan().reason == "SESSION_UNKNOWN_OR_ACTIVE", "fresh session unknown")
                world.change(sessions=(("synthetic-owner", "linked", "idle"),))
            fresh = world.plan()
            complete(world, world.apply(fresh))
            cases += 1

    with gc.FixtureWorld() as world:
        result = world.apply(world.plan(), "late_file")
        check(result.reason == "WORKTREE_REMOVE_FAILED" and result.phase == "UNCERTAIN",
              "late file refusal")
        check((world.wt / "late.txt").read_text(encoding="utf-8") == "synthetic valuable file",
              "late file lost")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head
              and world.plan().reason == "DISCOVERY_REQUIRED", "blind retry")
        remote_preserved(world)
        cases += 1
    with gc.FixtureWorld() as world:
        result = world.apply(world.plan(), "cas_race")
        check(result.reason == "CAS_REF_CHANGED_OR_FAILED"
              and result.steps == ("WORKTREE_VERIFIED_REMOVED",), "CAS race refusal")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) != world.obs.merged_head
              and world.plan().reason == "DISCOVERY_REQUIRED", "concurrent ref lost")
        remote_preserved(world)
        cases += 1
    with gc.FixtureWorld() as world:
        result = world.apply(world.plan(), "lease_lost")
        check(result.reason == "LEASE_LOST" and result.steps == ("WORKTREE_VERIFIED_REMOVED",)
              and (world.lock_path / "owner").exists(), "unknown lease removed")
        check(world.plan().reason == "LEASE_BUSY_OR_UNKNOWN", "stale lock takeover")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head,
              "lease drift removed ref")
        remote_preserved(world)
        cases += 1
    with gc.FixtureWorld() as world:
        result = world.apply(world.plan(), "verify_failure")
        check(result.reason == "LOCAL_ABSENCE_UNVERIFIED" and result.phase == "UNCERTAIN"
              and result.steps == ("WORKTREE_VERIFIED_REMOVED",), "uncertain deletion upgraded")
        check(git(world.repo, "show-ref", "--exists", gc.BRANCH).returncode == 2
              and world.plan().reason == "DISCOVERY_REQUIRED", "blind absence recovery")
        remote_preserved(world)
        cases += 1
    with gc.FixtureWorld() as world:
        result = world.apply(world.plan(), "after_verified_delete")
        check(result.reason == "INTERRUPTED_AFTER_VERIFIED_LOCAL", "verified terminal interruption")
        complete(world, world.plan())
        cases += 1
    with gc.FixtureWorld() as world:
        # Actual removal by the test itself, not the coordinator; no journal.
        check(git(world.repo, "worktree", "remove", str(world.wt)).returncode == 0,
              "unreceipted fixture setup")
        check(world.plan().reason == "WORKTREE_OR_RECEIPT_UNKNOWN", "unreceipted absence admitted")
        world._phase = "WORKTREE_REMOVED"  # fabricated phase without minted receipt
        check(world.plan().reason == "JOURNAL_UNVERIFIED", "fabricated partial phase")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head,
              "unreceipted local ref removed")
        remote_preserved(world)
        cases += 1
    return cases


def load_mutant(source, label):
    mod = types.ModuleType("guard_mutant_" + label)
    sys.modules[mod.__name__] = mod
    exec(compile(source, mod.__name__, "exec"), mod.__dict__)
    return mod


def mutations(*, real):
    source = (HERE / "guarded_cleanup.py").read_text(encoding="utf-8")
    targets = [
        ("owner", 'if (type(evidence) is not Evidence or type(evidence.owner) is not str\n'
         '            or evidence.owner != "synthetic-owner"):', "if False:"),
        ("auth", "if evidence.authorized is not True:", "if False:"),
        ("dependency", "if evidence.dependency_free is not True:", "if False:"),
        ("writer", "if evidence.all_writers_known is not True:", "if False:"),
        ("session", 'or evidence.sessions != (("synthetic-owner", "linked", "idle"),)):',
         "or False):"),
        ("ci", "if not ci_matches(evidence.ci, expected_ci):", "if False:"),
    ]
    killed = 0
    for label, old, new in targets:
        check(source.count(old) == 1, "guard mutation selector")
        mod = load_mutant(source.replace(old, new), label)
        valid, ci, variants = variations(mod)
        bad = next(fields for name, fields, _ in variants if name == label)
        check(mod.evidence_reason(replace(valid, **bad), ci) is None, "omission mutant not exposed")
        killed += 1
    if not real:
        return killed, 0
    # Actual source mutation omits mandatory second revalidation. The spy
    # refuses a CAS command once the synthetic CI becomes unknown, so no unsafe
    # mutant deletion is executed. It observes the specific forbidden attempt.
    anchor = ("        reason = self._revalidate(plan, lease)\n        if reason:\n"
              "            return self.answer(reason)\n        if fault == \"cas_race\":")
    check(source.count(anchor) == 1, "post-remove mutation selector")
    mod = load_mutant(source.replace(anchor, '        if fault == "cas_race":'), "postremove")
    with mod.FixtureWorld() as world:
        original = mod.git
        attempted = []
        def intercept(repo, *args):
            if args[:2] == ("update-ref", "-d"):
                attempted.append(args)
                return types.SimpleNamespace(returncode=1)
            return original(repo, *args)
        mod.git = intercept
        result = world.apply(world.plan(), "ci_after_remove")
        check(result.reason == "CAS_REF_CHANGED_OR_FAILED" and len(attempted) == 1,
              "post-remove omission not witnessed")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head,
              "mutant deletion executed")
        remote_preserved(world)
    # The local CAS omission is exercised through the actual mutated path,
    # with a spy refusing the unsafe command before it touches a fixture ref.
    anchor = 'git(self.repo, "update-ref", "-d", BRANCH, plan.head)'
    check(source.count(anchor) == 1, "CAS mutation selector")
    mod = load_mutant(source.replace(anchor, 'git(self.repo, "update-ref", "-d", BRANCH)'),
                      "cas_expected")
    with mod.FixtureWorld() as world:
        original = mod.git
        attempted = []
        def intercept(repo, *args):
            if args[:2] == ("update-ref", "-d"):
                attempted.append(args)
                return types.SimpleNamespace(returncode=1)
            return original(repo, *args)
        mod.git = intercept
        result = world.apply(world.plan())
        check(result.reason == "CAS_REF_CHANGED_OR_FAILED"
              and attempted == [("update-ref", "-d", gc.BRANCH)],
              "missing expected-tip mutation not witnessed")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head,
              "mutant deletion executed")
        remote_preserved(world)
    anchor = 'if not lease.held():\n            return "LEASE_LOST"'
    check(source.count(anchor) == 1, "lease mutation selector")
    mod = load_mutant(source.replace(anchor, 'if False:\n            return "LEASE_LOST"'), "lease")
    with mod.FixtureWorld() as world:
        original = mod.git
        attempted = []
        def intercept(repo, *args):
            if args[:2] == ("update-ref", "-d"):
                attempted.append(args)
                return types.SimpleNamespace(returncode=1)
            return original(repo, *args)
        mod.git = intercept
        result = world.apply(world.plan(), "lease_lost")
        check(result.reason == "LEASE_RELEASE_UNCONFIRMED" and len(attempted) == 1,
              "lease loss omission not witnessed")
        check(gc.run(world.repo, "rev-parse", gc.BRANCH) == world.obs.merged_head,
              "lease mutant deletion executed")
        remote_preserved(world)
    anchor = 'if run(self.repo, "remote", "get-url", "origin") != self.obs.remote_url:'
    check(source.count(anchor) == 1, "terminal origin mutation selector")
    mod = load_mutant(source.replace(anchor, "if False:"), "terminal_origin")
    with mod.FixtureWorld() as world:
        complete(world, world.apply(world.plan()))
        mod.run(world.repo, "remote", "set-url", "origin", str(world.root / "missing-origin.git"))
        original_run = mod.run
        attempted = []

        def refuse_readback(repo, *args):
            if repo == world.repo.parent / "origin.git" and args[0] == "show-ref":
                attempted.append(args)
                raise RuntimeError("synthetic readback inhibited")
            return original_run(repo, *args)

        mod.run = refuse_readback
        try:
            result = world.plan()
        finally:
            mod.run = original_run
        check(result.reason == "OBSERVATION_FAILED"
              and attempted == [("show-ref", "--verify", "refs/heads/main", gc.BRANCH)],
              "terminal origin omission not witnessed")
        check(git(world.repo, "show-ref", "--exists", gc.BRANCH).returncode == 2
              and not os.path.lexists(world.wt), "terminal omission changed prior completion")
        mod.run(world.repo, "remote", "set-url", "origin", world.obs.remote_url)
        remote_preserved(world)
    return killed, 4


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-only", action="store_true")
    parser.add_argument("--unsupported-witness", action="store_true")
    args = parser.parse_args()
    result = model()
    real = not (args.model_only or args.unsupported_witness)
    result["actual_fixture_controls"] = phase_controls() if real else None
    if args.unsupported_witness:
        with gc.FixtureWorld() as world:
            check(world.plan().reason == "REF_EXISTENCE_UNVERIFIED", "unsupported Git not refused")
            untouched(world)
        result["unsupported_git_witness"] = "HOLD_NO_MUTATION"
    model_mutants, actual_mutants = mutations(real=real)
    print(json.dumps({
        **result, "authority_mutants_killed": model_mutants,
        "actual_transition_mutants_killed": actual_mutants,
        "actual_apply": "SYNTHETIC_ONLY" if real else "NOT_RUN",
        "selected_survivors": 0, "live_authority": False, "remote_writes": 0,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
