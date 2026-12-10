# Experiment modules

`commands.py` exposes the original article, sensitivity, assessment, and
figure commands. Each execution produces a unique result directory and log.

`controlled_meals.py` runs the first common-formulation comparison and its
strict/elastic diagnoses. `timed_meals.py` runs the separate ten-second
follow-up: three profiles, mean/daily conditions, ten GA seeds per cell, one
MILP attempt per cell, and one regular one-day diagnosis capped at 60 seconds. Existing
directories cannot be overwritten or automatically resumed.

Both controlled experiments use the retained base plans, profile exclusions,
nutritional configuration, and independently supplied TBCA maps. Selected
menus and aggregate outcomes are saved, while composition records remain
local. See the [execution commands](../../../README.md#run) and
[result definitions](../../../docs/results.md).
