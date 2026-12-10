"""Time-limited search on the unchanged common whole-meal model."""

from __future__ import annotations

import hashlib
import math
import random
import time

import numpy as np
from scipy.optimize import milp

from .controlled_meals import (
    MealProblem, classify_solver_status, controlled_settings, initial_population,
    linear_model,
)


def genetic_search(problem: MealProblem, condition: str, seed: int, *, time_limit: float = 10.0) -> dict:
    """Same operators as the original control, stopped only by elapsed time.

    Timing starts after initialization and ends before assessment/export. A whole
    generation is completed before checking the deadline, so small overruns are
    recorded rather than misreported as exactly ten seconds.
    """
    if not math.isfinite(time_limit) or time_limit <= 0:
        raise ValueError("A positive finite search time is required")
    prepared = time.perf_counter()
    settings = controlled_settings()
    population = initial_population(problem, seed, settings.population_size)
    initial_hash = hashlib.sha256(population.astype("<i8").tobytes()).hexdigest()
    rng = random.Random(seed)
    preparation_seconds = time.perf_counter() - prepared
    started = time.perf_counter()
    evaluations, stagnation, best_seen, generation = 0, 0, math.inf, 0
    history, last_checkpoint = [], -1.0
    while True:
        generation += 1
        objectives = problem.evaluate(population, condition)
        evaluations += len(population)
        order = np.argsort(objectives, kind="stable")
        population, objectives = population[order], objectives[order]
        current = float(objectives[0])
        improved = best_seen - current >= settings.plateau_tolerance
        if improved:
            best_seen, stagnation = current, 0
        else:
            stagnation += 1
        elapsed = time.perf_counter() - started
        if improved or elapsed - last_checkpoint >= 0.25 or elapsed >= time_limit:
            history.append({"generation": generation, "evaluations": evaluations,
                            "objective": current, "search_seconds": elapsed})
            last_checkpoint = elapsed
        if elapsed >= time_limit:
            break
        mutation = settings.hyper_global_mutation_rate if stagnation >= settings.hypermutation_trigger else settings.default_global_mutation_rate
        elite_count = max(1, int(settings.population_size * settings.elitism_rate))
        offspring = [x.copy() for x in population[:elite_count]]
        while len(offspring) < settings.population_size:
            parents = []
            for _ in range(2):
                candidates = rng.sample(range(len(population)), 3)
                parents.append(population[min(candidates, key=lambda i: objectives[i])])
            child = np.array([parents[0][j] if rng.random() > 0.5 else parents[1][j] for j in range(problem.genes)])
            for j in range(problem.genes):
                if rng.random() < mutation:
                    child[j] = rng.randrange(int(problem.sizes[j % len(problem.slots)]))
            offspring.append(child)
        population = np.asarray(offspring)
    duration = time.perf_counter() - started
    assessed = time.perf_counter()
    assessment = problem.assess(population[0], condition)
    return {
        "method": "GA", "condition": condition, "seed": seed, "stop_reason": "time_limit",
        "time_limit_seconds": time_limit, "preparation_seconds": preparation_seconds,
        "duration_seconds": duration, "deadline_overrun_seconds": max(0, duration - time_limit),
        "assessment_seconds": time.perf_counter() - assessed,
        "generations": generation, "evaluations": evaluations,
        "initial_population_sha256": initial_hash, "choices": population[0].tolist(),
        "history": history, **assessment,
    }


def integer_search(problem: MealProblem, condition: str, *, time_limit: float = 10.0,
                   nutrition_only: bool = False) -> dict:
    """Build the same MILP, timing model construction separately from its solve."""
    if not math.isfinite(time_limit) or time_limit <= 0:
        raise ValueError("A positive finite search time is required")
    prepared = time.perf_counter()
    model = linear_model(problem, condition, nutrition_only=nutrition_only)
    choice_count = model.pop("choice_count")
    preparation_seconds = time.perf_counter() - prepared
    started = time.perf_counter()
    result = milp(**model, options={"time_limit": time_limit, "mip_rel_gap": 1e-6})
    duration = time.perf_counter() - started
    assessed = time.perf_counter()
    output = {
        "method": "MILP", "condition": condition, "nutrition_only": nutrition_only,
        "status_code": int(result.status), "status": classify_solver_status(result.status),
        "message": str(result.message), "time_limit_seconds": time_limit,
        "duration_seconds": duration, "preparation_seconds": preparation_seconds,
        "solver_objective": float(result.fun) if result.fun is not None else None,
        "dual_bound": None, "relative_gap": None, "nodes": None,
    }
    for key, attribute in [("dual_bound", "mip_dual_bound"), ("relative_gap", "mip_gap"), ("nodes", "mip_node_count")]:
        value = getattr(result, attribute, None)
        output[key] = float(value) if value is not None and math.isfinite(value) else None
    if result.x is not None:
        x = result.x
        values = model["constraints"].A @ x
        violation = np.maximum(model["constraints"].lb - values, values - model["constraints"].ub)
        residual = float(max(0.0, violation.max()))
        choices = x[:choice_count].reshape(problem.days, len(problem.meals))
        integrality_residual = float(np.abs(choices - np.rint(choices)).max())
        output.update(maximum_normalized_constraint_residual=residual,
                      maximum_integrality_residual=integrality_residual)
        if residual > 1e-5 or integrality_residual > 1e-5:
            raise RuntimeError("Solver returned an invalid integer menu")
        selected = []
        for day in range(problem.days):
            for slot, size in enumerate(problem.sizes):
                section = choices[day, problem.offsets[slot]:problem.offsets[slot] + size]
                if abs(section.sum() - 1) > 1e-5:
                    raise RuntimeError("Invalid day-slot assignment")
                selected.append(int(np.argmax(section)))
        assessment = problem.assess(np.array(selected), condition)
        expected = assessment["normalized_nutrient_deviation"] if nutrition_only else assessment["objective"]
        if not math.isclose(expected, output["solver_objective"], rel_tol=1e-5, abs_tol=1e-4):
            raise RuntimeError("Independent objective differs from MILP objective")
        output.update(choices=selected, **assessment)
    output["assessment_seconds"] = time.perf_counter() - assessed
    return output
