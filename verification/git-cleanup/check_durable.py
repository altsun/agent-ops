"""Independent bounded oracle and actual disposable worker crash controls."""
from __future__ import annotations

import argparse
import json
import types
from dataclasses import replace
from itertools import product
from pathlib import Path

import durable_cleanup as dc
from check import check, run
from check_guarded import load_mutant
from decision import git
from guarded_cleanup import BRANCH, RepoLease


def reject(call):
    try:
        call()
    except (ValueError, OSError, AssertionError, UnicodeError):
        return
    raise AssertionError("unexpectedly accepted")


def envelope(seq=0, fixture="a" * 64, **updates):
    stages = ("PENDING", "WORKTREE_PREPARED", "WORKTREE_VERIFIED", "LOCAL_PREPARED", "COMPLETE")
    result = {"version": 1, "fixture": fixture, "seq": seq, "stage": stages[seq],
              "previous": "0" * 64 if seq == 0 else "b" * 64}
    result.update(updates)
    return result


def oracle():
    key = b"synthetic journal authentication fixture"
    fixture = "a" * 64
    fp = fn = 0
    cases = 0
    admitted = 0
    # Literal independent oracle for the exact five journal records.
    for seq, version, binding, good_stage, good_prev, good_mac in product(
        range(5), (1, True, "1"), (True, False), (True, False), (True, False), (True, False)
    ):
        row = envelope(seq, fixture=fixture if binding else "c" * 64, version=version)
        if not good_stage:
            row["stage"] = "UNKNOWN"
        if not good_prev:
            row["previous"] = "d" * 64 if seq == 0 else "0" * 64
        encoded = dc.signed(row, key if good_mac else b"different")
        expected = (type(version) is int and binding and good_stage and good_prev and good_mac)
        try:
            observed = dc.decode(encoded, key, fixture) == row
        except ValueError:
            observed = False
        fp += observed and not expected
        fn += expected and not observed
        admitted += expected
        cases += 1
    check((fp, fn, admitted) == (0, 0, 5), "typed journal oracle")
    good = dc.signed(envelope(), key)
    check(dc.decode(good, key, fixture) == envelope(), "positive journal")
    malformed = (
        b"", b"x" * (dc.MAX_BYTES + 1), b"\xff",
        good + b" ", b'{"mac":NaN,"record":{}}',
        good.replace(b'"version":1', b'"version":1,"version":1'),
        dc.signed(envelope(seq=2, previous="x" * 64), key),
        dc.signed(envelope(seq=2, stage="COMPLETE"), key),
        dc.signed({**envelope(), "seq": False}, key),
        dc.signed({**envelope(), "unexpected": 0}, key),
    )
    for value in malformed:
        reject(lambda value=value: dc.decode(value, key, fixture))
    return {"journal_worlds": cases, "admitted": admitted, "FP": fp, "FN": fn,
            "literal_invalid": len(malformed)}


def post(world, worktree, ref):
    check(world.wt.exists() == worktree, "worktree postcondition")
    check(git(world.repo, "show-ref", "--exists", BRANCH).returncode == (0 if ref else 2),
          "local ref postcondition")
    if ref:
        check(run(world.repo, "rev-parse", BRANCH) == world.obs.merged_head,
              "local tip changed")
    check(run(world.repo.parent / "origin.git", "show-ref", "--verify", BRANCH)
          == world.obs.merged_head + " " + BRANCH, "bare origin changed")


def stage(durable, expected):
    check(durable.journal.read()["stage"] == expected, "durable stage mismatch")


