"""CLI entrypoint for the KT-2 end-to-end pilot scenario."""

import argparse
import json
from pathlib import Path

from .checks.cli import environment
from .checks.paths import ROOT, SOURCE
from .experiment import run_pilot_series


def build_parser():
    parser = argparse.ArgumentParser(description="Run the KT-2 end-to-end pilot series.")
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument(
        "--workloads",
        nargs="+",
        choices=("unpinned", "pinned", "control"),
        default=["unpinned", "pinned"],
    )
    parser.add_argument("--num-jobs", type=int, default=50)
    parser.add_argument("--shortages", nargs="+", type=float, default=[0.0, 0.5])
    parser.add_argument("--seeds", nargs="+", type=int, default=[100, 101, 102])
    parser.add_argument("--time-limit", type=float, default=30.0)
    parser.add_argument("--artifacts-dir", type=Path, default=None)
    parser.add_argument("--output", type=Path, default=None)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    report = {"experiment": "kt2-pilot", "environment": environment()}
    try:
        result = run_pilot_series(
            args.source,
            workloads=args.workloads,
            num_jobs=args.num_jobs,
            shortages=args.shortages,
            seeds=args.seeds,
            time_limit=args.time_limit,
            artifacts_dir=args.artifacts_dir,
            repo_root=ROOT,
        )
        report.update(result)
        all_passed = (
            result["checks"]["validation"]["passed"] and result["checks"]["monotonicity"]["passed"]
        )
        report["status"] = "passed" if all_passed else "failed"
    except Exception as exc:
        report.update(status="failed", reason=f"{type(exc).__name__}: {exc}")

    rendered = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered)

    if report["status"] == "passed":
        checks = report["checks"]
        print(
            f"kt2-pilot: {report['status']} "
            f"({checks['validation']['valid_runs']}/{checks['validation']['total_runs']} valid, "
            f"{checks['validation']['optimal_runs']} optimal, "
            f"monotonicity {checks['monotonicity']['pairs_passed']}/"
            f"{checks['monotonicity']['pairs_checked']})"
        )
        if args.output is not None:
            print(f"raw log written to {args.output}")
        return 0

    print(rendered, end="")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
