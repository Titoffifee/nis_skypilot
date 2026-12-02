"""End-to-end execution of the adapted SkyPilot ILP on synthetic instances."""

import json
import time
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from .adapter import load_capacity_optimizer
from .generator import generate_instance
from .metrics import evaluate_plan
from .model import validate_plan
from .runtime import offline_environment
from .sky_bridge import build_problem

OBJECTIVE_TOLERANCE = Decimal("0.00001")


def solve_joint(data, optimizer, *, time_limit=30.0):
    """Run the capacity-aware SkyPilot ILP on one validated instance."""
    started = time.perf_counter()
    problem = build_problem(data)
    solve_started = time.perf_counter()
    best, objective, status = optimizer._optimize_by_ilp(
        *problem.arguments,
        resource_capacities=problem.capacities,
        time_limit=time_limit,
    )
    solve_seconds = time.perf_counter() - solve_started
    if best is None:
        return {
            "method": "joint",
            "status": status,
            "plan": None,
            "objective_usd": None,
            "wall_seconds": time.perf_counter() - started,
            "solve_seconds": solve_seconds,
        }
    plan = problem.plan(best, allow_partial=True)
    return {
        "method": "joint",
        "status": status,
        "plan": plan,
        "objective_usd": objective,
        "wall_seconds": time.perf_counter() - started,
        "solve_seconds": solve_seconds,
    }


def _shortage_tag(shortage):
    return f"{shortage:.2f}".rstrip("0").rstrip(".").replace(".", "p") or "0"


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def _relative_or_str(path, base):
    try:
        return str(path.resolve().relative_to(base.resolve()))
    except ValueError:
        return str(path)


def check_monotonicity(runs):
    """Verify that lower shortage never reduces optimal placed count or raises optimal cost."""
    grouped = defaultdict(list)
    for row in runs:
        grouped[(row["workload"], row["num_jobs"], row["seed"])].append(row)

    checks = []
    for (workload, num_jobs, seed), items in sorted(grouped.items()):
        ordered = sorted(items, key=lambda item: item["shortage"])
        for low, high in zip(ordered, ordered[1:]):
            comparable = (
                low["valid"]
                and high["valid"]
                and low["solver_status"] == "optimal"
                and high["solver_status"] == "optimal"
            )
            if not comparable:
                checks.append(
                    {
                        "workload": workload,
                        "num_jobs": num_jobs,
                        "seed": seed,
                        "low_shortage": low["shortage"],
                        "high_shortage": high["shortage"],
                        "passed": False,
                        "reason": "Non-optimal or invalid run prevents monotonicity check",
                    }
                )
                continue
            low_cost = Decimal(low["cost_usd"])
            high_cost = Decimal(high["cost_usd"])
            placed_ok = low["placed"] >= high["placed"]
            cost_ok = low["placed"] > high["placed"] or low_cost <= high_cost + OBJECTIVE_TOLERANCE
            passed = placed_ok and cost_ok
            checks.append(
                {
                    "workload": workload,
                    "num_jobs": num_jobs,
                    "seed": seed,
                    "low_shortage": low["shortage"],
                    "high_shortage": high["shortage"],
                    "low_placed": low["placed"],
                    "high_placed": high["placed"],
                    "low_cost_usd": low["cost_usd"],
                    "high_cost_usd": high["cost_usd"],
                    "passed": passed,
                }
            )
    return checks