def controls():
    count = 0
    # Actual worker exited after verified worktree checkpoint. A fresh process
    # recovers authenticated disk state; the forged memory receipt is discarded.
    with dc.DurableFixture() as lane:
        check(lane.step("after_verify") == "WORKTREE_VERIFIED" and lane.last_exit == 71,
              "worker verified crash")
        stage(lane, "WORKTREE_VERIFIED")
        post(lane.world, False, True)
        lane.world._phase = "COMPLETE"
        lane.world._steps = ("invented",)
        lane.world._worktree_receipt = None
        check(lane.step("after_verify") == "COMPLETE" and lane.last_exit == 71,
              "fresh worker failed verified partial recovery")
        post(lane.world, False, False)
        check(lane.worker_count == 2 and lane.apply_count == 2
              and lane.step() == "COMPLETE" and lane.worker_count == 2,
              "completion replay")
        stage(lane, "COMPLETE")
        # A reappearing ref is not permission to clean again after completion.
        run(lane.world.repo, "update-ref", BRANCH, lane.world.obs.merged_head)
        check(lane.step() == "HOLD" and lane.apply_count == 2, "terminal ref reappeared")
        post(lane.world, False, True)
        count += 4
    # Actual worker process dies before any journal intent. Fresh start is safe.
    with dc.DurableFixture() as lane:
        check(lane.step("before_prepare") == "HOLD" and lane.last_exit == 71, "early crash")
        stage(lane, "PENDING")
        check(lane.apply_count == 0, "early write")
        post(lane.world, True, True)
        check(lane.step() == "WORKTREE_VERIFIED", "safe fresh worker")
        count += 1
    # Every intent without durable verification is terminal HOLD, even though
    # the supervisor can observe that an effect happened (or did not happen).
    for starting, fault, worktree, ref in (
        ("PENDING", "after_prepare", True, True),
        ("PENDING", "after_execute", False, True),
        ("WORKTREE_VERIFIED", "after_prepare", False, True),
        ("WORKTREE_VERIFIED", "after_execute", False, False),
    ):
        with dc.DurableFixture() as lane:
            if starting == "WORKTREE_VERIFIED":
                check(lane.step() == "WORKTREE_VERIFIED", "prepare local stage")
            check(lane.step(fault) == "HOLD" and lane.last_exit == 71, "intent crash")
            stage(lane, "WORKTREE_PREPARED" if starting == "PENDING" else "LOCAL_PREPARED")
            post(lane.world, worktree, ref)
            before = lane.worker_count, lane.apply_count
            check(lane.step() == "HOLD" and before == (lane.worker_count, lane.apply_count),
                  "unknown state was retried")
            post(lane.world, worktree, ref)
            count += 1

    with dc.DurableFixture() as lane:
        other = RepoLease(lane.lock)
        check(other.acquire(), "cooperative session lease")
        check(lane.step() == "HOLD" and lane.worker_count == 0, "competing session accepted")
        check(other.held() and other.release(), "foreign session disturbed")
        stage(lane, "PENDING")
        post(lane.world, True, True)
        check(lane.step("wrong_message") == "HOLD" and lane.apply_count == 0,
              "foreign worker message accepted")
        stage(lane, "PENDING")
        post(lane.world, True, True)
        count += 2

    for fault in ("lost_session", "lost_lease"):
        with dc.DurableFixture() as lane:
            check(lane.step(fault) == "HOLD", fault)
            stage(lane, "WORKTREE_PREPARED")
            post(lane.world, True, True)
            check(lane.step() == "HOLD", "lost authority incorrectly recovered")
            if fault == "lost_lease":
                check(lane.apply_count == 0 and lane.lock.is_dir(), "foreign lease removed")
            count += 1

    with dc.DurableFixture() as lane:
        old = lane.journal.read_raw()
        check(lane.step() == "WORKTREE_VERIFIED", "journal positive")
        current = lane.journal.read_raw()
        for invalid in (old, current[:-1], dc.signed(envelope(), b"foreign")):
            lane.journal.path.write_bytes(invalid)
            before = lane.worker_count, lane.apply_count
            check(lane.step() == "HOLD" and before == (lane.worker_count, lane.apply_count),
                  "invalid journal resumed")
            post(lane.world, False, True)
            lane.journal.path.write_bytes(current)
            count += 1
        original_policy = lane.world.policy
        changed_policy = replace(original_policy, attempt=2)
        lane.world.policy = changed_policy
        lane.world.change(ci=changed_policy)
        check(lane.step() == "HOLD", "changed bound CI accepted")
        post(lane.world, False, True)
        lane.world.policy = original_policy
        lane.world.change(ci=original_policy)
        stage(lane, "WORKTREE_VERIFIED")
        count += 1
        lane.world.change(sessions=(("synthetic-owner", "linked", "active"),))
        check(lane.step() == "HOLD", "stale session resumed")
        stage(lane, "WORKTREE_VERIFIED")
        post(lane.world, False, True)
        count += 1
        lane.world.change(sessions=(("synthetic-owner", "linked", "idle"),))
        check(lane.step() == "COMPLETE", "fresh authority could not resume")
        post(lane.world, False, False)
        count += 1

    # A noncooperating disposable ref advance between worker lifetimes is
    # not a verified receipt for the old tip; preserve the new commit.
    with dc.DurableFixture() as lane:
        check(lane.step() == "WORKTREE_VERIFIED", "race preparation")
        world = lane.world
        new = run(world.repo, "commit-tree", world.obs.merged_head + "^{tree}",
                  "-p", world.obs.merged_head, "-m", "synthetic new tip")
        run(world.repo, "update-ref", BRANCH, new, world.obs.merged_head)
        before = lane.worker_count, lane.apply_count
        check(lane.step() == "HOLD" and before == (lane.worker_count, lane.apply_count),
              "noncooperating ref advance resumed")
        check(run(world.repo, "rev-parse", BRANCH) == new and not world.wt.exists(),
              "new tip not preserved")
        stage(lane, "WORKTREE_VERIFIED")
        count += 1

    # Atomic replace fails before or after effect; no implicit retry and no
    # underlying Git action, even if the new PREPARED file is present.
    for after in (False, True):
        with dc.DurableFixture() as lane:
            original = dc.atomic_replace

            def interrupted(src, dst, after=after, original=original):
                if after:
                    original(src, dst)
                raise OSError("synthetic persistence interruption")

            dc.atomic_replace = interrupted
            try:
                check(lane.step() == "HOLD" and lane.apply_count == 0, "write fault")
            finally:
                dc.atomic_replace = original
            post(lane.world, True, True)
            check(lane.journal.poisoned and lane.step() == "HOLD", "uncertain write replay")
            count += 1
    return count


