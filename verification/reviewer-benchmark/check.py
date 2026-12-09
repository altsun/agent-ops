"""Exhaustive finite-domain checks of real benchmark gates; synthetic only."""

from __future__ import annotations

import copy
import importlib
import itertools
import os
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))
b = importlib.import_module("build_deepseek_review_benchmark")
fixture = importlib.import_module("test_deepseek_review_benchmark")


def verify_eligibility(candidate):
    n = 0
    for public, closed, behavior, same_c, same_r, overlap, context in itertools.product(
            (False, True), repeat=7):
        for c_state, r_state, c_scope, r_scope in itertools.product(
                ("complete", "missing", "failed"), ("complete", "missing", "failed"),
                ("attested", "selected", "unknown"), ("attested", "selected", "unknown")):
            row = fixture.case()
            row.update(public=public, closed=closed,
                       kind="behavior" if behavior else "dependency-only")
            if not context:
                row["context"] = None
            for name, state, scope, same in (("codex", c_state, c_scope, same_c),
                                              ("coderabbit", r_state, r_scope, same_r)):
                ref = row["baselines"][name]
                ref.update(status=state, scope=scope,
                           head_sha=row["head_sha"] if same else "c" * 40)
            if not overlap:
                row["baselines"]["coderabbit"]["paths"] = ["other.py"]
            # Independent conjunction, not the implementation's priority ordering.
            expected = all((public, closed, behavior, same_c, same_r, overlap, context,
                            c_state == r_state == "complete", c_scope == r_scope == "attested"))
            if (candidate(row) is None) != expected:
                raise AssertionError("eligibility differs from independent conjunction")
            n += 1
    return n


def verify_observation(candidate):
    row = fixture.case()
    req = {"guidance": "Synthetic", "review": {"changes": [{"path": "code.py", "new_lines": [1]}]}}
    n = 0
    for origin, status, same, digest_ok, model_ok, anchor_ok, judged, known, correct_verdict in (
            itertools.product(("observed", "synthetic", "offline-fake-only"),
                              ("complete", "failed", "invalid", "truncated"),
                              *[(False, True)] * 7)):
        row["known_findings"] = ([{"key": "root", "path": "code.py", "line": 1}] if known else [])
        obs = fixture.observation(row, req, origin=origin, status=status)
        if not same:
            obs["head_sha"] = "c" * 40
        if not digest_ok:
            obs["request_sha256"] = "0" * 64
        if not model_ok:
            obs["model"] = "not-deepseek"
        if status == "complete":
            finding = {"path": "code.py", "line": 1 if anchor_ok else 2,
                       "trigger": "Synthetic", "impact": "Synthetic"}
            obs["findings"] = [finding]
            obs["judgments"] = [{"finding_sha256": b.digest(finding) if judged else "0" * 64,
                                 "key": "root", "verdict": "known" if correct_verdict else "new",
                                 "evidence": "Synthetic"}]
        expected = all((origin == "observed", status == "complete", same, digest_ok,
                        model_ok, anchor_ok, judged, not known or correct_verdict))
        actual, _ = candidate(row, req, obs)
        if (actual is not None) != expected:
            raise AssertionError("observation differs from independent conjunction")
        if actual is not None:
            report = b.score({"version": 1, "cases": [actual]})
            assert report["scored_prs"] == 1 and report["recommendation"] == "inconclusive"
            assert report["incremental_findings"] == int(not correct_verdict)
        n += 1
    return n


def weaken_eligibility(row, knob):
    row = copy.deepcopy(row)
    if knob == "public":
        row["public"] = True
    elif knob == "head":
        for ref in row["baselines"].values():
            ref["head_sha"] = row["head_sha"]
    elif knob == "scope":
        for ref in row["baselines"].values():
            ref["scope"] = "attested"
    elif knob == "overlap":
        row["baselines"]["coderabbit"]["paths"] = row["baselines"]["codex"]["paths"]
    return b.eligibility(row)


