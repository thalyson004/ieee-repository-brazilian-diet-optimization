"""Assess daily and mean nutrient bounds in retained five-day plans."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import logging
import math
import statistics
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
TOLERANCE = 1e-8
NUTRIENT_EN = {
    "Energia": "Energy", "Carboidrato total": "Carbohydrate", "Proteína": "Protein",
    "Lipídios": "Lipids", "Fibra alimentar": "Fiber", "Vitamina A (RAE)": "Vitamin A",
    "Vitamina C": "Vitamin C", "Vitamina D": "Vitamin D", "Alfa-tocoferol (Vitamina E)": "Vitamin E",
    "Tiamina": "Thiamin", "Riboflavina": "Riboflavin", "Niacina": "Niacin",
    "Vitamina B6": "Vitamin B6", "Vitamina B12": "Vitamin B12", "Cálcio": "Calcium",
    "Magnésio": "Magnesium", "Sódio": "Sodium",
}


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write_csv(path, rows):
    if not rows:
        raise ValueError(f"No rows for {path.name}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def context(root):
    return (read(root / "derived/mapa-sustentavel-tbca.json"),
            read(root / "base/mapa-tbca-completo.json"),
            read(root / "base/mapa-sustentavel-pegadas.json"))


def foods(plan):
    return [item for meals in plan.values() for items in meals.values() for item in items]


def daily_values(meals, ctx, fields):
    mapping, database, environmental = ctx
    totals = defaultdict(float)
    missing = set()
    carbon = 0.0
    for items in meals.values():
        for item in items:
            q = float(str(item["quantidade"]).replace(",", "."))
            if not math.isfinite(q) or q < 0:
                raise ValueError("Invalid food quantity")
            if q == 0:
                continue
            name = item["alimento"]
            record = database.get(mapping.get(name), {}).get("nutrientes", {})
            for field in fields:
                v = record.get(field)
                if not isinstance(v, (int, float)) or not math.isfinite(v):
                    missing.add(field)
                else:
                    totals[field] += float(v) * q / 100
            if name not in environmental:
                raise ValueError(f"Missing environmental lookup: {name}")
            carbon += float(environmental[name]["carbon_footprint"]) * q / 100
    return dict(totals), missing, carbon


def amount(value, direction, target):
    delta = target - value if direction == "lower" else value - target
    return delta if delta > TOLERANCE else 0.0


def assess(plan, ctx, bounds):
    if len(plan) != 5:
        raise ValueError("Expected a five-day final plan")
    fields = {field for field, _, _ in bounds}
    fields.update(("Energia", "Carboidrato disponível", "Sódio", "Vitamina C"))
    daily = [daily_values(meals, ctx, fields) for meals in plan.values()]
    by_bound = []
    for field, direction, target in bounds:
        vals = [totals.get(field, 0.0) for totals, _, _ in daily]
        misses = [amount(v, direction, target) for v in vals]
        complete = [field not in missing for _, missing, _ in daily]
        mean = statistics.mean(vals)
        by_bound.append({"nutrient": field, "direction": direction, "target": target,
                         "mean_violation": amount(mean, direction, target),
                         "daily_magnitudes": misses, "complete_days": complete})
    passed_days = [all(row["daily_magnitudes"][i] == 0 for row in by_bound) for i in range(5)]
    complete_days = [all(row["complete_days"][i] for row in by_bound) for i in range(5)]
    complete = all(complete_days)
    return {"mean_conforms": all(row["mean_violation"] == 0 for row in by_bound),
            "all_days_conform": all(passed_days), "complete": complete,
            "conforming_days": sum(passed_days), "complete_days": sum(complete_days),
            "complete_conforming_days": sum(a and b for a, b in zip(passed_days, complete_days)),
            "carbon": statistics.mean(v[2] for v in daily),
            "energy": statistics.mean(v[0].get("Energia", 0) for v in daily),
            "sodium": statistics.mean(v[0].get("Sódio", 0) for v in daily),
            "vitamin_c": statistics.mean(v[0].get("Vitamina C", 0) for v in daily),
            "diversity": len({item["alimento"] for item in foods(plan)}), "bounds": by_bound}


def joint_conformity_summary(metrics):
    """Summarize simultaneous satisfaction of all bounds, with coverage flags."""
    groups = defaultdict(list)
    for row in metrics:
        if row["experiment"] in ("selected", "replication"):
            groups[(row["experiment"], row["method"], row["profile"])].append(row)
    rows = []
    for (collection, method, profile), group in sorted(groups.items()):
        n, days = len(group), 5 * len(group)
        means = sum(str(r["mean_conforms"]) == "True" for r in group)
        all_days = sum(str(r["all_days_conform"]) == "True" for r in group)
        day_count = sum(int(r["conforming_days"]) for r in group)
        rows.append({"collection": collection, "method": method, "profile": profile,
                     "plans": n, "days": days,
                     "complete_plans": sum(str(r["complete"]) == "True" for r in group),
                     "complete_days": sum(int(r["complete_days"]) for r in group),
                     "computed_mean_conforming_plans": means,
                     "computed_all_days_conforming_plans": all_days,
                     "computed_conforming_days": day_count,
                     "complete_mean_conforming_plans": sum(
                         str(r["complete"]) == str(r["mean_conforms"]) == "True" for r in group),
                     "complete_all_days_conforming_plans": sum(
                         str(r["complete"]) == str(r["all_days_conform"]) == "True" for r in group),
                     "mean_conformity_pct": 100 * means / n,
                     "all_days_conformity_pct": 100 * all_days / n,
                     "daily_conformity_pct": 100 * day_count / days})
    return rows


def weight_nutrient_summary(checks):
    """Summarize each nutrient bound within a paired-seed weight setting."""
    groups = defaultdict(list)
    for row in checks:
        if row["experiment"] == "weights":
            groups[(row["variant"], row["method"], row["profile"], row["nutrient"], row["direction"])].append(row)
    rows = []
    weights = {"baseline": 1, "environmental-weight-0.5": 0.5, "environmental-weight-2.0": 2}
    for (variant, method, profile, nutrient, direction), group in sorted(groups.items()):
        n, days = len(group), 5 * len(group)
        misses = sum(int(r["violating_days"]) for r in group)
        mean_misses = sum(float(r["mean_violation"]) > 0 for r in group)
        rows.append({"variant": variant, "method": method, "profile": profile,
                     "environmental_weight": weights[variant], "nutritional_weight": 1,
                     "nutrient": NUTRIENT_EN[nutrient], "direction": direction,
                     "target": float(group[0]["target"]), "plans": n, "days": days,
                     "violating_plan_means": mean_misses,
                     "violating_plan_means_pct": 100 * mean_misses / n,
                     "violating_days": misses, "violating_days_pct": 100 * misses / days,
                     "mean_daily_deviation": statistics.mean(float(r["mean_daily_violation"]) for r in group),
                     "mean_daily_relative_deviation_pct": statistics.mean(
                         float(r["mean_daily_relative_violation_pct"]) for r in group),
                     "max_daily_deviation": max(float(r["max_violation"]) for r in group),
                     "complete_days": sum(int(r["complete_days"]) for r in group)})
    return rows


def recalculate_bundle(bundle, selected_maps, replication_maps, out):
    with gzip.open(bundle, "rt", encoding="utf-8") as stream:
        payload = json.load(stream)
    contexts = {"selected": context(selected_maps), "replication": context(replication_maps)}
    metrics, checks, ranked_rows = [], [], []
    for record in payload["records"]:
        result = assess(record["plan"], contexts[record["input_set"]], payload["bounds"])
        key = {k: record[k] for k in ("experiment", "variant", "method", "profile", "execution_id", "seed")}
        metrics.append({**key, **{k: v for k, v in result.items() if k != "bounds"}})
        plan_checks = []
        for bound in result["bounds"]:
            magnitudes = bound["daily_magnitudes"]
            plan_checks.append({**key, "nutrient": bound["nutrient"], "direction": bound["direction"], "target": bound["target"],
                           "mean_violation": bound["mean_violation"], "violating_days": sum(v > 0 for v in magnitudes),
                           "complete_days": sum(bound["complete_days"]), "max_violation": max(magnitudes),
                           "mean_daily_violation": statistics.mean(magnitudes),
                           "mean_daily_relative_violation_pct": 100 * statistics.mean(magnitudes) / bound["target"],
                           "max_relative_violation_pct": 100 * max(magnitudes) / bound["target"]})
        checks.extend(plan_checks)
        for direction in ("lower", "upper"):
            ordered = sorted((r for r in plan_checks if r["direction"] == direction),
                             key=lambda r: (-r["mean_daily_relative_violation_pct"], NUTRIENT_EN[r["nutrient"]]))
            ranked_rows.extend({**row, "rank": rank if row["mean_daily_relative_violation_pct"] > 0 else 0}
                               for rank, row in enumerate(ordered, 1))
    write_csv(out / "bundle-plan-metrics.csv", metrics)
    write_csv(out / "bundle-nutrient-checks.csv", checks)
    write_csv(out / "bundle-nutrient-rankings.csv", ranked_rows)
    write_csv(out / "feasibility-summary.csv", joint_conformity_summary(metrics))
    write_csv(out / "weight-nutrient-violations.csv", weight_nutrient_summary(checks))
    logging.info("Recalculated %d bundled plans using independently supplied maps", len(metrics))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, default=PROJECT_ROOT / "artifacts/results/retained-plans.json.gz")
    parser.add_argument("--selected-maps", type=Path, default=PROJECT_ROOT / "artifacts/reference/table-input-maps")
    parser.add_argument("--replication-maps", type=Path, default=PROJECT_ROOT / "maps")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", handlers=[
        logging.FileHandler(out / "assessment.log", encoding="utf-8"), logging.StreamHandler()])
    try:
        recalculate_bundle(args.bundle, args.selected_maps, args.replication_maps, out)
    except FileNotFoundError as error:
        parser.error(f"{error}. TBCA records are not distributed. Prepare the local inputs described in docs/data.md.")


if __name__ == "__main__":
    main()
