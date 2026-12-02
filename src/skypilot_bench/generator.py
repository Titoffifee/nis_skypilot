"""Deterministic synthetic catalog, workload, and shortage generator."""

import math
import random
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal

from .model import validate_input

PROVIDERS = (
    ("A", Decimal("0.9")),
    ("B", Decimal("1.0")),
    ("C", Decimal("1.2")),
)
REGIONS = (
    ("east", Decimal("0.8")),
    ("central", Decimal("1.0")),
    ("west", Decimal("1.3")),
)
CPU_TYPES = (
    (2, "cpu2"),
    (4, "cpu4"),
    (8, "cpu8"),
)
BASE_PRICE_PER_CPU = Decimal("0.05")
BASE_CAPACITY = 8
DURATION_CHOICES = ("0.5", "1", "2")
PRICE_QUANT = Decimal("0.000001")
ALL_LOCATIONS = [[provider, region] for provider, _ in PROVIDERS for region, _ in REGIONS]
PROVIDER_LOCATIONS = {
    provider: [[provider, region] for region, _ in REGIONS] for provider, _ in PROVIDERS
}


def _stream_rng(seed, tag):
    return random.Random(f"p17-v1:{seed}:{tag}")


def _quantize_price(value):
    return str(value.quantize(PRICE_QUANT, rounding=ROUND_HALF_UP))


def generate_catalog(seed, *, control=False):
    """Build the 27-offering (216-machine) synthetic catalog for a seed."""
    rng = _stream_rng(seed, "catalog")
    offerings = []
    for provider, provider_factor in PROVIDERS:
        for region, region_factor in REGIONS:
            for cpus, instance_type in CPU_TYPES:
                if control:
                    price = BASE_PRICE_PER_CPU * cpus
                else:
                    jitter = Decimal(str(rng.uniform(0.9, 1.1)))
                    price = BASE_PRICE_PER_CPU * cpus * provider_factor * region_factor * jitter
                offerings.append(
                    {
                        "id": f"{provider}/{region}/{instance_type}",
                        "provider": provider,
                        "region": region,
                        "instance_type": instance_type,
                        "cpus": cpus,
                        "price_usd_h": _quantize_price(price),
                        "capacity": BASE_CAPACITY,
                    }
                )
    return offerings


def apply_shortage(offerings, shortage, seed):
    """Remove floor(shortage * total_machines) slots monotonically by seed."""
    if isinstance(shortage, bool) or not isinstance(shortage, (int, float)):
        raise ValueError("shortage must be a number in [0, 1]")
    if not math.isfinite(shortage) or not 0.0 <= shortage <= 1.0:
        raise ValueError("shortage must be in [0, 1]")

    slots = [offering["id"] for offering in offerings for _ in range(offering["capacity"])]
    rng = _stream_rng(seed, "shortage")
    rng.shuffle(slots)
    removed = Counter(slots[: math.floor(shortage * len(slots))])

    result = []
    for offering in offerings:
        updated = dict(offering)
        updated["capacity"] = offering["capacity"] - removed[offering["id"]]
        result.append(updated)
    return result


def generate_jobs(workload, num_jobs, seed):
    """Generate independent CPU jobs for 'unpinned', 'pinned', or 'control'."""
    if workload not in ("unpinned", "pinned", "control"):
        raise ValueError(f"Unsupported workload: {workload!r}")
    if type(num_jobs) is not int or num_jobs < 0:
        raise ValueError("num_jobs must be a nonnegative integer")

    rng = _stream_rng(seed, f"jobs:{workload}:{num_jobs}")
    cpu_options = [cpus for cpus, _ in CPU_TYPES]
    provider_names = [provider for provider, _ in PROVIDERS]

    if workload == "pinned":
        n_flex = round(0.2 * num_jobs)
        n_provider = round(0.3 * num_jobs)
        n_region = num_jobs - n_flex - n_provider
        modes = ["all"] * n_flex + ["provider"] * n_provider + ["region"] * n_region
        rng.shuffle(modes)
    else:
        modes = ["all"] * num_jobs

    jobs = []
    for index, mode in enumerate(modes):
        cpus = rng.choice(cpu_options)
        duration = rng.choice(DURATION_CHOICES)
        if mode == "all":
            allowed = [list(pair) for pair in ALL_LOCATIONS]
        elif mode == "provider":
            provider = rng.choice(provider_names)
            allowed = [list(pair) for pair in PROVIDER_LOCATIONS[provider]]
        else:
            allowed = [list(rng.choice(ALL_LOCATIONS))]
        jobs.append(
            {
                "id": f"job_{index:03d}",
                "required_cpus": cpus,
                "duration_h": duration,
                "deadline_h": duration,
                "allowed_locations": allowed,
            }
        )
    return jobs


def generate_instance(workload, num_jobs, shortage, seed):
    """Generate and validate a complete benchmark instance."""
    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if workload == "control":
        if shortage != 0:
            raise ValueError("Control workload does not use shortage")
        jobs = generate_jobs("control", num_jobs, seed)
        offerings = generate_catalog(seed, control=True)
        cpu_counts = Counter(job["required_cpus"] for job in jobs)
        regions_per_provider = len(REGIONS)
        for offering in offerings:
            needed = math.ceil(cpu_counts[offering["cpus"]] / regions_per_provider)
            offering["capacity"] = max(BASE_CAPACITY, needed)
    else:
        offerings = apply_shortage(generate_catalog(seed, control=False), shortage, seed)
        jobs = generate_jobs(workload, num_jobs, seed)

    data = {"offerings": offerings, "jobs": jobs}
    validate_input(data)
    return data
