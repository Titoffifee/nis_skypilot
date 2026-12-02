import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

from skypilot_bench.checks.cli import execute
from skypilot_bench.summarize import summarize_report


class ReportTests(unittest.TestCase):
    def test_mean_cost_includes_feasible_plans_and_excludes_invalid_runs(self):
        optimal = {
            "workload": "unpinned",
            "num_jobs": 1,
            "shortage": 0.0,
            "available_machines": 2,
            "solver_status": "optimal",
            "valid": True,
            "complete": True,
            "placed": 1,
            "placement_rate": 1.0,
            "cost_usd": "10",
            "wall_seconds": 0.2,
            "solve_seconds": 0.1,
        }
        feasible = {**optimal, "solver_status": "feasible", "cost_usd": "14"}
        invalid = {**optimal, "valid": False, "cost_usd": "900"}

        runs = [optimal, feasible, invalid]
        group = summarize_report({"runs": runs})["groups"][0]

        self.assertEqual(group["runs"], len(runs))
        self.assertEqual(group["valid_runs"], 2)
        self.assertEqual(Decimal(group["mean_cost_usd"]), Decimal("12"))

    def test_failed_check_writes_failed_report_to_new_directory(self):
        def fail(args):
            raise ValueError("broken input")

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "new/result.json"
            with redirect_stdout(io.StringIO()):
                code = execute("example", fail, argv=["--output", str(output)])
            report = json.loads(output.read_text())
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "failed")
        self.assertIn("broken input", report["reason"])
        self.assertIn("os", report["environment"])
