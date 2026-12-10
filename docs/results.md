# Results and experiments

The [repository README](../README.md#supplementary-material) indexes every supplementary file by name. Tables S1–S6 are supplied as individual CSV files and in [Supplementary Material](../supplementary/supplementary-material.pdf).

## Published collections

- Selected outputs: 150 base plans and one solution per formulation and profile.
- Repeated runs: ten GA solutions per formulation and profile and one LP solution per formulation and profile.
- Parameter and weight scenarios: 480 additional GA outputs.
- Whole-meal control: 60 GA runs and six MILP references, with strict and elastic feasibility diagnoses. [Table S4](../supplementary/controlled-meals/table-s4-controlled-comparison.csv) reports outcomes and uncertainty; [Table S5](../supplementary/controlled-meals/table-s5-feasibility-diagnostics.csv) reports strict feasibility.
- Equal-time follow-up: a separate 60 GA runs and six MILP attempts, with a ten-second search limit each. [Table S6](../supplementary/controlled-meals-10s/table-s6-equal-time-comparison.csv) includes objectives, variability, actual search times, carbon, and diversity. One additional regular-profile solve, capped at 60 seconds, minimizes daily nutrient deviation.

The compressed bundle contains 708 plans. The 228 base, selected and repeated-run plans have metrics in `plan-metrics.csv`. The complete scenario statistics are in `run-variability-and-sensitivity.csv`. Food diversity in the main manuscript uses its separate supplied collection in `optimized-diets/`.

The selected LP-Food reference is one basket repeated across profile labels, not three independently composed menus. Its outputs are not interchangeable with meal-based plans.

## Commands

| Command | Output | TBCA required |
| --- | --- | --- |
| `diet-experiment supplement` | CSV copies of Tables S1–S3 | No |
| `diet-experiment figures` | Four figures in PNG, PDF and SVG, with plotted values | No |
| `diet-experiment assess` | Plan metrics, daily nutrient deviations, rankings, joint conformity and weight/nutrient summaries | Yes |
| `diet-experiment tables` | Main numerical tables from the selected solutions | Yes |
| `diet-experiment optimize` | New seeded GA and LP solutions | Yes |
| `diet-experiment parameters` | Five paired-seed parameter scenarios | Yes |
| `diet-experiment weights` | Environmental weights 0.5, 1 and 2 | Yes |
| `diet-experiment environment` | LP solutions under environmental coefficient scenarios | Yes |

Outputs and JSON summaries go to unique directories in `results/`, with logs in `logs/`. New optimization runs retain the effective configuration, seed, solver status and final plan. They do not replace the supplied article outputs.

Nutrient assessment reports violation frequencies and magnitudes for each bound on daily values and plan means. A missing nutrient value does not establish zero intake. Deficits are measured below lower bounds and excesses only above defined upper bounds. The supplementary PDF defines the denominators, aggregation and units.

[feasibility-summary.csv](../supplementary/feasibility-summary.csv) reports joint satisfaction of the 21 bounds, separately for five-day means, individual days and all five days of each plan. Rates calculated with missing fields contributing zero are reported separately from data completeness. [weight-nutrient-violations.csv](../supplementary/weight-nutrient-violations.csv) provides per-bound results for the three environmental weights, with ten runs and 50 days per method–profile–weight group.

Nutritional reconstruction requires the independently obtained inputs described in [data sources](data.md). No nutrient-composition record is exported by the retained-plan evaluator.

## Whole-meal comparison

`python -m diet_optimization.experiments.controlled_meals --data-root . --output results/control`
runs the first campaign. Its GA uses the original generation/stagnation stops.
`python -m diet_optimization.experiments.timed_meals --data-root . --output results/control-10s`
runs the equal-time follow-up and the one-day diagnosis. Both commands write
results in the chosen directory and progress logs under `logs/`.

The campaigns share seeds and initial populations, so they are not 120
independent GA replicates. Mean and daily conditions are paired within each
campaign. Each GA run is one stochastic observation on fixed inputs. MILP
incumbents are returned solutions, dual bounds certify lower limits, and
optimal status is distinguished from reaching the time limit. An absent
integer incumbent does not establish infeasibility.

Time-limited search can complete different numbers of generations on another
machine. Seeds specify initialization and random operations, while the saved
generation counts and trajectories identify the reported execution.
The follow-up source check accepts Git's LF/CRLF line-ending conversion while
rejecting changed code. Input-data fingerprints remain exact.

The one-day reduction is valid only for identical daily pools and no
between-day constraints. Its recorded violations describe a selected solution,
not a minimal incompatible set. Fixed-meal feasibility diagnoses do not apply
to the original GA-Food formulation, which can change individual foods.

Recalculate the follow-up, without optimization, with:

```bash
python -m diet_optimization.analysis.timed_results --run results/control-10s --prior results/control --data-root . --output results/control-10s-summary
```

The two run directories must retain the original experiment JSON files and
manifests. Nutrient recalculation needs independently obtained TBCA records.
