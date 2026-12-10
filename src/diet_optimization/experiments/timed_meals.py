"""Run the separate ten-second comparison and one regular one-day diagnosis.

python -m diet_optimization.experiments.timed_meals --data-root ../disponibilization
    --output results/controlled-meals-10s-20261210
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import scipy

from diet_optimization.experiments.controlled_meals import (
    CONDITIONS, PROFILES, ROOT, file_hash, prepare_problem, read_json, summarize, write_json,
)
from diet_optimization.optimization.controlled_meals import MealProblem, controlled_settings
from diet_optimization.optimization.timed_meals import genetic_search, integer_search


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    settings = read_json(ROOT / "configs/controlled-meals-10s.json")
    if settings["profiles"] != PROFILES or settings["conditions"] != CONDITIONS:
        raise ValueError("Unexpected experimental cells")
    if settings["ga_time_limit_seconds"] != settings["solver_time_limit_seconds"]:
        raise ValueError("GA and MILP must have the same search limit")
    output = args.output.resolve()
    logs = ROOT / "logs" / output.name
    if output.exists() or logs.exists():
        raise FileExistsError("Choose new result and log directories; no restart or overwrite")
    output.mkdir(parents=True)
    logs.mkdir(parents=True)

    def event(kind: str, **values) -> None:
        record = {"event": kind, "utc": datetime.now(timezone.utc).isoformat(), **values}
        with (logs / "progress.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        print(json.dumps(record, ensure_ascii=True), flush=True)

    from scipy.optimize._highspy._core import _Highs
    operator_settings = asdict(controlled_settings())
    for key in ["nutritional_minimum_goals", "nutritional_maximum_goals", "nutrition_protocol_id", "secondary_nutrition_targets", "descriptive_nutrition_targets"]:
        operator_settings.pop(key)
    operator_settings.update(max_generations=None, max_stagnation_generations=None)
    sources = [Path(__file__), ROOT / "src/diet_optimization/optimization/timed_meals.py",
               ROOT / "src/diet_optimization/experiments/controlled_meals.py",
               ROOT / "src/diet_optimization/optimization/controlled_meals.py",
               ROOT / "configs/controlled-meals-10s.json", ROOT / "configs/study-nutrition-protocol.json",
               ROOT / "configs/profile-exclusions.json"]
    manifest = {"settings": settings, "ga_operator_settings": operator_settings,
                "python": sys.version, "numpy": np.__version__, "scipy": scipy.__version__,
                "highs": _Highs().version(), "platform": platform.platform(),
                "started_utc": datetime.now(timezone.utc).isoformat(),
                "source_sha256": {str(p.relative_to(ROOT)): file_hash(p) for p in sources},
                "status": "running"}
    write_json(output / "manifest.json", manifest)
    results, inputs, exact_solves = [], [], 0

    def save(path: Path, content: dict) -> None:
        started = time.perf_counter()
        write_json(path, content)
        event("export_finished", file=path.name, export_seconds=time.perf_counter() - started)

    try:
        for profile_index, profile in enumerate(PROFILES):
            started = time.perf_counter()
            problem, metadata = prepare_problem(args.data_root.resolve(), profile)
            inputs.append(metadata)
            write_json(output / "input-summary.json", inputs)
            event("inputs_prepared", profile=profile, preparation_seconds=time.perf_counter() - started,
                  candidates=sum(problem.sizes.tolist()), bounds=len(problem.rules))
            for condition in CONDITIONS:
                exact_solves += 1
                event("milp_started", profile=profile, condition=condition)
                reference = integer_search(problem, condition, time_limit=settings["solver_time_limit_seconds"])
                reference.update(profile=profile, run=1, seed=None, collection=settings["study"])
                results.append(reference)
                save(output / f"milp-{profile}-{condition}.json", reference)
                event("milp_finished", profile=profile, condition=condition, status=reference["status"],
                      objective=reference.get("objective"), dual_bound=reference["dual_bound"],
                      duration_seconds=reference["duration_seconds"])
                for run in range(settings["runs_per_profile_condition"]):
                    seed = settings["seed_base"] + profile_index * 10000 + run
                    event("ga_started", profile=profile, condition=condition, run=run + 1, seed=seed)
                    result = genetic_search(problem, condition, seed, time_limit=settings["ga_time_limit_seconds"])
                    result.update(profile=profile, run=run + 1, collection=settings["study"])
                    results.append(result)
                    save(output / f"ga-{profile}-{condition}-{run + 1:02d}.json", result)
                    event("ga_finished", profile=profile, condition=condition, run=run + 1,
                          objective=result["objective"], duration_seconds=result["duration_seconds"],
                          generations=result["generations"], stop_reason=result["stop_reason"])
        # Same day-specific candidates and no between-day constraints: the minimum
        # mean of five independent identical daily losses equals the one-day minimum.
        regular, _ = prepare_problem(args.data_root.resolve(), "regular")
        one_day = MealProblem(regular.slots.copy(), regular.pools, regular.rules, days=1,
                              carbon_reference=regular.carbon_reference)
        exact_solves += 1
        if exact_solves > settings["maximum_exact_solves"]:
            raise RuntimeError("Exact-solve limit exceeded")
        event("regular_diagnosis_started")
        diagnostic = integer_search(one_day, "daily", nutrition_only=True,
                                    time_limit=settings["regular_diagnosis_time_limit_seconds"])
        diagnostic.update(profile="regular", analysis="one-day-minimum-normalized-nutrient-deviation")
        save(output / "regular-one-day-diagnosis.json", diagnostic)
        event("regular_diagnosis_finished", status=diagnostic["status"],
              incumbent=diagnostic["solver_objective"], dual_bound=diagnostic["dual_bound"])
        if sum(r["method"] == "GA" for r in results) != 60 or sum(r["method"] == "MILP" for r in results) != 6:
            raise RuntimeError("Unexpected experiment counts")
        summarize(output, results, settings)
        manifest.update(status="complete", finished_utc=datetime.now(timezone.utc).isoformat(),
                        ga_runs=60, milp_references=6, exact_solves=exact_solves)
        write_json(output / "manifest.json", manifest)
        event("completed", ga_runs=60, milp_references=6, exact_solves=exact_solves)
    except BaseException as error:
        manifest.update(status="failed", error_type=type(error).__name__, error=str(error), exact_solves=exact_solves)
        write_json(output / "manifest.json", manifest)
        event("failed", error_type=type(error).__name__, error=str(error))
        raise


if __name__ == "__main__":
    main()
