import itertools
import json
import os
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

from agentops.review_metrics import (
    ReviewInputError,
    ReviewSample,
    aggregate_review_samples,
    review_report,
)

ROOT = Path(__file__).resolve().parents[1]


def valid(**changes: object) -> dict[str, object]:
    return {
        "sample_id": "R1",
        "workflow": "codex",
        "change_kind": "fix",
        "size": "small",
        "review_state": "complete",
        "active_review_seconds": 120,
        "rework_required": False,
        **changes,
    }


class ReviewMetricsTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "sample.jsonl"

    def write(self, *rows: dict[str, object]) -> None:
        self.path.write_text(
            "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
        )

    def test_separate_denominators_and_strata(self) -> None:
        self.write(
            valid(rework_required=True),
            valid(sample_id="R2", active_review_seconds=121, rework_required=None),
            valid(sample_id="R3", active_review_seconds=None, rework_required=False),
            valid(sample_id="R4", workflow="manual", active_review_seconds=0),
            valid(sample_id="R5", size="large", active_review_seconds=None, rework_required=None),
            valid(
                sample_id="R6", review_state="pending", active_review_seconds=None,
                rework_required=None,
            ),
        )
        report = review_report(self.path)
        self.assertNotIn("sample_id", json.dumps(report))
        large, codex, manual = report["cohorts"]
        self.assertIsNone(large["median_active_review_seconds"])
        self.assertIsNone(large["rework_rate_bps"])
        self.assertEqual(
            (codex["samples"], codex["reviews_complete"], codex["active_time_measured"]),
            (4, 3, 2),
        )
        self.assertEqual(codex["median_active_review_seconds"], 120.5)
        self.assertEqual((codex["rework_required"], codex["rework_known"]), (1, 2))
        self.assertEqual(codex["rework_rate_bps"], 5000)
        self.assertEqual(manual["median_active_review_seconds"], 0.0)
        self.assertEqual(manual["rework_rate_bps"], 0)

    def test_rejects_duplicate_rows_extra_fields_invalid_values_without_echo(self) -> None:
        secret_like = "secret-marker-do-not-echo"
        for rows in [
            [valid(), valid()],
            [valid(**{secret_like: "value"})],
            [valid(workflow=secret_like)],
            [valid(sample_id="R01")],
            [valid(active_review_seconds=True)],
            [valid(active_review_seconds=-1)],
            [valid(active_review_seconds=604801)],
            [valid(rework_required=0)],
            [valid(review_state="pending")],
        ]:
            with self.subTest(rows=rows):
                self.write(*rows)
                with self.assertRaisesRegex(ReviewInputError, "line [12]") as failure:
                    review_report(self.path)
                self.assertNotIn(secret_like, str(failure.exception))

    def test_rejects_duplicate_json_keys_and_invalid_encoding(self) -> None:
        for raw in (b'{"workflow":"manual","workflow":"codex"}', b"\xff\xfe"):
            self.path.write_bytes(raw)
            with self.assertRaisesRegex(ReviewInputError, r"line 1:"):
                review_report(self.path)

    def test_file_limits_and_utf8_sig(self) -> None:
        self.write(valid())
        self.path.write_bytes(b"\xef\xbb\xbf" + self.path.read_bytes())
        self.assertEqual(len(review_report(self.path)["cohorts"]), 1)
        with patch("agentops.review_metrics.MAX_LINE_BYTES", 25):
            with self.assertRaisesRegex(ReviewInputError, "byte limit"):
                review_report(self.path)
        with patch("agentops.review_metrics.MAX_ROWS", 1):
            self.write(valid(), valid(sample_id="R2"))
            with self.assertRaisesRegex(ReviewInputError, "line limit"):
                review_report(self.path)

    def test_local_cli_fail_closed_and_does_not_modify_input(self) -> None:
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        command = [sys.executable, "-m", "agentops.review_metrics", str(self.path)]
        self.write(valid())
        before = self.path.read_bytes()
        result = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(result.stdout), review_report(self.path))
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.path.read_bytes(), before)
        self.write(valid(), valid())
        failure = subprocess.run(command, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(failure.returncode, 2)
        self.assertEqual(failure.stdout, "")
        self.assertNotIn("R1", failure.stderr)

    def test_example_marks_synthetic_outside_strict_row_schema(self) -> None:
        example = ROOT / "docs" / "examples" / "pr-review-synthetic.jsonl"
        metadata = json.loads(example.with_suffix(".metadata.json").read_text(encoding="utf-8"))
        self.assertEqual(set(metadata), {"fixture", "synthetic"})
        self.assertIs(metadata["synthetic"], True)
        self.assertEqual(metadata["fixture"], example.name)
        self.assertEqual(sum(c["samples"] for c in review_report(example)["cohorts"]), 6)

        # A marker inside a report row would fail the strict production input schema.
        self.write(valid(synthetic=True))
        with self.assertRaisesRegex(ReviewInputError, "expected exactly"):
            review_report(self.path)

    def test_exhaustive_model_with_independent_reference(self) -> None:
        # Domain includes unknown, zero, both outcomes, two strata and pending reviews.
        row_classes = [
            ("complete", seconds, rework)
            for seconds in (None, 0, 3)
            for rework in (None, True, False)
        ] + [("pending", None, None)]
        domain = list(itertools.product(("codex", "manual"), row_classes))

        def ref(rows: tuple) -> dict:
            result = {}
            for tool in ("codex", "manual"):
                selected = [state for name, state in rows if name == tool]
                if not selected:
                    continue
                completed = [data for data in selected if data[0] == "complete"]
                durations = sorted(t for _, t, _ in completed if t is not None)
                outcomes = [flag for _, _, flag in completed if flag is not None]
                n = len(durations)
                midpoint = (
                    Fraction(durations[(n - 1) // 2] + durations[n // 2], 2) if n else None
                )
                integer = (
                    int(Fraction(sum(outcomes) * 10_000, len(outcomes)) + Fraction(1, 2))
                    if outcomes else None
                )
                result[tool] = (
                    len(selected), len(completed), n, midpoint,
                    len(outcomes), sum(outcomes), integer,
                )
            return result

        checks = 0
        for length in range(4):
            for inputs in itertools.product(domain, repeat=length):
                samples = [
                    ReviewSample(f"R{i}", tool, "fix", "small", state, seconds, flag)
                    for i, (tool, (state, seconds, flag)) in enumerate(inputs, 1)
                ]
                actual = aggregate_review_samples(samples)
                self.assertEqual(actual, aggregate_review_samples(samples[::-1]))
                self.assertEqual({
                    c["workflow"]: (
                        c["samples"], c["reviews_complete"], c["active_time_measured"],
                        c["median_active_review_seconds"], c["rework_known"],
                        c["rework_required"], c["rework_rate_bps"],
                    )
                    for c in actual["cohorts"]
                }, ref(inputs))
                checks += 1
        self.assertEqual(checks, 8_421)


if __name__ == "__main__":
    unittest.main()
