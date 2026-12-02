import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from skypilot_bench.checks.paths import SOURCE
from skypilot_bench.experiment import check_monotonicity
from skypilot_bench.pilot import main as pilot_main
from skypilot_bench.summarize import main as summarize_main


class PilotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ.get("SKYPILOT_BENCH_SOURCE", SOURCE)).resolve()

    def test_end_to_end_pilot_and_summarize(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            raw_path = tmp / "raw.json"
            artifacts_dir = tmp / "artifacts"
            summary_json = tmp / "summary.json"
            summary_md = tmp / "summary.md"

            with redirect_stdout(io.StringIO()):
                code = pilot_main(
                    [
                        "--source",
                        str(self.source),
                        "--workloads",
                        "unpinned",
                        "pinned",
                        "--num-jobs",
                        "12",
                        "--shortages",
                        "0.0",
                        "0.5",
                        "--seeds",
                        "100",
                        "--artifacts-dir",
                        str(artifacts_dir),
                        "--output",
                        str(raw_path),
                    ]
                )
            raw = json.loads(raw_path.read_text())
            self.assertEqual(code, 0, raw)
            self.assertEqual(raw["status"], "passed")
            self.assertEqual(len(raw["runs"]), 4)
            self.assertTrue(raw["checks"]["validation"]["passed"])
            self.assertTrue(raw["checks"]["monotonicity"]["passed"])
            self.assertEqual(len(list((artifacts_dir / "inputs").glob("*.json"))), 4)
            self.assertEqual(len(list((artifacts_dir / "plans").glob("*.json"))), 4)

            with redirect_stdout(io.StringIO()):
                sum_code = summarize_main(
                    [
                        "--input",
                        str(raw_path),
                        "--output-json",
                        str(summary_json),
                        "--output-md",
                        str(summary_md),
                    ]
                )
            self.assertEqual(sum_code, 0)
            summary = json.loads(summary_json.read_text())
            self.assertEqual(len(summary["groups"]), 4)
            self.assertIn("Сводные результаты", summary_md.read_text())

    def test_monotonicity_detects_regression(self):
        runs = [
            {
                "workload": "pinned",
                "num_jobs": 10,
                "seed": 1,
                "shortage": 0.0,
                "valid": True,
                "solver_status": "optimal",
                "placed": 8,
                "cost_usd": "10.0",
            },
            {
                "workload": "pinned",
                "num_jobs": 10,
                "seed": 1,
                "shortage": 0.5,
                "valid": True,
                "solver_status": "optimal",
                "placed": 9,
                "cost_usd": "11.0",
            },
        ]
        results = check_monotonicity(runs)
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0]["passed"])