def run_pilot_series(
    source,
    *,
    workloads=("unpinned", "pinned"),
    num_jobs=50,
    shortages=(0.0, 0.5),
    seeds=(100, 101, 102),
    time_limit=30.0,
    artifacts_dir=None,
    repo_root=None,
):
    """Execute the end-to-end KT-2 pilot series offline and validate every plan."""
    ordered_shortages = tuple(sorted(float(s) for s in shortages))
    ordered_workloads = tuple(workloads)
    ordered_seeds = tuple(int(seed) for seed in seeds)

    with offline_environment():
        optimizer, metadata = load_capacity_optimizer(source)
        runs = []
        for workload in ordered_workloads:
            for seed in ordered_seeds:
                for shortage in ordered_shortages:
                    data = generate_instance(workload, num_jobs, shortage, seed)
                    result = solve_joint(data, optimizer, time_limit=time_limit)
                    plan = result["plan"]
                    available_machines = sum(r["capacity"] for r in data["offerings"])
                    run_id = f"{workload}_n{num_jobs}_s{_shortage_tag(shortage)}_seed{seed}"

                    if plan is None:
                        errors = ["no_plan"]
                        metrics = {
                            "placed": 0,
                            "total_jobs": num_jobs,
                            "placement_rate": None,
                            "complete": False,
                            "cost_usd": None,
                        }
                        objective_match = False
                    else:
                        errors, _, total_cost = validate_plan(data, plan, require_complete=False)
                        if errors:
                            metrics = {
                                "placed": 0,
                                "total_jobs": num_jobs,
                                "placement_rate": None,
                                "complete": False,
                                "cost_usd": None,
                            }
                            objective_match = False
                        else:
                            metrics = evaluate_plan(data, plan)
                            objective_diff = abs(Decimal(str(result["objective_usd"])) - total_cost)
                            objective_match = objective_diff <= OBJECTIVE_TOLERANCE

                    valid = not errors and objective_match
                    row = {
                        "run_id": run_id,
                        "method": result["method"],
                        "workload": workload,
                        "num_jobs": num_jobs,
                        "shortage": shortage,
                        "seed": seed,
                        "available_machines": available_machines,
                        "solver_status": result["status"],
                        "valid": valid,
                        "validation_errors": errors,
                        "objective_match": objective_match,
                        "placed": metrics["placed"],
                        "total_jobs": metrics["total_jobs"],
                        "placement_rate": metrics["placement_rate"],
                        "complete": metrics["complete"],
                        "cost_usd": metrics["cost_usd"],
                        "wall_seconds": round(result["wall_seconds"], 6),
                        "solve_seconds": round(result["solve_seconds"], 6),
                    }
                    if artifacts_dir is not None:
                        base = Path(repo_root) if repo_root is not None else Path(artifacts_dir)
                        input_path = Path(artifacts_dir) / "inputs" / f"{run_id}.json"
                        plan_path = Path(artifacts_dir) / "plans" / f"{run_id}.json"
                        _write_json(input_path, data)
                        _write_json(
                            plan_path,
                            {
                                "run_id": run_id,
                                "method": result["method"],
                                "solver_status": result["status"],
                                "plan": plan,
                                "metrics": metrics,
                                "validation_errors": errors,
                            },
                        )
                        row["input_path"] = _relative_or_str(input_path, base)
                        row["plan_path"] = _relative_or_str(plan_path, base)
                    runs.append(row)

    monotonicity = check_monotonicity(runs)
    invalid_runs = sum(1 for row in runs if not row["valid"])
    optimal_runs = sum(1 for row in runs if row["solver_status"] == "optimal")
    objective_mismatches = sum(1 for row in runs if not row["objective_match"])
    checks = {
        "validation": {
            "total_runs": len(runs),
            "valid_runs": len(runs) - invalid_runs,
            "invalid_runs": invalid_runs,
            "optimal_runs": optimal_runs,
            "objective_mismatches": objective_mismatches,
            "passed": invalid_runs == 0 and objective_mismatches == 0,
        },
        "monotonicity": {
            "pairs_checked": len(monotonicity),
            "pairs_passed": sum(1 for item in monotonicity if item["passed"]),
            "passed": all(item["passed"] for item in monotonicity),
            "details": monotonicity,
        },
    }
    return {
        **metadata,
        "config": {
            "method": "joint",
            "workloads": list(ordered_workloads),
            "num_jobs": num_jobs,
            "shortages": list(ordered_shortages),
            "seeds": list(ordered_seeds),
            "time_limit_seconds": time_limit,
        },
        "checks": checks,
        "runs": runs,
    }
