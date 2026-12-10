# Optimization modules

The original food- and meal-level formulations are implemented by
`genetic_algorithm.py` and `linear_optimizer.py`, with operators, targets, and
fitness functions in the adjacent modules. `pipeline.py` builds food and meal
pools using locally supplied nutrient maps.

`controlled_meals.py` defines a common fixed-meal objective, its MILP
linearization, strict feasibility checks, and the original generation-limited
GA control. `timed_meals.py` reuses that formulation and initialization while
stopping GA only at its search deadline. It records initialization, search,
and assessment separately. `integer_search` records MILP construction and
search separately, retaining status, incumbent, dual bound, and gap.

Neither controlled search changes portions or individual foods. Composition
coefficients stay in memory. Outputs contain menus and aggregate results,
not food-composition records. Experiment commands and configuration files are
listed in the [main README](../../../README.md#run).
