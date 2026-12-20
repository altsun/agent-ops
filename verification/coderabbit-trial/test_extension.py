"""Synthetic controls for cross-HEAD pairing and root accounting."""
import itertools
import json
import unittest
from score import aggregate, score
from test_score import case, finding, ledger


class ExtensionTests(unittest.TestCase):
    def test_cross_head_model(self):
        # A receipt is eligible only if both reviewers have status complete
        # and attest the same pinned HEAD. A valid root contributes one per PR
        # regardless of how many eligible HEADs mention it.
        states = ("zero", "valid", "risk", "missing", "stale")
        witnesses = set()
        for a, b, c, d in itertools.product(states, repeat=4):
            vals = ((a, b), (c, d))
            rows = [case(head="a" * 40), case(head="b" * 40)]
            rows[1]["scope_comparison"] = "incremental"
            for row, pair in zip(rows, vals):
                for reviewer, value in zip(("coderabbit", "codex"), pair):
                    receipt = row[reviewer]
                    if value == "missing":
                        receipt.update(status="missing", head=None, findings=None)
                    elif value == "stale":
                        receipt["head"] = "f" * 40
                        if reviewer == "codex":
                            receipt["reported_prefix"] = "f" * 10
                    elif value in ("valid", "risk"):
                        receipt["findings"] = [
                            finding(row, reviewer, "same-root", value)
                        ]
            result = score(ledger(*rows))
            # Closed-form oracle on the state variables, not the evaluator's
            # root data structures or results.
            eligible = [x in states[:3] and y in states[:3] for x, y in vals]
            rv = [eligible[i] and pair[0] == "valid" for i, pair in enumerate(vals)]
            cv = [eligible[i] and pair[1] == "valid" for i, pair in enumerate(vals)]
            rr = int(any(rv))
            cc = int(any(cv))
            shared = rr * cc
            with self.subTest(states=(a,b,c,d)):
                self.assertEqual(result["paired_heads"], sum(eligible))
                self.assertEqual(result["scope_verified_heads"], 0)
                self.assertEqual(result["distinct_prs"], 1)
                self.assertEqual(result["paired_prs"], int(any(eligible)))
                self.assertEqual(result["shared_valid_same_head_roots"],
                                 int(any(x and y for x, y in zip(rv, cv))))
                self.assertEqual(result["shared_valid_pr_roots_any_head"], shared)
                self.assertEqual(result["reviewers"]["coderabbit"]["valid"], sum(rv))
                self.assertEqual(result["reviewers"]["codex"]["valid"], sum(cv))
                for r, own in (("coderabbit", rr), ("codex", cc)):
                    self.assertEqual(result["reviewers"][r]["valid_unique_pr_roots"], own)
                    self.assertEqual(result["reviewers"][r]["exclusive_valid_pr_roots"],
                                     own - shared)
                missing = sum("missing" in pair for pair in vals)
                stale = sum("missing" not in pair and "stale" in pair for pair in vals)
                self.assertEqual(result["excluded"],
                                 {k:v for k,v in (("incomplete_receipt",missing),
                                                  ("head_mismatch",stale)) if v})
            if vals == (("valid","zero"), ("zero","valid")):
                witnesses.add("cross-head-shared")
            if vals == (("valid","zero"), ("valid","zero")):
                witnesses.add("duplicate-valid")
            if vals == (("valid","zero"), ("risk","zero")):
                witnesses.add("residual-risk")
            if vals == (("missing","zero"), ("stale","zero")):
                witnesses.add("missing-and-stale")
        self.assertEqual(witnesses, {"cross-head-shared","duplicate-valid",
                                    "residual-risk","missing-and-stale"})

    def test_pr_cap_includes_unpaired(self):
        rows = [case(pr=900100+i) for i in range(10)]
        valid = ledger(*rows)
        self.assertEqual(score(valid)["distinct_prs"], 10)
        valid["unpaired_findings"] = [{
            "repo": "altsun/agent-ops", "pr": 900110, "reviewer":"codex",
            "head_prefix":"a"*10, "source":"https://github.com/altsun/agent-ops/pull/900110#synthetic",
            "severity":"P2", "title":"Synthetic", "evidence":"Synthetic",
        }]
        with self.assertRaisesRegex(ValueError, "maximum 10 PRs including unpaired"):
            score(valid)

    def test_residual_risk_and_aggregate_privacy(self):
        a, b = case(), case(head="b"*40)
        a["coderabbit"]["findings"] = [finding(a,"coderabbit")]
        b["coderabbit"]["findings"] = [finding(b,"coderabbit",verdict="risk")]
        b["scope_comparison"] = "incremental"
        raw = aggregate(score(ledger(a,b)))
        self.assertEqual(raw["reviewers"]["coderabbit"]["exclusive_valid_pr_roots"],1)
        self.assertEqual(raw["reviewers"]["coderabbit"]["risk"],1)
        self.assertEqual(raw["scope_verified_heads"],0)
        risk_only = aggregate(score(ledger(b)))
        self.assertEqual(risk_only["reviewers"]["coderabbit"]["exclusive_valid_pr_roots"],0)
        serial = json.dumps(raw)
        for private in ("https://", "900001", "Synthetic private", "a"*40,
                        "b"*40, '"remaining"'):
            self.assertNotIn(private, serial)


if __name__ == "__main__":
    unittest.main()
