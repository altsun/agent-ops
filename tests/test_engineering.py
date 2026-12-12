import copy
import json
import tempfile
import unittest
from pathlib import Path

from agentops.engineering import (
    MAX_BYTES,
    SnapshotError,
    load_snapshot,
    render_engineering,
    snapshot_report,
)

HEAD = "a" * 40
OTHER = "b" * 40


def run(workflow=1, number=1, status="success", run_id=1):
    return {"workflow_id": workflow, "run_id": run_id, "run_number": number, "status": status}


def pr(number=1, runs=None, *, ci_head=HEAD, blocker=None):
    return {"number": number, "created_at": "2026-12-01T00:00:00Z", "head_sha": HEAD,
            "draft": False, "mergeable": True, "actor": "other", "changed_files": 3,
            "ci": None if runs is None else {"head_sha": ci_head, "runs": runs},
            "evidence": {"head_sha": ci_head, "formal": "reported_pass",
                         "rollout_blocked": blocker}}


def snapshot(*rows):
    return {"schema_version": 1, "source": "synthetic", "as_of": "2026-12-12T00:00:00Z",
            "repositories": [{"repository": "demo/example", "coverage": "partial",
                              "pull_requests": list(rows)}]}


class EngineeringTests(unittest.TestCase):
    def test_latest_workflow_not_run_count_and_blocker_precedence(self):
        report = snapshot_report(snapshot(
            pr(1, [run(1, 1, "failure", 1), run(1, 2, "success", 2), run(2, 1, "success", 3)]),
            pr(2, [run(status="failure")]),
            pr(3, [run()], blocker=True),
            pr(4, [run()], ci_head=OTHER),
            pr(5),
        ))
        total = report["total"]
        self.assertEqual(total["open_prs"], 5)
        self.assertEqual(total["workflow_runs"], 5)
        self.assertEqual(total["latest_workflows"], 4)
        self.assertEqual(total["ci_measured_prs"], 3)
        self.assertEqual(total["ci_states"], {
            "failure": 1, "pending": 0, "unknown": 2, "observed_success": 2,
        })
        rows = report["pull_requests"]
        self.assertEqual([r["number"] for r in rows], [3, 2, 1, 4, 5])
        self.assertEqual(rows[2]["age_days"], 11)
        self.assertEqual(rows[3]["formal"], "unknown")
        self.assertIsNone(rows[3]["rollout_blocked"])
        self.assertEqual(total["reported_formal_pass"], 4)

    def test_empty_and_missing_not_green(self):
        report = snapshot_report(snapshot(pr(1), pr(2, []), pr(3, [run(status="other")])))
        self.assertEqual(report["total"]["ci_states"]["unknown"], 3)
        self.assertIsNone(snapshot_report(snapshot(pr()))["total"]["workflow_runs"])
        self.assertEqual(snapshot_report(snapshot(pr(1, [])))["total"]["workflow_runs"], 0)

    def test_strict_validation(self):
        base = snapshot(pr(1, [run()]))
        bad = []
        for field, value in [("number", True), ("head_sha", "fake"), ("draft", 0),
                             ("created_at", "2026-12-13T00:00:00Z"), ("body", "secret")]:
            item = copy.deepcopy(base)
            item["repositories"][0]["pull_requests"][0][field] = value
            bad.append(item)
        bad.append(snapshot(pr(), pr()))
        bad.append(snapshot(pr(1, [run(), run()])))
        bad.append(snapshot(pr(1, [run(), run(run_id=2)])))
        item = copy.deepcopy(base)
        item["repositories"].append(copy.deepcopy(item["repositories"][0]))
        item["repositories"][1]["repository"] = "DEMO/EXAMPLE"
        bad.append(item)
        for item in bad:
            with self.subTest(item=item):
                with self.assertRaises(SnapshotError):
                    snapshot_report(item)

    def test_file_limits_duplicate_keys_and_no_private_error(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "snapshot.json"
            path.write_text(json.dumps(snapshot(pr())), encoding="utf-8")
            self.assertEqual(load_snapshot(path)["total"]["open_prs"], 1)
            for raw in [b'{"x":1,"x":2}', b"not-json-private", b" " * (MAX_BYTES + 1)]:
                path.write_bytes(raw)
                with self.assertRaises(SnapshotError) as exc:
                    load_snapshot(path)
                self.assertNotIn("private", str(exc.exception))

    def test_html_escapes_and_labels_provenance(self):
        report = snapshot_report(snapshot(pr()))
        report["pull_requests"][0]["repository"] = "<script>private</script>"
        html = render_engineering(report)
        self.assertIn("&lt;script&gt;private&lt;/script&gt;", html)
        self.assertNotIn("<script>", html)
        self.assertIn("Dữ liệu PR giả lập", html)
        self.assertIn("Chưa biết", html)
        self.assertIn("Không xác nhận quyền merge/deploy", html)
        self.assertIn("--engineering-file", render_engineering(None))