def weaken_observation(row, req, obs, knob):
    row, obs = copy.deepcopy(row), copy.deepcopy(obs)
    if knob == "fake":
        obs["origin"] = "observed"
    elif knob == "digest":
        obs["request_sha256"] = b.digest(req)
    elif knob == "known":
        row["known_findings"] = []
    elif knob == "judgment" and obs["status"] == "complete":
        obs["judgments"][0]["finding_sha256"] = b.digest(obs["findings"][0])
    return b.adjudicate(row, req, obs)


def verify_source_extraction():
    line_cases = 0
    chunks = ("", "a", "\f", "\u2028", "a\r", "\r")
    for count in range(1, 4):
        for pieces in itertools.product(chunks, repeat=count):
            for final_lf in (False, True):
                source = "\n".join(pieces) + ("\n" if final_lf else "")
                expected = [
                    piece[:-1] if piece.endswith("\r") and (i + 1 < count or final_lf)
                    else piece
                    for i, piece in enumerate(pieces) if i + 1 < count or piece or final_lf
                ]
                if b.git_source_lines(source) != expected:
                    raise AssertionError("source range disagrees with independent LF oracle")
                line_cases += 1
    byte_cases = 0
    for length, limit, status in itertools.product(range(9), range(7), (0, 3)):
        program = f"import os; os.write(1, b'x' * {length}); raise SystemExit({status})"
        cmd = [sys.executable, "-c", program]
        try:
            out = b.bounded_command(cmd, os.environ, limit)
        except b.PilotError:
            if length <= limit and status == 0:
                raise AssertionError("bounded command rejected valid output") from None
        else:
            if length > limit or status or out != b"x" * length:
                raise AssertionError("bounded command accepted invalid output")
        byte_cases += 1
    try:
        b.bounded_command([sys.executable, "-c", "import time; time.sleep(5)"],
                          os.environ, 8, timeout=0.1)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError("deadline did not stop quiet child")
    return line_cases, byte_cases


def verify_known_anchors(candidate):
    domain = tuple(itertools.product(("a.py", "b.py"), (1, 2)))
    pairs = (*domain, ("unchanged.py", 1), ("a.py", 3))
    cases = 0
    for bits in itertools.product((False, True), repeat=len(domain)):
        truth = tuple(zip(domain, bits, strict=True))
        changes = [
            {"path": path, "new_lines": [line for (file, line), present in truth
                                         if file == path and present]}
            for path in ("a.py", "b.py")
        ]
        for count in range(3):
            for claims in itertools.product(pairs, repeat=count):
                findings = [{"path": path, "line": line} for path, line in claims]
                # Finite oracle: any claim absent from the four-entry truth table is invalid.
                expected = not any(pair not in domain or not bits[domain.index(pair)]
                                   for pair in claims)
                try:
                    candidate(findings, changes)
                except b.PilotError:
                    observed = False
                else:
                    observed = True
                if observed != expected:
                    raise AssertionError("known anchor gate disagrees with truth table")
                cases += 1
    return cases


def verify_inter_hunk_context():
    # At three context lines, zero inter-hunk gaps preserve two separate
    # hunks when strictly more than six unchanged lines separate the edits.
    repo = fixture.SyntheticGitTests()
    rep = 0
    try:
        repo.setUp()
        for gap in (6, 7, 10, 20):
            repo.separated_changes(gap)
            repo.git("config", "--local", "diff.interHunkContext", "0")
            original = repo.prepared()
            diff = original["review"]["changes"][0]
            if diff["new_lines"] != [1, gap + 2]:
                raise AssertionError("unexpected source anchors")
            if sum(line.startswith("@@ ") for line in diff["diff"].splitlines()) != 1 + (gap > 6):
                raise AssertionError("prepared hunk shape disagrees with zero-gap oracle")
            for context in (0, 1, 4, 100):
                repo.git("config", "--local", "diff.interHunkContext", str(context))
                if b.digest(repo.prepared()) != b.digest(original):
                    raise AssertionError("local inter-hunk context changes prepared request")
                rep += 1
    finally:
        repo.doCleanups()
    return rep


