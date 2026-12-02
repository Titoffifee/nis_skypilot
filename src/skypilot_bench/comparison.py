"""Compare placement costs only for identical sets of tasks."""

from .model import validate_plan


def compare_costs(data, left, right):
    costs = []
    for plan in (left, right):
        errors, _, total = validate_plan(data, plan, require_complete=False)
        if errors:
            raise ValueError(f"Invalid plan: {errors}")
        costs.append(total)
    if {row["job_id"] for row in left} != {row["job_id"] for row in right}:
        return {"comparable": False, "reason": "different_tasks", "difference_usd": None}
    return {"comparable": True, "difference_usd": str(costs[0] - costs[1])}
