"""Verify saved controlled runs and export compact supplementary tables.

No optimizer is run here. Recalculation requires the same local TBCA inputs.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import math
import shutil
from collections import Counter
from pathlib import Path

import numpy as np

from diet_optimization.experiments.controlled_meals import (
    CONDITIONS, PROFILES, ROOT, bootstrap_mean, file_hash, prepare_problem,
    read_json, write_csv, write_json,
)
from diet_optimization.optimization.fitness_functions import criterion_penalty_for_nutritional_constraints
from diet_optimization.optimization.pipeline import build_context
from diet_optimization.optimization.utils import calculate_totals


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def check_close(a: float, b: float, message: str) -> None:
    if not math.isclose(a, b, rel_tol=1e-8, abs_tol=1e-7):
        raise ValueError(f"{message}: {a} != {b}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--refresh", action="store_true", help="Refresh this analysis only, after verifying the same immutable run manifest")
    args = parser.parse_args()
    run, data_root, output = args.run.resolve(), args.data_root.resolve(), args.output.resolve()
    manifest = read_json(run / "manifest.json")
    if output.exists() and (not args.refresh or not (output / "manifest.json").is_file() or read_json(output / "manifest.json") != manifest):
        raise FileExistsError("Choose a fresh analysis directory, or explicitly refresh an analysis of the same run")
    if manifest["status"] != "complete":
        raise ValueError("The experiment is not complete")
    for relative, expected in manifest["source_sha256"].items():
        if file_hash(ROOT / relative) != expected:
            raise ValueError(f"Experiment source changed after execution: {relative}")
    records = [read_json(path) for pattern in ["ga-*.json", "milp-*.json"] for path in sorted(run.glob(pattern))]
    identifiers = [(r["method"], r["profile"], r["condition"], r["run"]) for r in records]
    expected = {("GA", p, c, i) for p in PROFILES for c in CONDITIONS for i in range(1, 11)}
    expected |= {("MILP", p, c, 1) for p in PROFILES for c in CONDITIONS}
    if len(identifiers) != 66 or len(set(identifiers)) != 66 or set(identifiers) != expected:
        raise ValueError("Missing, duplicate, or unexpected experiment records")
    context = build_context({
        "tbca_map": str(data_root / "maps/derived/mapa-sustentavel-tbca.json"),
        "tbca_db": str(data_root / "maps/base/mapa-tbca-completo.json"),
        "footprint_map": str(data_root / "maps/base/mapa-sustentavel-pegadas.json"),
    })
    summaries, envelopes, evidence, paired_populations = [], [], [], []
    diagnostics = read_json(run / "feasibility-diagnostics.json")
    for profile_index, profile in enumerate(PROFILES):
        problem, metadata = prepare_problem(data_root, profile)
        saved = next(m for m in read_json(run / "input-summary.json") if m["profile"] == profile)
        if metadata != saved:
            raise ValueError("Input preparation changed after execution")
        minima = {r.name: r.limit for r in problem.rules if r.side == "lower"}
        maxima = {r.name: {"meta": r.normalizer, "tolerancia": r.limit / r.normalizer} for r in problem.rules if r.side == "upper"}
        for j, name in enumerate(problem.names):
            low = sum(float(problem.nutrients[offset:offset + size, j].min()) for offset, size in zip(problem.offsets, problem.sizes))
            high = sum(float(problem.nutrients[offset:offset + size, j].max()) for offset, size in zip(problem.offsets, problem.sizes))
            envelopes.append({"profile": profile, "nutrient": name, "structural_minimum_per_day": low,
                              "structural_maximum_per_day": high, "minimum_target": minima.get(name),
                              "maximum_target": maxima[name]["meta"] * maxima[name]["tolerancia"] if name in maxima else None,
                              "lower_exceeds_structural_maximum": name in minima and minima[name] > high + 1e-8,
                              "upper_below_structural_minimum": name in maxima and maxima[name]["meta"] * maxima[name]["tolerancia"] < low - 1e-8,
                              "interpretation": "separate extrema by nutrient, not a jointly attainable diet"})
        for record in [r for r in records if r["profile"] == profile]:
            if record["method"] == "GA":
                expected_seed = manifest["settings"]["seed_base"] + 10000 * profile_index + record["run"] - 1
                if record["seed"] != expected_seed:
                    raise ValueError("Unexpected seed")
                paired_populations.append((profile, record["seed"], record["initial_population_sha256"]))
            if "menu" not in record:
                continue
            choices = np.array(record["choices"])
            assessment = problem.assess(choices, record["condition"])
            for field in ["objective", "carbon_gco2eq_per_day", "unique_foods", "mean_normalized_nutrient_deviation", "daily_normalized_nutrient_deviation"]:
                check_close(assessment[field], record[field], "Saved assessment")
            if assessment["menu"] != record["menu"]:
                raise ValueError("Menu differs from the declared candidate choices")
            totals, carbon = [], []
            for day in record["menu"].values():
                nutrients, footprints = calculate_totals([item for meal in day.values() for item in meal], context)
                totals.append(nutrients)
                carbon.append(footprints["carbon_footprint"])
            mean = {name: sum(d.get(name, 0) for d in totals) / problem.days for name in problem.names}
            nutrition = (criterion_penalty_for_nutritional_constraints(mean, minima, maxima) if record["condition"] == "mean"
                         else sum(criterion_penalty_for_nutritional_constraints(d, minima, maxima) for d in totals) / problem.days)
            independently_calculated = nutrition + sum(carbon) / problem.days / problem.carbon_reference
            check_close(independently_calculated, record["objective"], "Independent food-quantity recalculation")
        for condition in CONDITIONS:
            ga = [r for r in records if (r["profile"], r["condition"], r["method"]) == (profile, condition, "GA")]
            reference = next(r for r in records if (r["profile"], r["condition"], r["method"]) == (profile, condition, "MILP"))
            available = [r["objective"] for r in ga + [reference] if "objective" in r]
            lower = reference["dual_bound"]
            best_known = min(available)
            if lower is not None and lower > best_known + 1e-5:
                raise ValueError("A solver lower bound exceeds a valid menu objective")
            for method, group in [("GA", ga), ("MILP", [reference])]:
                rng = np.random.default_rng(manifest["settings"]["bootstrap_seed"])
                row = {"profile": profile, "condition": condition, "method": method, "runs": len(group),
                       "reference_status": reference["status"], "reference_lower_bound": lower,
                       "reference_incumbent": reference.get("objective"), "best_known_objective": best_known,
                       "mean_conforming_runs": sum(r.get("mean_all_bounds_satisfied", False) for r in group),
                       "all_days_conforming_runs": sum(r.get("all_days_all_bounds_satisfied", False) for r in group),
                       "conformity_basis": "recorded coefficients; missing fields contribute zero"}
                for metric in ["objective", "carbon_gco2eq_per_day", "unique_foods", "mean_normalized_nutrient_deviation", "daily_normalized_nutrient_deviation"]:
                    values = [r[metric] for r in group if metric in r]
                    if values:
                        row.update({f"{metric}_{k}": v for k, v in bootstrap_mean(values, rng, 2000).items()})
                summaries.append(row)
        witnesses = [r for r in records if r["profile"] == profile and r.get("mean_all_bounds_satisfied")]
        daily_witnesses = [r for r in records if r["profile"] == profile and r.get("all_days_all_bounds_satisfied")]
        stage = [r for r in diagnostics if r["profile"] == profile]
        daily_strict = next(r for r in stage if r["analysis"] == "strict-daily-integer")
        mean_strict = next(r for r in stage if r["analysis"] == "strict-mean-integer")
        minimum = next((r for r in stage if r["analysis"] == "daily-minimum-normalized-nutrient-deviation"), None)
        mean_feasible = bool(witnesses or mean_strict.get("mean_all_bounds_satisfied"))
        daily_feasible = bool(daily_witnesses or daily_strict.get("all_days_all_bounds_satisfied"))
        daily_deviations = [r["daily_normalized_nutrient_deviation"] for r in records + stage if r["profile"] == profile and "daily_normalized_nutrient_deviation" in r]
        evidence.append({"profile": profile,
                         "mean_integer_feasibility": "feasible" if mean_feasible else "infeasible" if "infeasible" in mean_strict["status"] else "unresolved",
                         "daily_integer_feasibility": "feasible" if daily_feasible else "infeasible" if "infeasible" in daily_strict["status"] else "unresolved",
                         "controlled_mean_conforming_outputs": len(witnesses),
                         "controlled_all_days_conforming_outputs": len(daily_witnesses),
                         "strict_mean_solver_status": mean_strict["status"],
                         "strict_daily_status": daily_strict["status"],
                         "minimum_daily_deviation_incumbent": minimum.get("solver_objective") if minimum else 0,
                         "best_known_daily_deviation": min(daily_deviations),
                         "minimum_daily_deviation_lower_bound": minimum.get("dual_bound") if minimum else 0,
                         "positive_minimum_certified": bool(minimum and minimum.get("dual_bound") is not None and minimum["dual_bound"] > 1e-8)})
    paired_counts = Counter(paired_populations)
    if len(paired_counts) != 30 or set(paired_counts.values()) != {2}:
        raise ValueError("Initial populations are not paired across conditions")
    output.mkdir(parents=True, exist_ok=args.refresh)
    write_csv(output / "table-s4-controlled-comparison.csv", summaries)
    write_csv(output / "table-s5-feasibility-diagnostics.csv", evidence)
    with gzip.open(output / "retained-controlled-plans.json.gz", "wt", encoding="utf-8") as stream:
        json.dump({"records": records, "description": "Whole-meal selections and aggregate outcomes; no food-composition database"}, stream, ensure_ascii=False, allow_nan=False)
    write_csv(output / "nutrient-attainability.csv", envelopes)
    for filename in ["run-results.csv", "summary.csv", "paired-differences.csv", "nutrient-deviations.csv", "input-summary.json", "manifest.json", "feasibility-diagnostics.json"]:
        shutil.copyfile(run / filename, output / filename)
    prior = read_csv(ROOT / "artifacts/results/plan-metrics.csv")
    intervals = []
    rng = np.random.default_rng(20261205)
    for profile in ["Regular", "Vegetarian", "Vegan"]:
        for method in ["GA-Food", "GA-Meal"]:
            group = [r for r in prior if (r["collection"], r["method"], r["profile"]) == ("replication", method, profile)]
            if len(group) != 10:
                raise ValueError("Unexpected size of the original repeated-run collection")
            for metric in ["carbon", "energy", "diversity"]:
                intervals.append({"collection": "replication", "profile": profile, "method": method, "metric": metric,
                                  **bootstrap_mean([float(r[metric]) for r in group], rng, 2000)})
    write_csv(output / "repeated-run-confidence-intervals.csv", intervals)
    write_json(output / "verification.json", {"ga_runs": 60, "milp_references": 6, "paired_initial_populations": 30,
                                               "independently_recalculated_saved_menus": sum("menu" in r for r in records),
                                               "input_hashes_and_source_hashes_match": True,
                                               "original_repeated_runs_reused": 60,
                                               "coefficient_records_exported": False})
    print(json.dumps({"verified_runs": len(records), "feasibility": evidence}, ensure_ascii=True))


if __name__ == "__main__":
    main()
