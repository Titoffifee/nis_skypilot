import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from skypilot_bench.checks.fixtures import large_cases
from skypilot_bench.checks.paths import DATA, SOURCE
from skypilot_bench.comparison import compare_costs
from skypilot_bench.greedy import place
from skypilot_bench.oracle import enumerate_plans
from skypilot_bench.run import main


class SavedRunTests(unittest.TestCase):
    def run_example(self, extra=()):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "result.json"
            with redirect_stdout(io.StringIO()):
                code = main(
                    [
                        "--input",
                        str(DATA / "capacity-six-jobs.json"),
                        "--output",
                        str(output),
                        "--source",
                        os.environ.get("SKYPILOT_BENCH_SOURCE", str(SOURCE)),
                        *extra,
                    ]
                )
            return code, json.loads(output.read_text())

    def test_saved_example_matches_known_answer(self):
        code, result = self.run_example(["--check-oracle"])
        self.assertEqual(code, 0)
        self.assertEqual(result["metrics"]["placed"], 6)
        self.assertEqual(Decimal(result["metrics"]["cost_usd"]), Decimal("9.90"))
        self.assertTrue(result["oracle"]["matches"])
        self.assertTrue(result["optimality_proven"])

    def test_no_plan_is_not_reported_as_optimal(self):
        result = {"status": "unknown", "plan": None, "solve_seconds": 0.1}
        with patch("skypilot_bench.run.solve_joint", return_value=result):
            code, report = self.run_example()
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "no_plan")
        self.assertFalse(report["optimality_proven"])
        self.assertIsNone(report["metrics"])

    def test_incumbent_is_valid_but_not_proven_optimal(self):
        from skypilot_bench.experiment import solve_joint

        def incumbent(*args, **kwargs):
            result = solve_joint(*args, **kwargs)
            result["status"] = "feasible"
            return result

        with patch("skypilot_bench.run.solve_joint", side_effect=incumbent):
            code, report = self.run_example()
        self.assertEqual(code, 0)
        self.assertFalse(report["optimality_proven"])

    def test_equal_counts_do_not_make_different_work_comparable(self):
        for case in (large_cases()[0], large_cases()[2]):
            best = min(
                enumerate_plans(case.data, allow_partial=True),
                key=lambda p: (-len(p), sum(Decimal(r["cost_usd"]) for r in p)),
            )
            greedy = place(case.data)["plan"]
            comparison = compare_costs(case.data, best, greedy)
            if len(case.data["jobs"]) == 6:
                self.assertTrue(comparison["comparable"])
                self.assertEqual(Decimal(comparison["difference_usd"]), Decimal("-0.60"))
            else:
                self.assertEqual(len(best), len(greedy))
                self.assertFalse(comparison["comparable"])
                self.assertIsNone(comparison["difference_usd"])
