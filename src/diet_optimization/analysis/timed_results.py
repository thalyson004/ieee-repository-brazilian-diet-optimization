"""Recalculate the separate ten-second study and produce Table S6. No search."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import shutil
from collections import Counter
from pathlib import Path

import numpy as np

from diet_optimization.analysis.controlled_results import check_close
from diet_optimization.experiments.controlled_meals import (
    CONDITIONS, PROFILES, ROOT, bootstrap_mean, file_hash, prepare_problem, read_json, write_csv, write_json,
)
from diet_optimization.optimization.controlled_meals import MealProblem, initial_population
from diet_optimization.optimization.fitness_functions import criterion_penalty_for_nutritional_constraints
from diet_optimization.optimization.pipeline import build_context
from diet_optimization.optimization.utils import calculate_totals


METRICS = ["objective", "carbon_gco2eq_per_day", "unique_foods",
           "mean_normalized_nutrient_deviation", "daily_normalized_nutrient_deviation",
           "duration_seconds", "preparation_seconds", "assessment_seconds", "generations", "evaluations"]


def source_hash_matches(path: Path, expected: str) -> bool:
    """Allow only Git's LF/CRLF conversion, never changed source content."""
    content = path.read_bytes()
    lf = content.replace(b"\r\n", b"\n")
    return expected in {hashlib.sha256(value).hexdigest()
                        for value in [content, lf, lf.replace(b"\n", b"\r\n")]}


