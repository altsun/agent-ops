"""Synthetic-only tests; provenance is in reviewer-benchmark/fixture-metadata.json."""

import copy
import importlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
b = importlib.import_module("build_deepseek_review_benchmark")
SHA = "a" * 40
BASE = "b" * 40


def case(head=SHA, base=BASE, pr=900001):
    repo = "altsun/agent-ops"
    url = f"https://github.com/{repo}/pull/{pr}"
    receipt = {"status": "complete", "head_sha": head, "receipt_url": url + "#discussion_r1",
               "scope": "attested", "scope_url": url + "#discussion_r1", "paths": ["code.py"]}
    return {"repo": repo, "pr": pr, "head_sha": head, "base_sha": base, "public": True,
            "closed": True, "kind": "behavior", "pr_url": url,
            "visibility_url": f"https://github.com/{repo}",
            "context": {field: {"path": "requirements.txt", "first": 1, "last": 1}
                        for field in ("requirement", "verification")},
            "baselines": {name: copy.deepcopy(receipt) for name in b.REVIEWERS},
            "known_findings": []}


def observation(row, request, origin="observed", status="complete"):
    return {"repo": row["repo"], "pr": row["pr"], "head_sha": row["head_sha"],
            "request_sha256": b.digest(request), "origin": origin,
            "model": "deepseek-synthetic-test-only", "run_evidence": "Synthetic test receipt",
            "status": status, "findings": [] if status == "complete" else None,
            "judgments": [] if status == "complete" else None}


def isolated_git_environment(home):
    return patch.dict(os.environ, {"HOME": str(home), "USERPROFILE": str(home),
                                   "XDG_CONFIG_HOME": str(home / ".config")})


class SyntheticGitTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Git reads user attributes independently of its global config file.
        # Isolate direct builder calls and child CLIs for the whole fixture.
        home = self.root / "home"
        home.mkdir()
        self.enterContext(isolated_git_environment(home))
        self.repo = self.root / "altsun/agent-ops"
        self.repo.mkdir(parents=True)
        self.git("init", "-q")
        (self.repo / "requirements.txt").write_text("Return the correct value.\n", encoding="utf-8")
        (self.repo / "code.py").write_text("value = 0\n", encoding="utf-8")
        self.base = self.commit()
        (self.repo / "code.py").write_text("value = 1\n", encoding="utf-8")
        self.head = self.commit()
        self.row = case(self.head, self.base)

    def git(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.check_output(
            ["git", "-C", str(self.repo), "-c", "user.name=Synthetic Test",
             "-c", "user.email=synthetic@example.invalid", "-c", "core.hooksPath=.git/no-hooks",
             "-c", "commit.gpgsign=false", *args],
            env=env, text=True, stderr=subprocess.PIPE, timeout=10,
        ).strip()

    def commit(self):
        self.git("add", ".")
        self.git("commit", "-qm", "synthetic test")
        return self.git("rev-parse", "HEAD")

    def prepared(self):
        rows = b.inventory({"version": 1, "cases": [self.row]})
        requests, excluded = b.prepare(rows, self.root)
        self.assertFalse(excluded)
        return requests[b.identity(self.row)]

    def separated_changes(self, gap):
        lines = ["value = 0", *(f"unchanged_{i} = {i}" for i in range(gap)), "other = 0"]
        (self.repo / "code.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
        base = self.commit()
        lines[0], lines[-1] = "value = 1", "other = 1"
        (self.repo / "code.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.row = case(self.commit(), base)

    def test_prepare_and_score_ignore_local_inter_hunk_context(self):
        self.separated_changes(10)
        before = self.prepared()
        obs = observation(self.row, before)
        self.git("config", "--local", "diff.interHunkContext", "100")
        self.assertEqual(before, self.prepared())
        report = b.evaluate([self.row], self.root, {b.identity(self.row)[:2]: obs})
        self.assertEqual(report["scored_prs"], 1)

    def test_prepare_and_score_ignore_clone_local_attributes_and_abbreviation(self):
        # A blank context line is deliberately adjacent to the only changed line.
        (self.repo / "code.py").write_text("first = 0\n\nlast = 0\n", encoding="utf-8")
        base = self.commit()
        (self.repo / "code.py").write_text("first = 1\n\nlast = 0\n", encoding="utf-8")
        self.row = case(self.commit(), base)
        baseline = self.prepared()
        clone_root = self.root / "clone"
        clone = clone_root / self.row["repo"]
        clone.parent.mkdir(parents=True)
        self.git("-c", "protocol.file.allow=always", "clone", "--quiet",
                 "--no-local", str(self.repo), str(clone))
        source = self.repo
        self.repo = clone
        try:
            self.git("config", "--local", "core.abbrev", "4")
            self.git("config", "--local", "diff.suppressBlankEmpty", "true")
            (clone / ".git/info/attributes").write_text("*.py binary\n", encoding="utf-8")
            (clone / ".gitattributes").write_text("*.py -diff\n", encoding="utf-8")
        finally:
            self.repo = source
        self.assertEqual(baseline, b.model_request(self.row, clone_root))
        obs = observation(self.row, baseline)
        key = b.identity(self.row)[:2]
        self.assertEqual(b.evaluate([self.row], clone_root, {key: obs})["scored_prs"], 1)
        obs["request_sha256"] = "0" * 64
        self.assertEqual(b.evaluate([self.row], clone_root, {key: obs})["scored_prs"], 0)

    def test_pinned_diff_and_worktree_not_used(self):
        req = self.prepared()
        (self.repo / "code.py").write_text("value = 12345\n", encoding="utf-8")
        self.commit()
        self.assertEqual(req, self.prepared())
        self.assertEqual(req["review"]["changes"][0]["new_lines"], [1])
        self.assertIn("+value = 1", req["review"]["changes"][0]["diff"])
        self.assertNotIn("12345", json.dumps(req))

    def test_evaluator_only_fields_do_not_change_request(self):
        req = self.prepared()
        self.row["known_findings"] = [self.known()]
        self.assertEqual(req, self.prepared())
        self.assertNotIn("SECRET_ANSWER_SENTINEL", json.dumps(req))
        self.assertEqual(set(req), {"guidance", "review"})
        self.assertEqual(set(req["review"]),
                         {"repo", "pr", "head_sha", "requirement", "verification", "changes"})

    def known(self):
        return {"reviewer": "codex", "head_sha": self.head, "key": "known-root",
                "path": "code.py", "line": 1, "url": self.row["pr_url"] + "#discussion_r2",
                "evidence": "SECRET_ANSWER_SENTINEL"}

    def test_stale_source_and_scope_outside_diff_excluded(self):
        self.row["baselines"]["codex"]["paths"] = ["requirements.txt"]
        self.row["baselines"]["coderabbit"]["paths"] = ["requirements.txt"]
        self.assertEqual(b.prepare([self.row], self.root)[1], {"source-or-payload-unverified": 1})
        self.row = case("f" * 40, self.base)
        self.assertEqual(b.prepare([self.row], self.root)[1], {"source-or-payload-unverified": 1})

    def test_oversized_and_deletion_only_rejected_without_truncation(self):
        (self.repo / "code.py").write_text("x = '" + "x" * 13000 + "'\n", encoding="utf-8")
        self.row = case(self.commit(), self.base)
        self.assertFalse(b.prepare([self.row], self.root)[0])
        (self.repo / "code.py").unlink()
        self.row = case(self.commit(), self.base)
        self.assertFalse(b.prepare([self.row], self.root)[0])

    def test_prepare_excludes_known_finding_without_added_line(self):
        (self.repo / "code.py").write_text("value = 1\nother = 0\n", encoding="utf-8")
        base = self.commit()
        (self.repo / "code.py").write_text("value = 1\nother = 1\n", encoding="utf-8")
        self.head = self.commit()
        self.row = case(self.head, base)
        before = self.prepared()
        known = self.known()
        self.row["known_findings"] = [known]
        rows = b.inventory({"version": 1, "cases": [self.row]})
        self.assertEqual(b.prepare(rows, self.root), ({}, {"source-or-payload-unverified": 1}))
        known["line"] = 2
        self.assertEqual(self.prepared(), before)

    def test_context_git_lf_and_crlf_boundaries(self):
        (self.repo / "requirements.txt").write_bytes("first\fpart\r\nsecond\u2028part\n".encode())
        self.row = case(self.commit(), self.base)
        for ref in self.row["context"].values():
            ref.update(first=2, last=2)
        self.assertEqual(self.prepared()["review"]["requirement"], "second\u2028part")
        self.assertEqual(b.git_source_lines("a\r\nb\r"), ["a", "b\r"])
        self.assertEqual(b.git_source_lines(""), [])

    def test_oversized_context_excluded_without_loading_body(self):
        (self.repo / "requirements.txt").write_bytes(b"safe\n" + b"x" * b.MAX_GIT_BLOB_BYTES)
        self.row = case(self.commit(), self.base)
        self.assertEqual(b.prepare([self.row], self.root)[1], {"source-or-payload-unverified": 1})

    def test_actual_scorer_and_missing_or_fake_observations(self):
        request = self.prepared()
        for origin in ("synthetic", "offline-fake-only"):
            fake = observation(self.row, request, origin=origin)
            report = b.evaluate([self.row], self.root, {b.identity(self.row)[:2]: fake})
            self.assertEqual(report["scored_prs"], 0)
            self.assertEqual(report["recommendation"], "inconclusive")
        missing = b.evaluate([self.row], self.root, {})
        self.assertEqual(missing["excluded_prs_by_reason"], {"no-observed-model-result": 1})
        # Hypothetical observed branch, never exported or counted as a real experiment.
        obs = observation(self.row, request)
        result = b.evaluate([self.row], self.root, {b.identity(self.row)[:2]: obs})
        self.assertEqual(result["scored_prs"], 1)
        self.assertEqual(result["recommendation"], "inconclusive")
        for status in ("failed", "truncated", "invalid"):
            obs = observation(self.row, request, status=status)
            self.assertEqual(b.evaluate([self.row], self.root, {b.identity(self.row)[:2]: obs})
                             ["scored_prs"], 0)

    def test_judgment_bound_to_exact_finding_and_known_issue(self):
        self.row["known_findings"] = [self.known()]
        request = self.prepared()
        obs = observation(self.row, request)
        finding = {"path": "code.py", "line": 1, "trigger": "Synthetic", "impact": "Synthetic"}
        obs["findings"] = [finding]
        j = {"finding_sha256": b.digest(finding), "key": "known-root", "verdict": "new",
             "evidence": "Synthetic judgment"}
        obs["judgments"] = [j]
        self.assertIsNone(b.adjudicate(self.row, request, obs)[0])
        j["verdict"] = "known"
        result, reason = b.adjudicate(self.row, request, obs)
        self.assertIsNone(reason)
        self.assertEqual(b.score({"version": 1, "cases": [result]})["incremental_findings"], 0)
        j["finding_sha256"] = "0" * 64
        self.assertIsNone(b.adjudicate(self.row, request, obs)[0])
        obs["request_sha256"] = "0" * 64
        self.assertEqual(b.adjudicate(self.row, request, obs)[1], "stale-model-result")

    def test_cli_audit_and_model_output_are_separate(self):
        data = self.root / "inventory.json"
        self.row["known_findings"] = [self.known()]
        data.write_text(json.dumps({"version": 1, "cases": [self.row]}), encoding="utf-8")
        args = [sys.executable, str(ROOT / "scripts/build_deepseek_review_benchmark.py")]
        result = subprocess.check_output(
            [*args, "prepare", str(data), "--checkout-root", str(self.root)], text=True,
            timeout=20,
        )
        self.assertNotIn("SECRET_ANSWER_SENTINEL", result)
        self.assertNotIn("receipt_url", result)
        self.assertEqual(len(json.loads(result)["requests"]), 1)
        self.row["baselines"]["codex"].update(scope="unknown", scope_url=None, paths=[])
        data.write_text(json.dumps({"version": 1, "cases": [self.row]}), encoding="utf-8")
        audit = subprocess.check_output([*args, "audit", str(data)], text=True, timeout=20)
        self.assertEqual(json.loads(audit)["excluded_prs_by_reason"],
                         {"baseline-scope-unattested": 1})


class SyntheticValidationTests(unittest.TestCase):
    def test_duplicate_and_sixth_pr_rejected(self):
        for rows in ([case(), case()], [case(pr=i + 1) for i in range(6)]):
            with self.assertRaises(b.PilotError):
                b.inventory({"version": 1, "cases": rows})

    def test_allowlist_and_unknown_scope(self):
        row = case()
        row["repo"] = "other/private"
        with self.assertRaises(b.PilotError):
            b.inventory({"version": 1, "cases": [row]})
        row = case()
        row["baselines"]["codex"]["scope"] = "unknown"
        with self.assertRaises(b.PilotError):
            b.inventory({"version": 1, "cases": [row]})

    def test_inventory_digest_rejects_changed_evaluator_data(self):
        rows = [case()]
        data = {"version": 1, "inventory_sha256": b.digest({"version": 1, "cases": rows}),
                "observations": []}
        self.assertEqual(b.observations(data, rows), {})
        rows[0]["baselines"]["codex"]["scope"] = "selected"
        with self.assertRaises(b.PilotError):
            b.observations(data, rows)


if __name__ == "__main__":
    unittest.main()
