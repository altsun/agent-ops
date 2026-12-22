"""Synthetic only. No GitHub, configuration or credentials required."""
import itertools
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import actions as a
import verify as v

if not __debug__:
    raise RuntimeError("assertions required")


def synthetic():
    source = json.loads(v.fixture_input(v.fixture(), v.FIXTURE_METADATA))
    first, second = sorted((x for x in source["attempts"] if x["id"] == 51),
                           key=lambda x: x["run_attempt"])
    for row in [first, second]:
        row.update(repository={"id": a.REPO}, updated_at=v.ts(30), conclusion="success")
    job = dict(id=1, run_id=51, status="completed", conclusion="success",
               head_sha=v.SHA, started_at=v.ts(4), completed_at=v.ts(10), secret="omit")
    base = a.ROOT + "51"
    jobs = base + "/attempts/1/jobs"
    paths = {
        base: (second, ""),
        base + "/attempts/1": (first, ""),
        base + "/attempts/2": (second, ""),
        jobs + "?per_page=100&page=1": (dict(total_count=2, jobs=[job]),
                                        f'<{jobs}?page=2&per_page=100>; rel="next"'),
        jobs + "?per_page=100&page=2": (dict(total_count=2, jobs=[
            dict(job, id=2, started_at=v.ts(7), completed_at=v.ts(11))]), ""),
        base + "/attempts/2/jobs?per_page=100&page=1": (dict(total_count=1, jobs=[
            dict(job, id=3, started_at=v.ts(21), completed_at=v.ts(24))]), ""),
        base + "/artifacts?per_page=100&page=1": (dict(total_count=0, artifacts=[]), "")
    }
    return paths


def reject(fn, reason):
    try:
        fn()
    except a.c.EvidenceError as e:
        assert str(e) == reason, (e, reason)
    else:
        raise AssertionError(reason)


def check():
    paths = synthetic()
    calls = []

    def fetch(url):
        calls.append(url)
        return paths[url]

    receipt = a.capture(51, fetch)
    assert set(calls) == paths.keys() and len(calls) == len(paths) + 1
    assert calls[0] == calls[-1] == a.ROOT + "51"
    assert "omit" not in json.dumps(receipt)
    report = a.replay(receipt, 51)
    assert (report["runner_duration_seconds"], report["runner_active_union_seconds"],
            report["cost_inferred"]) == (13, 10, False)
    assert [x["job_ids"] for x in report["attempts"]] == [[1, 2], [3]]
    # Exact language: two required attempts, two first-attempt pages, stable
    # tip and complete timestamps. Each bit independently removes one premise.
    passed = []
    for bits in itertools.product((False, True), repeat=6):
        x = json.loads(json.dumps(receipt))
        pages = x["streams"]["jobs:51:1"]
        if not bits[5]:
            pages[0]["items"][0]["started_at"] = None
        if not bits[4]:
            x["recheck"]["run_attempt"] = 3
        x["attempts"] = [r for i, r in enumerate(x["attempts"]) if bits[i]]
        x["streams"]["jobs:51:1"] = [p for i, p in enumerate(pages) if bits[i+2]]
        if all(bits):
            assert a.replay(x, 51) == report
            passed.append(bits)
        else:
            reason = ("unstable snapshot" if not bits[4] else
                      "attempt history mismatch" if not all(bits[:2]) else
                      "missing or cyclic page" if not bits[2] else
                      "missing or noncanonical timestamp" if not bits[5] else
                      "missing or cyclic page")
            reject(lambda: a.replay(x, 51), reason)
    assert len(passed) == 1
    reject(lambda: a.replay(receipt, 52), "scope mismatch")
    reject(lambda: a.more('<https://other.invalid/>; rel="next"', a.ROOT, 1), "off-scope next")
    reject(lambda: a.more("bad", a.ROOT, 1), "invalid Link")
    reject(lambda: a.NoRedirect().redirect_request(), "redirect")
    key = next(k for k in paths if k.endswith("page=2"))
    paths[key][0]["total_count"] = 3
    reject(lambda: a.capture(51, paths.__getitem__), "incomplete or changing total_count")
    paths[key][0]["total_count"] = 2
    paths[key][0]["jobs"][0]["run_attempt"] = 2
    reject(lambda: a.capture(51, paths.__getitem__), "job binding mismatch")
    with patch("actions.build_opener") as mock:
        mock.return_value.open.side_effect = TimeoutError
        try:
            a.get(a.ROOT + "51")
        except TimeoutError:
            assert mock.return_value.open.call_args.args[0].get_method() == "GET"
        else:
            raise AssertionError("timeout swallowed")
    for valid in [True, False]:
        if not valid:
            receipt["attempts"].pop(0)
        out = subprocess.run([sys.executable, "-B", str(Path(a.__file__)), "replay", "51"],
                             input=json.dumps(receipt), capture_output=True, text=True)
        if valid:
            assert out.returncode == 0 and json.loads(out.stdout) == report
        else:
            assert out.returncode == 2 and not out.stdout
            assert json.loads(out.stderr)["reason"] == "attempt history mismatch"
    print("PASS 64 states (1 accepted), scoped links, GET, timeout, drift, binding, CLI +/-")


if __name__ == "__main__":
    check()