def recheck(record: dict, problem: MealProblem, context, *, nutrition_only=False) -> None:
    assessment = problem.assess(np.array(record["choices"]), record["condition"])
    if assessment["menu"] != record["menu"]:
        raise ValueError("Menu differs from selected whole-meal candidates")
    for key in ["objective", "carbon_gco2eq_per_day", "unique_foods",
                "mean_normalized_nutrient_deviation", "daily_normalized_nutrient_deviation"]:
        check_close(record[key], assessment[key], "Saved candidate assessment")
    minima = {r.name: r.limit for r in problem.rules if r.side == "lower"}
    maxima = {r.name: {"meta": r.normalizer, "tolerancia": r.limit / r.normalizer} for r in problem.rules if r.side == "upper"}
    totals, footprints = [], []
    for day in record["menu"].values():
        nutrients, carbon = calculate_totals([item for meal in day.values() for item in meal], context)
        totals.append(nutrients)
        footprints.append(carbon["carbon_footprint"])
    for saved, calculated in zip(record["daily_nutrients"], totals):
        for name in problem.names:
            check_close(saved[name], calculated.get(name, 0), "Food-quantity nutrient recalculation")
    mean = {name: sum(d.get(name, 0) for d in totals) / problem.days for name in problem.names}
    penalty = (criterion_penalty_for_nutritional_constraints(mean, minima, maxima) if record["condition"] == "mean"
               else sum(criterion_penalty_for_nutritional_constraints(d, minima, maxima) for d in totals) / problem.days)
    expected = penalty + sum(footprints) / problem.days / problem.carbon_reference
    check_close(expected, record["objective"], "Independent objective recalculation")
    if record["method"] == "MILP":
        expected = assessment["normalized_nutrient_deviation"] if nutrition_only else expected
        check_close(expected, record["solver_objective"], "MILP objective")
        if record["dual_bound"] is not None and record["dual_bound"] > expected + 1e-5:
            raise ValueError("Dual bound exceeds incumbent")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--prior", type=Path, required=True, help="Previous controlled-study run directory")
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run, prior, data_root, output = (p.resolve() for p in [args.run, args.prior, args.data_root, args.output])
    if output.exists():
        raise FileExistsError("Choose a fresh analysis output directory")
    manifest = read_json(run / "manifest.json")
    if manifest["status"] != "complete" or manifest["exact_solves"] != 7:
        raise ValueError("Incomplete bounded campaign")
    for source in [manifest, read_json(prior / "manifest.json")]:
        for path, expected in source["source_sha256"].items():
            if not source_hash_matches(ROOT / path, expected):
                raise ValueError(f"Experiment source changed: {path}")
    records = [read_json(p) for pattern in ["ga-*.json", "milp-*.json"] for p in sorted(run.glob(pattern))]
    ids = [(r["method"], r["profile"], r["condition"], r["run"]) for r in records]
    expected = {("GA", p, c, i) for p in PROFILES for c in CONDITIONS for i in range(1, 11)}
    expected |= {("MILP", p, c, 1) for p in PROFILES for c in CONDITIONS}
    if len(ids) != 66 or set(ids) != expected:
        raise ValueError("Missing, duplicate, or unexpected results")
    context = build_context({
        "tbca_map": str(data_root / "maps/derived/mapa-sustentavel-tbca.json"),
        "tbca_db": str(data_root / "maps/base/mapa-tbca-completo.json"),
        "footprint_map": str(data_root / "maps/base/mapa-sustentavel-pegadas.json"),
    })
    summaries, differences, diagnostic_rows, populations = [], [], [], []
    recalculated = 0
    regular_problem = None
    for profile_index, profile in enumerate(PROFILES):
        problem, metadata = prepare_problem(data_root, profile)
        if profile == "regular":
            regular_problem = problem
        for folder in [run, prior]:
            saved = next(m for m in read_json(folder / "input-summary.json") if m["profile"] == profile)
            if saved != metadata:
                raise ValueError("Candidate preparation differs between campaigns")
        for record in [r for r in records if r["profile"] == profile]:
            if record["method"] == "GA":
                seed = manifest["settings"]["seed_base"] + 10000 * profile_index + record["run"] - 1
                old = read_json(prior / f'ga-{profile}-{record["condition"]}-{record["run"]:02d}.json')
                expected_hash = hashlib.sha256(initial_population(problem, seed, 60).astype("<i8").tobytes()).hexdigest()
                if record["seed"] != seed or record["initial_population_sha256"] != old["initial_population_sha256"] or expected_hash != record["initial_population_sha256"]:
                    raise ValueError("Initialization no longer matches earlier control")
                populations.append((profile, seed, expected_hash))
                if record["stop_reason"] != "time_limit" or record["duration_seconds"] < 10:
                    raise ValueError("GA stopped before the search deadline")
                if record["generations"] <= 120 or record["evaluations"] != 60 * record["generations"]:
                    raise ValueError("Generation stopping was not disabled or evaluation count differs")
                history = record["history"]
                if any(a["objective"] + 1e-8 < b["objective"] for a, b in zip(history, history[1:])):
                    raise ValueError("Elitist best objective increased")
            if record["time_limit_seconds"] != 10:
                raise ValueError("Non-equivalent search limit")
            if "menu" in record:
                recheck(record, problem, context)
                recalculated += 1
        for condition in CONDITIONS:
            ga = [r for r in records if (r["profile"], r["condition"], r["method"]) == (profile, condition, "GA")]
            ref = next(r for r in records if (r["profile"], r["condition"], r["method"]) == (profile, condition, "MILP"))
            for method, group in [("GA", ga), ("MILP", [ref])]:
                rng = np.random.default_rng(manifest["settings"]["bootstrap_seed"])
                row = {"collection": manifest["settings"]["study"], "profile": profile, "condition": condition,
                       "method": method, "runs": len(group), "search_limit_seconds": 10,
                       "milp_status": ref["status"], "milp_dual_bound": ref["dual_bound"],
                       "milp_relative_gap": ref["relative_gap"], "milp_incumbent": ref.get("objective"),
                       "returned_menus": sum("menu" in r for r in group)}
                for metric in METRICS:
                    values = [r[metric] for r in group if metric in r]
                    if values:
                        row.update({f"{metric}_{k}": v for k, v in bootstrap_mean(values, rng, 2000).items()})
                summaries.append(row)
            rng = np.random.default_rng(manifest["settings"]["bootstrap_seed"])
            if "objective" in ref:
                for metric in ["objective", "unique_foods", "carbon_gco2eq_per_day", "daily_normalized_nutrient_deviation"]:
                    differences.append({"profile": profile, "condition": condition, "contrast": "GA-minus-returned-MILP",
                                        "metric": metric, **bootstrap_mean([r[metric] - ref[metric] for r in ga], rng, 2000)})
    if len(Counter(populations)) != 30 or set(Counter(populations).values()) != {2}:
        raise ValueError("Unpaired mean/daily initial populations")
    diagnostic = read_json(run / "regular-one-day-diagnosis.json")
    one = MealProblem(regular_problem.slots, regular_problem.pools, regular_problem.rules,
                      days=1, carbon_reference=regular_problem.carbon_reference)
    if diagnostic["time_limit_seconds"] != 60:
        raise ValueError("Unexpected diagnostic search time")
    if "menu" in diagnostic:
        recheck(diagnostic, one, context, nutrition_only=True)
        recalculated += 1
        values = diagnostic["daily_nutrients"][0]
        for rule, deviation in zip(one.rules, diagnostic["bound_deviations"]):
            relative = deviation["mean_relative_violation"]
            diagnostic_rows.append({"nutrient": rule.name, "side": rule.side, "bound": rule.limit,
                                    "recorded_intake": values[rule.name], "normalizer": rule.normalizer,
                                    "absolute_violation": relative * rule.normalizer,
                                    "normalized_violation": relative})
    # Identify the best actual saved day, not only the average over a five-day plan.
    witnesses = []
    prior_records = [read_json(p) for pattern in ["ga-regular-*.json", "milp-regular-*.json"] for p in prior.glob(pattern)]
    prior_records += [r for r in read_json(prior / "feasibility-diagnostics.json") if r["profile"] == "regular"]
    for collection, group in [("prior-control", prior_records), ("10s-control", [r for r in records if r["profile"] == "regular"]), ("one-day-diagnosis", [diagnostic])]:
        for index, record in enumerate(group):
            if "daily_nutrients" not in record:
                continue
            for day, nutrients in enumerate(record["daily_nutrients"]):
                loss = float(one.deviations(np.array([nutrients.get(k, 0) for k in one.names])).sum())
                witnesses.append({"collection": collection, "method": record["method"], "condition": record["condition"],
                                  "analysis": record.get("analysis", "comparison"), "run": record.get("run"),
                                  "seed": record.get("seed"), "day": day + 1, "normalized_nutrient_deviation": loss})
    best = min(witnesses, key=lambda r: r["normalized_nutrient_deviation"])
    lower = diagnostic["dual_bound"]
    if lower is not None and lower > best["normalized_nutrient_deviation"] + 1e-5:
        raise ValueError("Diagnostic lower bound exceeds a retained daily witness")
    output.mkdir(parents=True)
    write_csv(output / "table-s6-equal-time-comparison.csv", summaries)
    write_csv(output / "ga-milp-differences.csv", differences)
    if diagnostic_rows:
        write_csv(output / "regular-one-day-nutrient-violations.csv", diagnostic_rows)
    write_csv(output / "regular-saved-day-comparison.csv", witnesses)
    write_json(output / "regular-diagnosis-summary.json", {
        "solver_status": diagnostic["status"], "one_day_incumbent": diagnostic.get("solver_objective"),
        "one_day_dual_bound": lower, "one_day_relative_gap": diagnostic["relative_gap"],
        "best_saved_day": best, "strict_daily_infeasibility_previously_certified": True,
        "scope": "unchanged fixed regular-profile meals and recorded coefficients"})
    with gzip.open(output / "retained-timed-plans.json.gz", "wt", encoding="utf-8") as stream:
        json.dump({"records": records, "regular_one_day_diagnosis": diagnostic,
                   "description": "Selected meals and aggregate outcomes, no food-composition records"}, stream, ensure_ascii=False, allow_nan=False)
    for name in ["run-results.csv", "summary.csv", "paired-differences.csv", "nutrient-deviations.csv",
                 "input-summary.json", "manifest.json", "regular-one-day-diagnosis.json"]:
        shutil.copyfile(run / name, output / name)
    log = ROOT / "logs" / run.name / "progress.jsonl"
    shutil.copyfile(log, output / "execution-progress.jsonl")
    verification = {"ga_runs": 60, "milp_references": 6, "regular_diagnostic_calls": 1,
                    "paired_populations": 30, "initial_populations_match_prior_campaign": True,
                    "source_and_input_hashes_match": True, "independently_recalculated_menus": recalculated,
                    "ga_search_seconds_min": min(r["duration_seconds"] for r in records if r["method"] == "GA"),
                    "ga_search_seconds_max": max(r["duration_seconds"] for r in records if r["method"] == "GA"),
                    "composition_records_exported": False}
    write_json(output / "verification.json", verification)
    print(json.dumps({"verification": verification, "best_regular_day": best}, ensure_ascii=True))


if __name__ == "__main__":
    main()
