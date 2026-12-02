"""Solve a saved input and write its plan, validation and metrics."""

import argparse
import hashlib
import json
from decimal import Decimal
from pathlib import Path

from .adapter import load_capacity_optimizer
from .checks.cli import environment
from .checks.paths import SOURCE
from .experiment import OBJECTIVE_TOLERANCE, solve_joint
from .metrics import evaluate_plan
from .oracle import enumerate_plans
from .runtime import offline_environment


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--time-limit", type=float, default=30)
    parser.add_argument("--check-oracle", action="store_true")
    args = parser.parse_args(argv)
    if args.input.resolve() == args.output.resolve():
        parser.error("input and output must be different files")
    report = {"environment": environment()}
    try:
        raw = args.input.read_bytes()
        data = json.loads(raw)
        report.update(input=data, input_sha256=hashlib.sha256(raw).hexdigest())
        if args.check_oracle and (len(data["jobs"]) > 8 or len(data["offerings"]) > 4):
            raise ValueError("Enumeration is limited to 8 tasks and 4 offerings")
        with offline_environment():
            optimizer, metadata = load_capacity_optimizer(args.source)
            result = solve_joint(data, optimizer, time_limit=args.time_limit)
        report.update(metadata)
        report.update(
            solver_status=result["status"],
            optimality_proven=result["status"] == "optimal",
            plan=result["plan"],
            solve_seconds=result["solve_seconds"],
        )
        if result["plan"] is None:
            report.update(status="no_plan", validation=None, metrics=None)
        else:
            metrics = evaluate_plan(data, result["plan"])
            matches = (
                abs(Decimal(str(result["objective_usd"])) - Decimal(metrics["cost_usd"]))
                <= OBJECTIVE_TOLERANCE
            )
            report.update(metrics=metrics, validation={"valid": True, "objective_match": matches})
            if not matches:
                raise ValueError("Solver objective differs from validated plan cost")
            if args.check_oracle:
                expected = min(
                    (-len(plan), sum((Decimal(row["cost_usd"]) for row in plan), Decimal(0)))
                    for plan in enumerate_plans(data, allow_partial=True)
                )
                matched = (-metrics["placed"], Decimal(metrics["cost_usd"])) == expected
                report["oracle"] = {
                    "placed": -expected[0],
                    "cost_usd": str(expected[1]),
                    "matches": matched,
                }
                if not matched:
                    raise ValueError("Plan differs from exhaustive optimum")
            report["status"] = "passed"
    except Exception as exc:
        report.update(status="failed", reason=f"{type(exc).__name__}: {exc}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(f"Run: {report['status']}; solver: {report.get('solver_status', 'not started')}")
    if report.get("metrics"):
        metrics = report["metrics"]
        print(
            f"Placed: {metrics['placed']}/{metrics['total_jobs']}; cost: {metrics['cost_usd']} USD"
        )
        print(f"Optimality proven by solver: {report['optimality_proven']}")
        for row in report["plan"]:
            print(f"  {row['job_id']} -> {row['offering_id']}: {row['cost_usd']}")
        validation = report["validation"]
        print(f"Constraints: {validation['valid']}; objective: {validation['objective_match']}")
        print(f"Enumeration: {report.get('oracle', {}).get('matches', 'not requested')}")
    if "reason" in report:
        print(report["reason"])
    print(f"Report: {args.output}")
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