def mutations(real):
    source = Path(dc.__file__).read_text(encoding="utf-8")
    key = b"synthetic mutation key"
    fixture = "a" * 64
    targets = (
        ('or record["fixture"] != fixture', 'or False',
         dc.signed(envelope(fixture="c" * 64), key)),
        ('or type(record["seq"]) is not int', 'or False',
         dc.signed({**envelope(), "seq": False}, key)),
        ('or record["stage"] != STAGES[record["seq"]]', 'or False',
         dc.signed(envelope(stage="COMPLETE"), key)),
        ('if not hmac.compare_digest(value["mac"], own_mac):', 'if False:',
         dc.signed(envelope(), b"bad-key")),
    )
    for i, (old, new, raw) in enumerate(targets):
        check(source.count(old) == 1, "source mutation selector")
        reject(lambda raw=raw: dc.decode(raw, key, fixture))
        mutated = load_mutant(source.replace(old, new), "durable_" + str(i))
        check(type(mutated.decode(raw, key, fixture)) is dict, "omission not exposed")
    actual = 0
    if real:
        old = "if digest(raw) != self.anchor:"
        check(source.count(old) == 1, "anchor mutation selector")
        mutated = load_mutant(source.replace(old, "if False:"), "durable_anchor")
        with dc.DurableFixture() as lane:
            # Swap only the read implementation; original legitimate persistent
            # journal and exact minted identity remain. Observe stale receipt
            # acceptance, never run broker or deletion through mutant.
            previous = lane.journal.read_raw()
            check(lane.step() == "WORKTREE_VERIFIED", "anchor mutation preparation")
            lane.journal.path.write_bytes(previous)
            reject(lane.journal.read)
            check(mutated.Journal.read(lane.journal)["stage"] == "PENDING",
                  "stale anchor omission not witnessed")
            post(lane.world, False, True)
            actual += 1

        old = "if not lease.held():"
        check(source.count(old) == 1, "outer lease mutation selector")
        mutated = load_mutant(source.replace(old, "if False:"), "durable_lease")
        # Use the original fixed worker target so multiprocessing spawn does
        # not need to import the dynamically created mutation module.
        mutated.worker = dc.worker
        with dc.DurableFixture() as lane:
            lane._leased_step = types.MethodType(mutated.DurableFixture._leased_step, lane)
            attempted = []

            def refuse(*_args):
                attempted.append("apply")
                raise RuntimeError("synthetic unsafe apply inhibited")

            lane.world.apply = refuse
            check(lane.step("lost_lease") == "HOLD" and attempted == ["apply"],
                  "outer lease omission not witnessed")
            post(lane.world, True, True)
            stage(lane, "WORKTREE_PREPARED")
            actual += 1

        old = "if not accepted:"
        check(source.count(old) == 1, "verified checkpoint mutation selector")
        mutated = load_mutant(source.replace(old, "if False:"), "durable_receipt")
        mutated.worker = dc.worker
        with dc.DurableFixture() as lane:
            lane._leased_step = types.MethodType(mutated.DurableFixture._leased_step, lane)
            # Simulate an effect refusal without executing any Git mutation.
            lane.world.apply = lambda *_args: lane.world.answer("SYNTHETIC_EFFECT_REFUSED")
            check(lane.step() == "WORKTREE_VERIFIED", "unverified checkpoint omission not exposed")
            stage(lane, "WORKTREE_VERIFIED")
            post(lane.world, True, True)
            check(lane.step() == "HOLD", "false checkpoint bypassed fresh evidence")
            actual += 1
    return len(targets), actual


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-only", action="store_true")
    parser.add_argument("--unsupported-witness", action="store_true")
    args = parser.parse_args()
    results = oracle()
    real = not (args.model_only or args.unsupported_witness)
    results["actual_controls"] = controls() if real else None
    if args.unsupported_witness:
        with dc.DurableFixture() as lane:
            check(lane.step() == "HOLD" and lane.apply_count == 0 and lane.worker_count == 0,
                  "unsupported Git admitted")
            stage(lane, "PENDING")
            # Older Git cannot check --exists, use only known-positive rev-parse.
            check(lane.world.wt.exists()
                  and run(lane.world.repo, "rev-parse", BRANCH) == lane.world.obs.merged_head,
                  "unsupported Git changed fixture")
            results["unsupported_git_witness"] = "HOLD_NO_MUTATION"
    count, actual = mutations(real)
    results.update({"decoder_mutants_killed": count, "actual_transition_mutants_killed": actual,
                    "actual_apply": "SYNTHETIC_ONLY" if real else "NOT_RUN",
                    "remote_writes": 0, "live_authority": False,
                    "supervisor_restart_authorized": False})
    print(json.dumps(results, sort_keys=True))


if __name__ == "__main__":
    main()
