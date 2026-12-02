"""Aggregate raw pilot run logs into summary JSON and Markdown tables."""

import argparse
import json
import statistics
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

COST_QUANT = Decimal("0.0001")


def _fmt_decimal(value):
    return str(value.quantize(COST_QUANT, rounding=ROUND_HALF_UP))


def summarize_report(raw_report):
    """Aggregate raw run measurements by (workload, num_jobs, shortage)."""
    runs = raw_report["runs"]
    grouped = defaultdict(list)
    order = []
    for row in runs:
        key = (row["workload"], row["num_jobs"], row["shortage"])
        if key not in grouped:
            order.append(key)
        grouped[key].append(row)

    groups = []
    for key in order:
        workload, num_jobs, shortage = key
        items = grouped[key]
        valid_items = [item for item in items if item["valid"]]
        optimal_runs = sum(1 for item in items if item["solver_status"] == "optimal")
        complete_runs = sum(1 for item in valid_items if item["complete"])

        if valid_items:
            mean_placed = statistics.mean(item["placed"] for item in valid_items)
            mean_rate_pct = statistics.mean(item["placement_rate"] * 100 for item in valid_items)
            mean_cost = sum(Decimal(item["cost_usd"]) for item in valid_items) / len(valid_items)
            mean_cost_str = _fmt_decimal(mean_cost)
            min_placed = min(item["placed"] for item in valid_items)
            max_placed = max(item["placed"] for item in valid_items)
        else:
            mean_placed = None
            mean_rate_pct = None
            mean_cost_str = None
            min_placed = None
            max_placed = None

        wall_times = [item["wall_seconds"] for item in items]
        solve_times = [item["solve_seconds"] for item in items]
        groups.append(
            {
                "workload": workload,
                "num_jobs": num_jobs,
                "shortage": shortage,
                "available_machines": items[0]["available_machines"],
                "runs": len(items),
                "valid_runs": len(valid_items),
                "optimal_runs": optimal_runs,
                "complete_runs": complete_runs,
                "complete_rate_pct": round(complete_runs / len(items) * 100, 2),
                "mean_placed": round(mean_placed, 2) if mean_placed is not None else None,
                "min_placed": min_placed,
                "max_placed": max_placed,
                "mean_placement_rate_pct": (
                    round(mean_rate_pct, 2) if mean_rate_pct is not None else None
                ),
                "mean_cost_usd": mean_cost_str,
                "median_wall_seconds": round(statistics.median(wall_times), 4),
                "max_wall_seconds": round(max(wall_times), 4),
                "median_solve_seconds": round(statistics.median(solve_times), 4),
            }
        )

    return {
        "experiment": raw_report.get("experiment", "kt2-pilot"),
        "config": raw_report.get("config", {}),
        "checks": raw_report.get("checks", {}),
        "groups": groups,
        "runs": runs,
    }


def render_markdown(summary):
    """Render summary groups and per-run log as Markdown tables."""
    lines = [
        "# Результаты пробной серии",
        "",
        "## Сводные результаты",
        "",
        (
            "| Набор | Задач | Дефицит `s` | Машин | Валидных / всего | Оптимальных | "
            "Ср. размещено | Доля размещённых, % | Полных планов | Ср. стоимость, USD | "
            "Медиана времени, с | Макс. время, с |"
        ),
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in summary["groups"]:
        mean_placed = f"{group['mean_placed']:.2f}" if group["mean_placed"] is not None else "—"
        mean_rate = (
            f"{group['mean_placement_rate_pct']:.2f}%"
            if group["mean_placement_rate_pct"] is not None
            else "—"
        )
        mean_cost = group["mean_cost_usd"] if group["mean_cost_usd"] is not None else "—"
        lines.append(
            f"| `{group['workload']}` | {group['num_jobs']} | {group['shortage']:.2f} | "
            f"{group['available_machines']} | {group['valid_runs']}/{group['runs']} | "
            f"{group['optimal_runs']} | {mean_placed} | {mean_rate} | "
            f"{group['complete_runs']}/{group['runs']} ({group['complete_rate_pct']:.1f}%) | "
            f"{mean_cost} | {group['median_wall_seconds']:.4f} | "
            f"{group['max_wall_seconds']:.4f} |"
        )

    lines.extend(
        [
            "",
            "При разном составе размещённых задач стоимость напрямую не сравниваем.",
            "",
            "## Отдельные запуски",
            "",
            (
                "| Запуск | Набор | `s` | `seed` | Машин | Размещено | Доля, % | Полный | "
                "Стоимость, USD | Статус | Время, с | Валиден |"
            ),
            "|---|---|---:|---:|---:|---:|---:|---|---:|---|---:|---|",
        ]
    )
    for row in summary["runs"]:
        rate = f"{row['placement_rate'] * 100:.1f}%" if row["placement_rate"] is not None else "—"
        cost = row["cost_usd"] if row["cost_usd"] is not None else "—"
        lines.append(
            f"| `{row['run_id']}` | `{row['workload']}` | {row['shortage']:.2f} | "
            f"{row['seed']} | {row['available_machines']} | "
            f"{row['placed']}/{row['total_jobs']} | {rate} | "
            f"{'да' if row['complete'] else 'нет'} | {cost} | `{row['solver_status']}` | "
            f"{row['wall_seconds']:.4f} | {'да' if row['valid'] else 'нет'} |"
        )

    lines.append("")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarize KT-2 pilot run logs.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, default=None)
    parser.add_argument("--output-md", type=Path, default=None)
    args = parser.parse_args(argv)

    raw_report = json.loads(args.input.read_text())
    summary = summarize_report(raw_report)
    markdown = render_markdown(summary)

    if args.output_json is not None:
        args.output_json.parent.mkdir(parents=True, exist_ok=True)
        args.output_json.write_text(
            json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
    if args.output_md is not None:
        args.output_md.parent.mkdir(parents=True, exist_ok=True)
        args.output_md.write_text(markdown)

    print(markdown, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
