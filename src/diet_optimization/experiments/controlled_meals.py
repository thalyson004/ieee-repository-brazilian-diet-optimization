"""Run the bounded mean-versus-daily whole-meal comparison.

Example: python -m diet_optimization.experiments.controlled_meals
    --data-root ../disponibilization --output results/controlled-meals-20261210
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import platform
import sys
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy

from diet_optimization.experiments.profile_integrity import load_exclusions, prepare_profile_diets
from diet_optimization.optimization.controlled_meals import (
    MealProblem, bound_rules, controlled_settings, genetic_search, meal_key, solve_linear,
)
from diet_optimization.optimization.hyperparameters import MEAL_ORDER, OPTIONAL_EMPTY_MEAL_TYPES
from diet_optimization.optimization.nutritional_targets import load_protocol
from diet_optimization.optimization.pipeline import build_context, build_meal_and_food_pools


ROOT = Path(__file__).resolve().parents[3]
PROFILES = ["regular", "vegetariana", "vegana"]
CONDITIONS = ["mean", "daily"]
SUMMARY_METRICS = [
    "objective", "carbon_gco2eq_per_day", "unique_foods",
    "mean_normalized_nutrient_deviation", "daily_normalized_nutrient_deviation",
    "mean_bounds_satisfied", "daily_bounds_satisfied", "days_all_bounds_satisfied",
    "maximum_relative_daily_violation", "duration_seconds",
]


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, content) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def write_csv(path: Path, records: list[dict]) -> None:
    if not records:
        raise ValueError("No records to export")
    fields = list(dict.fromkeys(k for record in records for k in record))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare_problem(data_root: Path, profile: str, settings_root: Path = ROOT) -> tuple[MealProblem, dict]:
    sources = {
        "diets": data_root / "diets-base" / f"dietas-{profile}.json",
        "tbca_map": data_root / "maps/derived/mapa-sustentavel-tbca.json",
        "tbca_db": data_root / "maps/base/mapa-tbca-completo.json",
        "footprint_map": data_root / "maps/base/mapa-sustentavel-pegadas.json",
    }
    for path in sources.values():
        if not path.is_file():
            raise FileNotFoundError(f"Required local input is unavailable: {path.name}. Supply independently obtained TBCA records.")
    context = build_context({k: str(sources[k]) for k in ["tbca_map", "tbca_db", "footprint_map"]})
    if not context.tbca_database or not context.tbca_map or not context.footprint_map:
        raise ValueError("Empty local composition or footprint input")
    exclusions = load_exclusions(settings_root / "configs/profile-exclusions.json")
    original = read_json(sources["diets"])
    prepared, removals = prepare_profile_diets(original, profile, exclusions[profile])
    pools_by_name, _, bases = build_meal_and_food_pools(prepared, context)
    pools, keys = [], []
    for slot in MEAL_ORDER:
        unique = {}
        for meal in pools_by_name[slot]:
            if not meal["itens"] and slot not in OPTIONAL_EMPTY_MEAL_TYPES:
                raise ValueError("Empty required meal")
            unique.setdefault(meal_key(meal), meal)
        if not unique:
            raise ValueError(f"No candidates for required slot: {slot}")
        pools.append(list(unique.values()))
        keys.append({key: i for i, key in enumerate(unique)})
    base_choices = []
    for base in bases:
        try:
            choices = [keys[j % len(MEAL_ORDER)][meal_key(meal)] for j, meal in enumerate(base)]
        except KeyError:
            continue
        base_choices.append(choices)
    targets = load_protocol(settings_root / "configs/study-nutrition-protocol.json")
    problem = MealProblem(MEAL_ORDER.copy(), pools, bound_rules(targets["minimum_goals"], targets["maximum_goals"]), base_choices=base_choices)
    foods = sorted({item["alimento"] for pool in pools for meal in pool for item in meal["itens"]})
    missing, recorded_zero = Counter(), Counter()
    unmatched = []
    for food in foods:
        code = context.tbca_map.get(food)
        record = context.tbca_database.get(code, {}).get("nutrientes", {})
        if not record:
            unmatched.append(food)
        for name in problem.names:
            if name not in record:
                missing[name] += 1
            elif float(record[name]) == 0:
                recorded_zero[name] += 1
    metadata = {
        "profile": profile, "base_plans": len(original), "seedable_base_plans": len(base_choices),
        "excluded_occurrences": len(removals), "excluded_food_names": sorted({r["food_name"] for r in removals}),
        "candidates_by_slot": dict(zip(MEAL_ORDER, problem.sizes.tolist())), "unique_food_names": len(foods),
        "unmatched_food_names": unmatched,
        "missing_field_counts": {k: missing[k] for k in problem.names},
        "recorded_zero_counts": {k: recorded_zero[k] for k in problem.names},
        "nutrient_bounds": [asdict(r) for r in problem.rules],
        "source_hashes": {k: file_hash(path) for k, path in sources.items()},
        "conformity_interpretation": "calculated using recorded coefficients; missing fields contribute zero; recorded zeros are not evidence of complete composition coverage",
        "niacin_units": "recorded mg, not verified niacin equivalents",
    }
    return problem, metadata


def bootstrap_mean(values: list[float], rng: np.random.Generator, resamples: int) -> dict:
    array = np.asarray(values, dtype=float)
    if len(array) < 2:
        return {"n": len(array), "mean": float(array.mean()), "sd": None, "ci_lower": None, "ci_upper": None}
    estimates = array[rng.integers(0, len(array), size=(resamples, len(array)))].mean(axis=1)
    lower, upper = np.quantile(estimates, [0.025, 0.975])
    return {"n": len(array), "mean": float(array.mean()), "sd": float(array.std(ddof=1)), "ci_lower": float(lower), "ci_upper": float(upper)}


def summarize(output: Path, results: list[dict], settings: dict) -> None:
    rng = np.random.default_rng(settings["bootstrap_seed"])
    summaries, paired, rows, deviations = [], [], [], []
    for result in results:
        row = {k: result.get(k) for k in ["profile", "method", "condition", "run", "seed", "status", "stop_reason", "generations", "evaluations", "initial_population_sha256", "dual_bound", "relative_gap", "solver_objective", "mean_all_bounds_satisfied", "all_days_all_bounds_satisfied"] + SUMMARY_METRICS}
        rows.append(row)
        for deviation in result.get("bound_deviations", []):
            deviations.append({**{k: result.get(k) for k in ["profile", "method", "condition", "run", "seed"]}, **deviation})
    for profile in PROFILES:
        for condition in CONDITIONS:
            for method in ["GA", "MILP"]:
                selected = [r for r in results if r["profile"] == profile and r["condition"] == condition and r["method"] == method]
                for metric in SUMMARY_METRICS:
                    values = [r[metric] for r in selected if metric in r]
                    if values:
                        summaries.append({"profile": profile, "condition": condition, "method": method, "metric": metric,
                                          **bootstrap_mean(values, rng, settings["bootstrap_resamples"])})
        mean = {r["seed"]: r for r in results if r["profile"] == profile and r["condition"] == "mean" and r["method"] == "GA"}
        daily = {r["seed"]: r for r in results if r["profile"] == profile and r["condition"] == "daily" and r["method"] == "GA"}
        if set(mean) != set(daily):
            raise ValueError("Incomplete paired seeds")
        for seed in mean:
            if mean[seed]["initial_population_sha256"] != daily[seed]["initial_population_sha256"]:
                raise ValueError("Paired conditions did not start with identical populations")
        for metric in SUMMARY_METRICS:
            if metric == "objective":
                continue  # Different temporal aggregation means different objectives.
            differences = [daily[seed][metric] - mean[seed][metric] for seed in sorted(mean)]
            paired.append({"profile": profile, "contrast": "daily-minus-mean", "metric": metric,
                           **bootstrap_mean(differences, rng, settings["bootstrap_resamples"])})
    write_csv(output / "run-results.csv", rows)
    write_csv(output / "summary.csv", summaries)
    write_csv(output / "paired-differences.csv", paired)
    write_csv(output / "nutrient-deviations.csv", deviations)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = read_json(ROOT / "configs/controlled-meals.json")
    if settings["profiles"] != PROFILES or settings["conditions"] != CONDITIONS:
        raise ValueError("Unexpected experimental cells")
    if args.output.exists():
        raise FileExistsError("Choose a new output directory. Existing runs are not overwritten or restarted.")
    output = args.output.resolve()
    output.mkdir(parents=True)
    logs = ROOT / "logs" / output.name
    logs.mkdir(parents=True, exist_ok=False)
    progress = logs / "progress.jsonl"

    def event(kind: str, **values) -> None:
        record = {"event": kind, "utc": datetime.now(timezone.utc).isoformat(), **values}
        with progress.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        print(json.dumps(record, ensure_ascii=True), flush=True)

    from scipy.optimize._highspy._core import _Highs
    operator_settings = asdict(controlled_settings())
    for key in ["nutritional_minimum_goals", "nutritional_maximum_goals", "nutrition_protocol_id", "secondary_nutrition_targets", "descriptive_nutrition_targets"]:
        operator_settings.pop(key)
    manifest = {
        "settings": settings, "ga_operator_settings": operator_settings,
        "python": sys.version, "numpy": np.__version__, "scipy": scipy.__version__, "highs": _Highs().version(),
        "platform": platform.platform(), "started_utc": datetime.now(timezone.utc).isoformat(),
        "source_sha256": {str(p.relative_to(ROOT)): file_hash(p) for p in [
            Path(__file__), ROOT / "src/diet_optimization/optimization/controlled_meals.py",
            ROOT / "configs/controlled-meals.json", ROOT / "configs/study-nutrition-protocol.json",
            ROOT / "configs/profile-exclusions.json",
        ]},
        "status": "running",
    }
    write_json(output / "manifest.json", manifest)
    results, diagnostics, inputs = [], [], []
    exact_solves = 0
    try:
        for profile_index, profile in enumerate(PROFILES):
            problem, metadata = prepare_problem(args.data_root.resolve(), profile)
            inputs.append(metadata)
            write_json(output / "input-summary.json", inputs)
            event("inputs_prepared", profile=profile, candidates=sum(problem.sizes.tolist()), bounds=len(problem.rules))
            strict_infeasible = None
            strict_daily = None
            for condition, relaxation in [("mean", True), ("mean", False), ("daily", False)]:
                name = f"strict-{condition}-{'continuous' if relaxation else 'integer'}"
                if strict_infeasible:
                    diagnostic = {"profile": profile, "analysis": name, "status": "infeasible_by_relaxation",
                                  "reason": f"The feasible set is a subset of {strict_infeasible}, certified infeasible."}
                else:
                    event("solver_started", profile=profile, analysis=name)
                    exact_solves += 1
                    diagnostic = solve_linear(problem, condition, strict=True, relaxation=relaxation, time_limit=settings["solver_time_limit_seconds"])
                    diagnostic.update(profile=profile, analysis=name)
                    if diagnostic["status"] == "infeasible":
                        strict_infeasible = name
                    if name == "strict-daily-integer":
                        strict_daily = diagnostic
                    event("solver_finished", profile=profile, analysis=name, status=diagnostic["status"])
                diagnostics.append(diagnostic)
                write_json(output / "feasibility-diagnostics.json", diagnostics)
            if strict_daily is None or strict_daily["status"] != "optimal":
                name = "daily-minimum-normalized-nutrient-deviation"
                event("solver_started", profile=profile, analysis=name)
                exact_solves += 1
                diagnostic = solve_linear(problem, "daily", nutrition_only=True, time_limit=settings["solver_time_limit_seconds"])
                diagnostic.update(profile=profile, analysis=name)
                diagnostics.append(diagnostic)
                write_json(output / "feasibility-diagnostics.json", diagnostics)
                event("solver_finished", profile=profile, analysis=name, status=diagnostic["status"], dual_bound=diagnostic["dual_bound"])
            for condition in CONDITIONS:
                event("solver_started", profile=profile, analysis=f"controlled-{condition}")
                exact_solves += 1
                if exact_solves > settings["maximum_exact_solves"]:
                    raise RuntimeError("Exact-solve limit exceeded")
                reference = solve_linear(problem, condition, time_limit=settings["solver_time_limit_seconds"])
                reference.update(profile=profile, run=1, seed=None)
                results.append(reference)
                write_json(output / f"milp-{profile}-{condition}.json", reference)
                event("solver_finished", profile=profile, analysis=f"controlled-{condition}", status=reference["status"], objective=reference.get("objective"), dual_bound=reference["dual_bound"])
                for run in range(settings["runs_per_profile_condition"]):
                    seed = settings["seed_base"] + profile_index * 10000 + run
                    event("ga_started", profile=profile, condition=condition, run=run + 1, seed=seed)
                    result = genetic_search(problem, condition, seed, time_limit=settings["ga_time_limit_seconds"])
                    result.update(profile=profile, run=run + 1)
                    results.append(result)
                    write_json(output / f"ga-{profile}-{condition}-{run + 1:02d}.json", result)
                    event("ga_finished", profile=profile, condition=condition, run=run + 1,
                          objective=result["objective"], duration_seconds=result["duration_seconds"], stop_reason=result["stop_reason"])
        expected = len(PROFILES) * len(CONDITIONS) * settings["runs_per_profile_condition"]
        if sum(r["method"] == "GA" for r in results) != expected:
            raise RuntimeError("GA campaign incomplete")
        if sum(r["method"] == "MILP" for r in results) != 6:
            raise RuntimeError("MILP reference collection incomplete")
        summarize(output, results, settings)
        manifest.update(status="complete", finished_utc=datetime.now(timezone.utc).isoformat(), ga_runs=expected,
                        milp_references=6, exact_solves=exact_solves)
        write_json(output / "manifest.json", manifest)
        event("completed", ga_runs=expected, milp_references=6, exact_solves=exact_solves)
    except BaseException as error:
        manifest.update(status="failed", error_type=type(error).__name__, error=str(error), exact_solves=exact_solves)
        write_json(output / "manifest.json", manifest)
        event("failed", error_type=type(error).__name__, error=str(error))
        raise


if __name__ == "__main__":
    main()
