"""Compare three strict LP-Food solutions before and after serialization."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

from diet_optimization.experiments.controlled_meals import ROOT, PROFILES, read_json, write_csv, write_json
from diet_optimization.experiments.profile_integrity import load_exclusions, prepare_profile_diets
from diet_optimization.optimization.linear_optimizer import _compute_food_vectors, _build_nutrient_constraints, food_names_in_diets
from diet_optimization.optimization.nutritional_targets import load_protocol
from diet_optimization.optimization.pipeline import build_context


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("Choose a fresh output directory")
    args.output.mkdir(parents=True)
    logs = ROOT / "logs" / args.output.name
    logs.mkdir(parents=True, exist_ok=False)
    data_root = args.data_root.resolve()
    context = build_context({"tbca_map": str(data_root / "maps/derived/mapa-sustentavel-tbca.json"),
                             "tbca_db": str(data_root / "maps/base/mapa-tbca-completo.json"),
                             "footprint_map": str(data_root / "maps/base/mapa-sustentavel-pegadas.json")})
    if not context.tbca_database or not context.tbca_map:
        raise FileNotFoundError("Supply the local TBCA inputs")
    targets = load_protocol(ROOT / "configs/study-nutrition-protocol.json")
    minima, maxima = targets["minimum_goals"], targets["maximum_goals"]
    exclusions = load_exclusions(ROOT / "configs/profile-exclusions.json")
    with gzip.open(ROOT / "artifacts/results/retained-plans.json.gz", "rt", encoding="utf-8") as stream:
        saved = json.load(stream)["records"]
    results, bounds = [], []
    for profile in PROFILES:
        diets, _ = prepare_profile_diets(read_json(data_root / "diets-base" / f"dietas-{profile}.json"), profile, exclusions[profile])
        foods, footprints, nutrients = _compute_food_vectors(context.tbca_map, context.tbca_database,
                                                           context.footprint_map, food_names_in_diets(diets), minima, maxima)
        matrix, upper = _build_nutrient_constraints(nutrients, len(foods), minimum_goals=minima, maximum_goals=maxima)
        started = time.perf_counter()
        solved = linprog(footprints["carbon_footprint"], A_ub=matrix, b_ub=upper,
                         bounds=[(0, None)] * len(foods), method="highs", options={"time_limit": 60})
        result = {"profile": profile, "status_code": int(solved.status), "message": str(solved.message),
                  "duration_seconds": time.perf_counter() - started, "solver_calls": 1}
        if solved.x is not None:
            raw = solved.x
            exported = np.array([round(float(x), 1) if x >= 1 else 0 for x in raw])
            raw_violations, exported_violations = [], []
            for side, rules in [("lower", minima), ("upper", maxima)]:
                for name, rule in rules.items():
                    target = rule if side == "lower" else rule["meta"] * rule.get("tolerancia", 1)
                    before = float(nutrients[name] @ raw)
                    after = float(nutrients[name] @ exported)
                    sign = -1 if side == "lower" else 1
                    before_violation = max(0.0, sign * (before - target))
                    after_violation = max(0.0, sign * (after - target))
                    raw_violations.append(before_violation / target)
                    exported_violations.append(after_violation / target)
                    bounds.append({"profile": profile, "nutrient": name, "side": side, "target": target,
                                   "raw_daily_intake": before, "exported_daily_intake": after,
                                   "raw_relative_violation_pct": before_violation / target * 100,
                                   "exported_relative_violation_pct": after_violation / target * 100})
            english = {"regular": "Regular", "vegetariana": "Vegetarian", "vegana": "Vegan"}[profile]
            reference = next(r for r in saved if (r["experiment"], r["method"], r["profile"]) == ("replication", "LP-Food", english))
            reference_foods = {item["alimento"]: float(str(item["quantidade"]).replace(",", "."))
                               for items in reference["plan"]["1"].values() for item in items}
            current_foods = {name: float(amount) for name, amount in zip(foods, exported) if amount > 0}
            result.update(raw_conforming=max(raw_violations) <= 1e-8,
                          exported_conforming=max(exported_violations) <= 1e-8,
                          raw_maximum_relative_violation_pct=max(raw_violations) * 100,
                          exported_maximum_relative_violation_pct=max(exported_violations) * 100,
                          raw_carbon_gco2eq_per_day=float(footprints["carbon_footprint"] @ raw),
                          exported_carbon_gco2eq_per_day=float(footprints["carbon_footprint"] @ exported),
                          exported_quantities_match_retained_basket=current_foods == reference_foods)
        results.append(result)
        write_json(args.output / "summary.json", results)
        with (logs / "progress.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")
    write_csv(args.output / "food-basket-rounding.csv", bounds)
    write_json(args.output / "completion.json", {"status": "complete", "solver_calls": 3, "coefficient_records_exported": False})
    print(json.dumps(results, ensure_ascii=True))


if __name__ == "__main__":
    main()
