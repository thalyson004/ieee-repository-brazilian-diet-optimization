# Results and experiments

The [repository README](../README.md#supplementary-material) indexes every supplementary file by name. [Table S1](../supplementary/table-s1-nutrient-deviations.csv), [Table S2](../supplementary/table-s2-repeated-run-results.csv) and [Table S3](../supplementary/table-s3-sensitivity-ranges.csv) are available as separate CSV files and in [Supplementary Material](../supplementary/supplementary-material.pdf).

## Published collections

- Selected outputs: 150 base plans and one solution per formulation and profile.
- Repeated runs: ten GA solutions per formulation and profile and one LP solution per formulation and profile.
- Parameter and weight scenarios: 480 additional GA outputs.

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