def verify_renderer_isolation():
    """Check the Cartesian product of checkout-local metadata settings."""
    repo = fixture.SyntheticGitTests()
    total = 0
    try:
        repo.setUp()
        (repo.repo / "code.py").write_text("first = 0\n\nlast = 0\n", encoding="utf-8")
        base = repo.commit()
        (repo.repo / "code.py").write_text("first = 1\n\nlast = 0\n", encoding="utf-8")
        repo.row = fixture.case(repo.commit(), base)
        original = repo.prepared()
        obs = fixture.observation(repo.row, original)
        key = b.identity(repo.row)[:2]
        for abbrev, blank, context, binary in itertools.product(
                ("4", "12"), ("false", "true"), ("0", "30"), (False, True)):
            repo.git("config", "core.abbrev", abbrev)
            repo.git("config", "diff.suppressBlankEmpty", blank)
            repo.git("config", "diff.interHunkContext", context)
            (repo.repo / ".git/info/attributes").write_text(
                "*.py binary\n" if binary else "", encoding="utf-8")
            if repo.prepared() != original:
                raise AssertionError("local Git metadata changes prepared request")
            if b.evaluate([repo.row], repo.root, {key: obs})["scored_prs"] != 1:
                raise AssertionError("identical pinned input lost admissible evidence")
            total += 1
    finally:
        repo.doCleanups()
    return total


if __name__ == "__main__":
    a, o = verify_eligibility(b.eligibility), verify_observation(b.adjudicate)
    lines, limits = verify_source_extraction()
    anchors = verify_known_anchors(b.validate_known_anchors)
    controls = 0
    with tempfile.TemporaryDirectory() as directory:
        # A user attribute that marks every Python file binary would erase the
        # hunk/line evidence if the synthetic Git fixture inherited it.
        home = Path(directory)
        (home / "git").mkdir()
        (home / "git" / "attributes").write_text("*.py binary\n", encoding="utf-8")
        with patch.dict(os.environ, {"HOME": directory, "USERPROFILE": directory,
                                     "XDG_CONFIG_HOME": directory}):
            context_cases = verify_inter_hunk_context()
    renderer_cases = verify_renderer_isolation()
    # Negative control: render pinned objects from the caller's actual checkout.
    with patch.object(b, "isolated_renderer",
                      lambda repo: nullcontext(lambda *a, **k: b.git_text(repo, *a, **k))):
        try:
            verify_renderer_isolation()
        except AssertionError as error:
            if "source-or-payload-unverified" not in str(error):
                raise
            controls += 1
        else:
            raise SystemExit("negative control survived: rendering from caller checkout")
    try:
        verify_known_anchors(lambda findings, changes: None)
    except AssertionError:
        controls += 1
    else:
        raise SystemExit("negative control survived: missing known anchor gate")
    for knob in ("public", "head", "scope", "overlap"):
        try:
            verify_eligibility(lambda row, knob=knob: weaken_eligibility(row, knob))
        except AssertionError:
            controls += 1
        else:
            raise SystemExit("negative control survived: " + knob)
    for knob in ("fake", "digest", "known", "judgment"):
        try:
            verify_observation(
                lambda row, req, obs, knob=knob: weaken_observation(row, req, obs, knob)
            )
        except AssertionError:
            controls += 1
        else:
            raise SystemExit("negative control survived: " + knob)
    print(f"PASS: {a} eligibility combinations; {o} observation combinations; "
          f"{controls} negative controls rejected; {lines} LF fixtures; "
          f"{limits} byte/exit fixtures; one timeout control; {anchors} known-anchor cases")
    print(f"PASS: {context_cases} local Git inter-hunk configurations")
    print(f"PASS: {renderer_cases} local Git metadata combinations through prepare and score")
