"""Read-only audit of existing replay behavior with synthetic fixture only."""
import copy
import actions
import verify_actions

def check():
    paths = verify_actions.synthetic()
    receipt = actions.capture(51, paths.__getitem__)
    report = actions.replay(receipt, 51)
    if (report["runner_duration_seconds"], report["runner_active_union_seconds"],
        report["cost_inferred"]) != (13, 10, False):
        raise AssertionError("known valid witness")
    # All independently specified mutations must fail, including the observed
    # one-second difference between run and attempt creation timestamps.
    mutations = [
        ("created_at", lambda x: x["attempts"][-1].update(created_at=verify_actions.v.ts(2)), "attempt history mismatch"),
        ("timestamp absent", lambda x: x["streams"]["jobs:51:1"][0]["items"][0].update(started_at=None), "missing or noncanonical timestamp"),
        ("attempt absent", lambda x: x["attempts"].pop(0), "attempt history mismatch"),
        ("page absent", lambda x: x["streams"]["jobs:51:1"].pop(), "missing or cyclic page"),
        ("duplicate job", lambda x: x["streams"]["jobs:51:1"][1]["items"][0].update(id=1), "conflicting identity replay"),
        ("tip drift", lambda x: x["recheck"].update(run_attempt=3), "unstable snapshot"),
    ]
    for name, modify, want in mutations:
        value = copy.deepcopy(receipt); modify(value)
        try:
            actions.replay(value, 51)
        except actions.c.EvidenceError as error:
            if want is not None and str(error) != want:
                raise AssertionError((name, str(error), want)) from error
            print(name, "rejected:", str(error))
        else:
            raise AssertionError((name, "invalid evidence accepted"))
    print("PASS one literal valid witness, six targeted negative controls; no change to adapter")
if __name__ == "__main__":
    check()
