"""Summarize observed daily food quantities and derive scenario caps."""

from __future__ import annotations
import math
from collections import defaultdict
from typing import Any
import numpy as np
from diet_optimization.optimization.utils import parse_quantity_in_grams

ROBUST_PERCENTILE_MIN_POSITIVE_DAYS = 20


def daily_quantity_support(plans: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarize per-food daily grams, including source days where the food is absent."""
    all_days: list[tuple[int, dict[str, float]]] = []
    food_plan_ids: defaultdict[str, set[int]] = defaultdict(set)
    for plan_index, plan in enumerate(plans, start=1):
        for day in plan.values():
            if not isinstance(day, dict):
                continue
            totals: defaultdict[str, float] = defaultdict(float)
            for items in day.values():
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict) or not isinstance(item.get("alimento"), str):
                        continue
                    grams = parse_quantity_in_grams(item.get("quantidade", 0))
                    if grams <= 0 or not math.isfinite(grams):
                        continue
                    name = item["alimento"]
                    totals[name] += grams
                    food_plan_ids[name].add(plan_index)
            all_days.append((plan_index, dict(totals)))

    rows: list[dict[str, Any]] = []
    for name in sorted(food_plan_ids):
        positive_daily_grams = [
            totals.get(name, 0.0) for _plan_index, totals in all_days
            if totals.get(name, 0.0) > 0
        ]
        if not positive_daily_grams:
            continue
        percentile_cap = (
            float(np.percentile(positive_daily_grams, 95))
            if len(positive_daily_grams) >= ROBUST_PERCENTILE_MIN_POSITIVE_DAYS
            else max(positive_daily_grams)
        )
        rows.append({
            "food_original": name,
            "source_plans_with_food": len(food_plan_ids[name]),
            "source_days": len(all_days),
            "positive_days": len(positive_daily_grams),
            "minimum_positive_daily_g": round(min(positive_daily_grams), 6),
            "observed_max_daily_g": round(max(positive_daily_grams), 6),
            "p95_positive_daily_g": round(float(np.percentile(positive_daily_grams, 95)), 6)
            if len(positive_daily_grams) >= ROBUST_PERCENTILE_MIN_POSITIVE_DAYS else None,
            "p95_cap_g": round(percentile_cap, 6),
            "p95_cap_basis": "positive_day_p95" if len(positive_daily_grams) >= ROBUST_PERCENTILE_MIN_POSITIVE_DAYS
            else "observed_max_fallback_below_20_positive_days",
        })
    return rows


def cap_map(rows: list[dict[str, Any]], scenario: str) -> dict[str, float]:
    if scenario == "observed_max":
        return {row["food_original"]: float(row["observed_max_daily_g"]) for row in rows}
    if scenario == "p95_positive_or_max_fallback":
        return {row["food_original"]: float(row["p95_cap_g"]) for row in rows}
    raise ValueError(f"Unsupported quantity-cap scenario: {scenario}")
