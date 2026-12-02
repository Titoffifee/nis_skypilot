import math
import unittest
from collections import Counter
from decimal import Decimal

from skypilot_bench.generator import (
    ALL_LOCATIONS,
    BASE_CAPACITY,
    BASE_PRICE_PER_CPU,
    PROVIDERS,
    REGIONS,
    generate_instance,
)
from skypilot_bench.model import validate_input


class GeneratorTests(unittest.TestCase):
    def test_catalog_structure_and_price_bounds(self):
        data = generate_instance("unpinned", 50, 0.0, 100)
        validate_input(data)
        self.assertEqual(len(data["offerings"]), 27)
        self.assertEqual(sum(r["capacity"] for r in data["offerings"]), 216)
        self.assertEqual(len(data["jobs"]), 50)

        p_factors = dict(PROVIDERS)
        r_factors = dict(REGIONS)
        for resource in data["offerings"]:
            self.assertEqual(resource["capacity"], BASE_CAPACITY)
            base = (
                BASE_PRICE_PER_CPU
                * resource["cpus"]
                * p_factors[resource["provider"]]
                * r_factors[resource["region"]]
            )
            price = Decimal(resource["price_usd_h"])
            self.assertGreaterEqual(price, base * Decimal("0.9") - Decimal("0.000001"))
            self.assertLessEqual(price, base * Decimal("1.1") + Decimal("0.000001"))

    def test_determinism_and_shortage_monotonicity(self):
        first = generate_instance("pinned", 50, 0.5, 101)
        second = generate_instance("pinned", 50, 0.5, 101)
        self.assertEqual(first, second)

        shortages = (0.0, 0.1, 0.25, 0.5, 0.75)
        instances = [generate_instance("pinned", 50, s, 101) for s in shortages]

        base_jobs = instances[0]["jobs"]
        base_prices = {r["id"]: r["price_usd_h"] for r in instances[0]["offerings"]}
        for shortage, instance in zip(shortages, instances):
            self.assertEqual(instance["jobs"], base_jobs)
            self.assertEqual(
                {r["id"]: r["price_usd_h"] for r in instance["offerings"]}, base_prices
            )
            total = sum(r["capacity"] for r in instance["offerings"])
            self.assertEqual(total, 216 - math.floor(shortage * 216))

        for low, high in zip(instances, instances[1:]):
            low_cap = {r["id"]: r["capacity"] for r in low["offerings"]}
            high_cap = {r["id"]: r["capacity"] for r in high["offerings"]}
            for rid in low_cap:
                self.assertGreaterEqual(low_cap[rid], high_cap[rid])

    def test_pinned_workload_split(self):
        data = generate_instance("pinned", 50, 0.0, 102)
        counts = Counter(len(job["allowed_locations"]) for job in data["jobs"])
        self.assertEqual(counts[len(ALL_LOCATIONS)], 10)
        self.assertEqual(counts[len(REGIONS)], 15)
        self.assertEqual(counts[1], 25)

    def test_control_workload_uniform_price_and_capacity(self):
        data = generate_instance("control", 50, 0.0, 100)
        validate_input(data)
        for resource in data["offerings"]:
            self.assertEqual(
                Decimal(resource["price_usd_h"]), BASE_PRICE_PER_CPU * resource["cpus"]
            )
        job_cpus = Counter(job["required_cpus"] for job in data["jobs"])
        for provider, _ in PROVIDERS:
            for cpus, needed in job_cpus.items():
                available = sum(
                    r["capacity"]
                    for r in data["offerings"]
                    if r["provider"] == provider and r["cpus"] == cpus
                )
                self.assertGreaterEqual(available, needed)
        with self.assertRaises(ValueError):
            generate_instance("control", 50, 0.5, 100)

    def test_invalid_parameters_rejected(self):
        with self.assertRaises(ValueError):
            generate_instance("unknown", 10, 0.0, 1)
        with self.assertRaises(ValueError):
            generate_instance("unpinned", 10, -0.1, 1)
        with self.assertRaises(ValueError):
            generate_instance("unpinned", 10, 1.5, 1)
        with self.assertRaises(ValueError):
            generate_instance("unpinned", -1, 0.0, 1)
