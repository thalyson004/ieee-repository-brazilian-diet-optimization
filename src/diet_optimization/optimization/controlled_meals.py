"""Whole-meal selection with a common objective for genetic and integer search.

Composition coefficients remain in memory. Export only selected menus, aggregate
intakes, objective values, and solver evidence, never food-composition records.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_array

from .fitness_functions import NUTRIENT_PENALTY_FACTOR
from .hyperparameters import (
    GeneticAlgorithmHyperparameters,
    RESOLUTION_AG_REFEICOES,
    build_hyperparameters_for_resolution,
)


@dataclass(frozen=True)
class NutrientBound:
    name: str
    side: str
    limit: float
    normalizer: float

    def __post_init__(self) -> None:
        if self.side not in {"lower", "upper"}:
            raise ValueError("Bound side must be lower or upper")
        if not math.isfinite(self.limit) or self.limit < 0:
            raise ValueError("Invalid nutrient limit")
        if not math.isfinite(self.normalizer) or self.normalizer <= 0:
            raise ValueError("A positive normalizer is required")


def bound_rules(minima: dict, maxima: dict) -> list[NutrientBound]:
    rules = [NutrientBound(k, "lower", float(v), float(v)) for k, v in minima.items()]
    rules.extend(
        NutrientBound(k, "upper", float(v["meta"]) * float(v.get("tolerancia", 1)), float(v["meta"]))
        for k, v in maxima.items()
    )
    return rules


def controlled_settings() -> GeneticAlgorithmHyperparameters:
    """Apply the restrictions AFTER the original resolution preset."""
    settings = build_hyperparameters_for_resolution(
        RESOLUTION_AG_REFEICOES, GeneticAlgorithmHyperparameters()
    )
    settings.enable_local_mutation = False
    settings.local_mutation_operations = []
    settings.enable_crossover_repair = False
    settings.meal_energy_share_penalty_weight = 0.0
    return settings


def meal_key(meal: dict) -> str:
    return json.dumps(meal["itens"], ensure_ascii=False, sort_keys=True, separators=(",", ":"))


@dataclass
class MealProblem:
    slots: list[str]
    pools: list[list[dict]]
    rules: list[NutrientBound]
    days: int = 5
    carbon_reference: float = 2000.0
    base_choices: list[list[int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if len(self.slots) != len(self.pools) or any(not p for p in self.pools):
            raise ValueError("Every meal slot needs a nonempty candidate pool")
        if self.days < 1 or self.carbon_reference <= 0 or not self.rules:
            raise ValueError("Invalid problem dimensions or objective")
        self.names = list(dict.fromkeys(r.name for r in self.rules))
        self.rule_columns = np.array([self.names.index(r.name) for r in self.rules])
        self.limits = np.array([r.limit for r in self.rules])
        self.normalizers = np.array([r.normalizer for r in self.rules])
        self.signs = np.array([-1.0 if r.side == "lower" else 1.0 for r in self.rules])
        self.sizes = np.array([len(p) for p in self.pools], dtype=int)
        self.offsets = np.r_[0, np.cumsum(self.sizes)[:-1]]
        self.meals = [meal for pool in self.pools for meal in pool]
        self.nutrients = np.array([[m.get("nutrientes", {}).get(k, 0.0) for k in self.names] for m in self.meals], dtype=float)
        self.carbon = np.array([m.get("pegadas", {}).get("carbon_footprint", 0.0) for m in self.meals], dtype=float)
        if not np.isfinite(self.nutrients).all() or not np.isfinite(self.carbon).all():
            raise ValueError("Nonfinite candidate coefficients")
        if (self.nutrients < 0).any() or (self.carbon < 0).any():
            raise ValueError("Negative candidate coefficients")

    @property
    def genes(self) -> int:
        return self.days * len(self.slots)

    def validate_choices(self, choices: np.ndarray) -> np.ndarray:
        array = np.asarray(choices)
        if array.shape[-1] != self.genes or not np.equal(array, np.rint(array)).all():
            raise ValueError("A chromosome must choose one integer candidate per day and slot")
        sizes = np.tile(self.sizes, self.days)
        if (array < 0).any() or (array >= sizes).any():
            raise ValueError("Candidate is outside its meal-slot pool")
        return array.astype(int)

    def daily_values(self, choices: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        array = self.validate_choices(choices)
        indices = array.reshape(-1, self.days, len(self.slots)) + self.offsets
        return self.nutrients[indices].sum(axis=2), self.carbon[indices].sum(axis=2)

    def deviations(self, values: np.ndarray) -> np.ndarray:
        return np.maximum(0.0, (values[..., self.rule_columns] - self.limits) * self.signs / self.normalizers)

    def evaluate(self, choices: np.ndarray, condition: str) -> np.ndarray:
        daily, carbon = self.daily_values(choices)
        if condition == "mean":
            loss = self.deviations(daily.mean(axis=1)).sum(axis=-1)
        elif condition == "daily":
            loss = self.deviations(daily).sum(axis=-1).mean(axis=1)
        else:
            raise ValueError("Condition must be mean or daily")
        return NUTRIENT_PENALTY_FACTOR * loss + carbon.mean(axis=1) / self.carbon_reference

    def assess(self, choices: np.ndarray, condition: str, tolerance: float = 1e-8) -> dict:
        array = self.validate_choices(choices).reshape(self.genes)
        daily, carbon = self.daily_values(array)
        daily_loss = self.deviations(daily[0])
        mean_loss = self.deviations(daily[0].mean(axis=0))
        offsets = np.tile(self.offsets, self.days)
        meals = [self.meals[int(i)] for i in array + offsets]
        foods = {item["alimento"] for meal in meals for item in meal["itens"]}
        objective = float(self.evaluate(array, condition)[0])
        nutrition_loss = float(mean_loss.sum() if condition == "mean" else daily_loss.sum(axis=1).mean())
        return {
            "objective": objective,
            "normalized_nutrient_deviation": nutrition_loss,
            "mean_normalized_nutrient_deviation": float(mean_loss.sum()),
            "daily_normalized_nutrient_deviation": float(daily_loss.sum(axis=1).mean()),
            "weighted_nutrient_penalty": nutrition_loss * NUTRIENT_PENALTY_FACTOR,
            "carbon_gco2eq_per_day": float(carbon.mean()),
            "unique_foods": len(foods),
            "mean_bounds_satisfied": int((mean_loss <= tolerance).sum()),
            "daily_bounds_satisfied": int((daily_loss <= tolerance).sum()),
            "mean_all_bounds_satisfied": bool((mean_loss <= tolerance).all()),
            "days_all_bounds_satisfied": int((daily_loss <= tolerance).all(axis=1).sum()),
            "all_days_all_bounds_satisfied": bool((daily_loss <= tolerance).all()),
            "maximum_relative_daily_violation": float(daily_loss.max()),
            "daily_nutrients": [{k: float(v) for k, v in zip(self.names, row)} for row in daily[0]],
            "mean_nutrients": {k: float(v) for k, v in zip(self.names, daily[0].mean(axis=0))},
            "bound_deviations": [
                {"nutrient": rule.name, "side": rule.side, "mean_relative_violation": float(mean_loss[i]),
                 "violating_days": int((daily_loss[:, i] > tolerance).sum()),
                 "maximum_relative_daily_violation": float(daily_loss[:, i].max())}
                for i, rule in enumerate(self.rules)
            ],
            "menu": {
                str(day + 1): {slot: meals[day * len(self.slots) + j]["itens"] for j, slot in enumerate(self.slots)}
                for day in range(self.days)
            },
        }


def initial_population(problem: MealProblem, seed: int, population_size: int) -> np.ndarray:
    rng = random.Random(seed)
    population = [list(x) for x in problem.base_choices[:population_size]]
    while len(population) < population_size:
        population.append([rng.randrange(int(n)) for n in np.tile(problem.sizes, problem.days)])
    return problem.validate_choices(np.array(population, dtype=int))


def genetic_search(problem: MealProblem, condition: str, seed: int, *, time_limit: float = 30.0,
                   settings: GeneticAlgorithmHyperparameters | None = None) -> dict:
    settings = settings or controlled_settings()
    if settings.enable_local_mutation or settings.enable_crossover_repair or settings.meal_energy_share_penalty_weight:
        raise ValueError("Controlled search cannot alter meals or add a different objective")
    if settings.constructive_expansion_sample_k or settings.crossover_strategy != "by_meal":
        raise ValueError("Unexpected controlled-search operators")
    population = initial_population(problem, seed, settings.population_size)
    initial_hash = hashlib.sha256(population.astype("<i8").tobytes()).hexdigest()
    rng = random.Random(seed)
    started = time.perf_counter()
    evaluations, stagnation, best_seen = 0, 0, math.inf
    history = []
    for generation in range(1, settings.max_generations + 1):
        objectives = problem.evaluate(population, condition)
        evaluations += len(population)
        order = np.argsort(objectives, kind="stable")
        population, objectives = population[order], objectives[order]
        current = float(objectives[0])
        if best_seen - current >= settings.plateau_tolerance:
            best_seen, stagnation = current, 0
        else:
            stagnation += 1
        history.append({"generation": generation, "evaluations": evaluations, "objective": current})
        if stagnation >= settings.max_stagnation_generations:
            stop = "stagnation_limit"
            break
        if time.perf_counter() - started >= time_limit:
            stop = "time_limit"
            break
        if generation == settings.max_generations:
            stop = "generation_limit"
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
    return {
        "method": "GA", "condition": condition, "seed": seed, "stop_reason": stop,
        "duration_seconds": time.perf_counter() - started, "generations": generation,
        "evaluations": evaluations, "initial_population_sha256": initial_hash,
        "choices": population[0].tolist(), "history": history,
        **problem.assess(population[0], condition),
    }


def linear_model(problem: MealProblem, condition: str, *, strict: bool = False,
                 relaxation: bool = False, nutrition_only: bool = False) -> dict[str, Any]:
    """Construct a sparse MILP, or its continuous relaxation, without solving."""
    if condition not in {"mean", "daily"}:
        raise ValueError("Condition must be mean or daily")
    candidates = len(problem.meals)
    choice_count = problem.days * candidates
    groups = 1 if condition == "mean" else problem.days
    slack_count = 0 if strict else groups * len(problem.rules)
    variable_count = choice_count + slack_count
    objective = np.zeros(variable_count)
    if not nutrition_only:
        objective[:choice_count] = np.tile(problem.carbon / (problem.days * problem.carbon_reference), problem.days)
    if slack_count:
        objective[choice_count:] = (1.0 if nutrition_only else NUTRIENT_PENALTY_FACTOR) / groups
    row_indices, col_indices, coefficients, lower, upper = [], [], [], [], []

    def append_row(indices: np.ndarray, values: np.ndarray, lo: float, hi: float) -> None:
        row = len(lower)
        row_indices.extend([row] * len(indices))
        col_indices.extend(indices.tolist())
        coefficients.extend(values.tolist())
        lower.append(lo)
        upper.append(hi)

    for day in range(problem.days):
        for j, size in enumerate(problem.sizes):
            indices = day * candidates + problem.offsets[j] + np.arange(size)
            append_row(indices, np.ones(size), 1.0, 1.0)
    for group in range(groups):
        days = range(problem.days) if condition == "mean" else [group]
        indices = np.concatenate([day * candidates + np.arange(candidates) for day in days])
        for k, rule in enumerate(problem.rules):
            values = np.tile(problem.nutrients[:, problem.rule_columns[k]] / rule.normalizer, len(days))
            if condition == "mean":
                values /= problem.days
            use_indices, use_values = indices.copy(), values.copy()
            if not strict:
                use_indices = np.r_[indices, choice_count + group * len(problem.rules) + k]
                use_values = np.r_[values, 1.0 if rule.side == "lower" else -1.0]
            target = rule.limit / rule.normalizer
            append_row(use_indices, use_values,
                       target if rule.side == "lower" else -np.inf,
                       target if rule.side == "upper" else np.inf)
    matrix = coo_array((coefficients, (row_indices, col_indices)), shape=(len(lower), variable_count)).tocsc()
    # HiGHS uses 32-bit sparse indices through scipy.optimize.milp.
    matrix.indices = matrix.indices.astype(np.int32)
    matrix.indptr = matrix.indptr.astype(np.int32)
    return {"c": objective,
            "integrality": np.r_[np.full(choice_count, 0 if relaxation else 1), np.zeros(slack_count)],
            "bounds": Bounds(np.zeros(variable_count), np.r_[np.ones(choice_count), np.full(slack_count, np.inf)]),
            "constraints": LinearConstraint(matrix, np.array(lower), np.array(upper)),
            "choice_count": choice_count}


def classify_solver_status(status: int) -> str:
    return {0: "optimal", 1: "limit_reached", 2: "infeasible", 3: "unbounded", 4: "solver_error"}.get(status, "unknown")


def solve_linear(problem: MealProblem, condition: str, *, strict: bool = False,
                 relaxation: bool = False, nutrition_only: bool = False, time_limit: float = 60.0,
                 display: bool = False) -> dict:
    model = linear_model(problem, condition, strict=strict, relaxation=relaxation, nutrition_only=nutrition_only)
    choice_count = model.pop("choice_count")
    started = time.perf_counter()
    result = milp(**model, options={"time_limit": time_limit, "mip_rel_gap": 1e-6, "disp": display})
    output = {
        "method": "LP-relaxation" if relaxation else "MILP", "condition": condition,
        "strict": strict, "nutrition_only": nutrition_only,
        "status_code": int(result.status), "status": classify_solver_status(result.status),
        "message": str(result.message), "duration_seconds": time.perf_counter() - started,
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
        output["maximum_normalized_constraint_residual"] = float(max(0.0, violation.max()))
        choice_values = x[:choice_count].reshape(problem.days, len(problem.meals))
        output["maximum_integrality_residual"] = float(np.abs(choice_values - np.rint(choice_values)).max())
        if not relaxation:
            if output["maximum_integrality_residual"] > 1e-5 or output["maximum_normalized_constraint_residual"] > 1e-5:
                raise RuntimeError("Solver returned a menu outside the specified model")
            choices = []
            for day in range(problem.days):
                for j, size in enumerate(problem.sizes):
                    section = choice_values[day, problem.offsets[j]:problem.offsets[j] + size]
                    if abs(section.sum() - 1) > 1e-5:
                        raise RuntimeError("Invalid day-slot assignment")
                    choices.append(int(np.argmax(section)))
            output["choices"] = choices
            assessment = problem.assess(np.array(choices), condition)
            if not strict:
                expected = assessment["normalized_nutrient_deviation"] if nutrition_only else assessment["objective"]
                if not math.isclose(expected, output["solver_objective"], rel_tol=1e-5, abs_tol=1e-4):
                    raise RuntimeError("Independent objective differs from the MILP objective")
            output.update(assessment)
    return output
