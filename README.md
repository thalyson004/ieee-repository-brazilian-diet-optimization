# Optimizing LLM-Generated Diets for Sustainability

Code, diet plans and results for *Optimizing LLM-Generated Diets for Sustainability: A Comparison of Genetic Algorithms and Linear Programming Across Brazilian Dietary Profiles*.

## Supplementary material

The [Supplementary Material (PDF)](supplementary/supplementary-material.pdf) contains the nutritional assessment, repeated-run results, sensitivity analyses, food correspondences and reproduction details accompanying the article.

| Cited item | Contents | Location |
| --- | --- | --- |
| Table S1 | Largest daily nutrient deficits and excesses in the selected outputs | [CSV](supplementary/table-s1-nutrient-deviations.csv) |
| Table S2 | Repeated-run carbon, energy and diversity results, mean and sample SD, ten runs per group | [CSV](supplementary/table-s2-repeated-run-results.csv) |
| Table S3 | Ranges of scenario mean carbon footprints under parameter and weight changes | [CSV](supplementary/table-s3-sensitivity-ranges.csv) |
| Table S4 | Common-formulation comparison, objective, carbon, diversity, deviations and run uncertainty | [CSV](supplementary/controlled-meals/table-s4-controlled-comparison.csv) |
| Table S5 | Strict mean and daily feasibility, with certified bounds for normalized nutrient deviations | [CSV](supplementary/controlled-meals/table-s5-feasibility-diagnostics.csv) |
| Table S6 | Separate ten-second GA/MILP comparison, uncertainty, timings, and objective components | [CSV](supplementary/controlled-meals-10s/table-s6-equal-time-comparison.csv) |

| Additional file | Contents |
| --- | --- |
| [feasibility-summary.csv](supplementary/feasibility-summary.csv) | Joint conformity on five-day means, individual days and all five days, with denominators and coverage flags |
| [weight-nutrient-violations.csv](supplementary/weight-nutrient-violations.csv) | Per-nutrient frequencies and magnitudes under environmental weights 0.5, 1 and 2 |
| [nutrient-violations.csv](artifacts/results/nutrient-violations.csv) | Frequency and magnitude of each nutrient-bound violation |
| [nutrient-rankings.csv](artifacts/results/nutrient-rankings.csv) | Full deficit and excess rankings for 78 optimized outputs |
| [plan-metrics.csv](artifacts/results/plan-metrics.csv) | Metrics and seeds for the 228 base, selected and repeated-run plans |
| [run-variability-and-sensitivity.csv](artifacts/results/run-variability-and-sensitivity.csv) | Full statistics behind Tables S2 and S3 |
| [energy-bound-sensitivity.csv](artifacts/results/energy-bound-sensitivity.csv) | Assessment under alternative energy tolerances |
| [heatmap-values.csv](artifacts/results/heatmap-values.csv) | All 108 cells and data-coverage fields of Figure 4 |
| [optimizer-settings.json](artifacts/results/optimizer-settings.json) | Optimizer settings and nutritional targets |
| [retained-plans.json.gz](artifacts/results/retained-plans.json.gz) | 708 plans with food quantities, bounds and available seeds |
| [food-identifiers.csv](maps/food-identifiers.csv) | Food names, TBCA codes and environmental correspondences, without nutrient records |
| [local-nutrient-map-example.json](maps/local-nutrient-map-example.json) | Map structure with null placeholders |
| [Controlled run results](supplementary/controlled-meals/run-results.csv) | All 60 GA runs and six MILP references, seeds, stopping outcomes and objective components |
| [Paired differences](supplementary/controlled-meals/paired-differences.csv) | Daily-minus-mean contrasts with 95% bootstrap intervals |
| [Controlled nutrient deviations](supplementary/controlled-meals/nutrient-deviations.csv) | Per-nutrient mean and daily violations for each saved control output |
| [Nutrient attainability](supplementary/controlled-meals/nutrient-attainability.csv) | Separate nutrient extrema across meal slots, not jointly attainable diets |
| [Input description](supplementary/controlled-meals/input-summary.json) | Candidate counts, field-coverage counts, bounds and input hashes, without composition records |
| [Controlled settings](supplementary/controlled-meals/manifest.json) | Effective settings, source hashes, versions and completion counts |
| [Retained controlled menus](supplementary/controlled-meals/retained-controlled-plans.json.gz) | Selected meals, quantities and aggregate outcomes for the 66 outputs |
| [Repeated-run confidence intervals](supplementary/controlled-meals/repeated-run-confidence-intervals.csv) | Bootstrap intervals calculated from the existing 60 repeated GA runs, without new optimization |
| [LP-Food serialization check](supplementary/controlled-meals/food-basket-rounding.csv) | Aggregate nutrient values before and after rounding, with all three saved baskets reproduced |
| [Ten-second run results](supplementary/controlled-meals-10s/run-results.csv) | Sixty GA runs and six MILP attempts with the same ten-second search limit |
| [Ten-second paired differences](supplementary/controlled-meals-10s/paired-differences.csv) | Daily-minus-mean differences within matched GA seeds |
| [GA/MILP differences](supplementary/controlled-meals-10s/ga-milp-differences.csv) | GA outcomes minus the returned MILP reference, with bootstrap intervals |
| [Ten-second retained menus](supplementary/controlled-meals-10s/retained-timed-plans.json.gz) | Whole-meal selections, aggregate outcomes, and regular one-day diagnosis |
| [Ten-second settings](supplementary/controlled-meals-10s/manifest.json) | Effective operators, seeds, versions, source hashes, and completion counts |
| [Ten-second execution log](supplementary/controlled-meals-10s/execution-progress.jsonl) | Start, finish, preparation, search, and export records |
| [Regular nutrient checks](supplementary/controlled-meals-10s/regular-one-day-nutrient-violations.csv) | All bounds and magnitudes in the one-day nutrition-only solution |
| [Regular saved-day comparison](supplementary/controlled-meals-10s/regular-saved-day-comparison.csv) | Individual daily deviations across both controlled campaigns and diagnoses |
| [Regular diagnostic summary](supplementary/controlled-meals-10s/regular-diagnosis-summary.json) | Incumbent, dual bound, gap, and best retained day |

## Install

Python 3.11 or newer is required.

```bash
python -m pip install -e .
```

## Run

The controlled whole-meal comparison uses the same candidates, quantities,
nutrient bounds and objective for genetic search and mixed-integer linear
optimization. It compares five-day means with daily nutrient penalties.
The retained campaign used Python 3.14.4, NumPy 2.5.3, SciPy 1.18.1 and
HiGHS 1.12.0. Use these versions when reproducing its solver results.

```bash
python -m diet_optimization.experiments.controlled_meals --data-root . --output results/controlled-meals-20261210
python -m diet_optimization.analysis.controlled_results --run results/controlled-meals-20261210 --data-root . --output results/controlled-analysis-20261210
python -m diet_optimization.experiments.food_basket_rounding --data-root . --output results/food-basket-rounding-20261210
```

The data-root argument must identify a local copy containing independently
obtained TBCA records. No nutritional records are downloaded or redistributed.
Results are saved in the specified directory and execution logs in `logs/`.
The command refuses to overwrite an existing experiment. Settings and the
fixed run limits are in [controlled-meals.json](configs/controlled-meals.json).
The initial population is paired by seed across the two conditions. Detailed
results distinguish recorded-coefficient conformity, solver status and
certified bounds from nutritional validation.

The separate equal-time campaign uses ten seconds of search for each GA run
and MILP attempt. GA generation and stagnation stops are disabled, but all
operators, candidate pools, bounds, and initial populations are unchanged.
Its results are not pooled with the earlier campaign. A final, separate
nutrition-only solve with a 60-second limit diagnoses one regular-profile day. Identical
daily pools and the absence of between-day constraints make its minimum equal
to minimum average daily deviation over five days.

```bash
python -m diet_optimization.experiments.timed_meals --data-root . --output results/controlled-meals-10s-20261210
python -m diet_optimization.analysis.timed_results --run results/controlled-meals-10s-20261210 --prior results/controlled-meals-20261210 --data-root . --output results/timed-analysis-20261210
```

The final command only recalculates saved outputs. It checks the previous
campaign's source hashes, matching initial populations, objective equivalence,
saved food quantities, solver bounds, and temporal stopping. It writes Table
S6 and supporting files without launching any search. The supplied tables
can be inspected without TBCA access. Source verification accepts Git's LF/CRLF
conversion but rejects content changes; input-data hashes remain exact. The configuration is
[controlled-meals-10s.json](configs/controlled-meals-10s.json).

```bash
# Recreate Tables S1–S3 and the four manuscript figures, without TBCA access
diet-experiment supplement
diet-experiment figures

# With independently obtained TBCA records
diet-experiment assess
diet-experiment tables
diet-experiment optimize --runs 10 --seed 20260939

# Sensitivity experiments
diet-experiment parameters --runs 10 --seed 20260939
diet-experiment weights --runs 10 --seed 20260941
diet-experiment environment
```

Each command creates a separate directory and JSON summary in `results/`, with its log in `logs/`. Existing runs are not overwritten. Commands are also available as `python -m diet_optimization.experiments ACTION`.

**TBCA nutrient records cannot be redistributed and are not included.** Nutritional recalculation and optimization require obtaining the records independently and preparing the local maps described in [data sources](docs/data.md). The project does not download TBCA or access a TBCA API. Identifiers and the empty map example do not replace the required nutritional data.

## Study and files

The study begins with 150 five-day plans generated with Gemini 3 Flash through chat, covering regular, vegetarian and vegan profiles. Four formulations combine genetic algorithms (GA) or linear programming (LP) with food- or meal-level decisions. Nutrients come from [TBCA](https://www.tbca.net.br/), and environmental coefficients from the [Brazilian food-footprint workbook](https://osf.io/g9d5y/).

| Path | Contents |
| --- | --- |
| `src/diet_optimization/` | Optimization, experiment and analysis code |
| `supplementary/` | Supplementary PDF, Tables S1–S6, nutritional checks, and controlled-study results |
| `diets-base/` and `prompts/` | Input plans and Portuguese generation prompts |
| `optimized-diets/` | Solutions used to calculate food diversity |
| `artifacts/reference/` | Selected solutions, reference tables and manuscript figures |
| `artifacts/results/` | Full aggregate results, settings and retained plans |
| `maps/` and `configs/` | Food identifiers, footprint coefficients and experiment settings |
| `formulations/` | Mathematical descriptions of the four formulations |

The selected LP-Food output is a shared ten-food basket without meal assignments, reported separately from meal plans. New food-level runs use the matching profile's candidates. Selected outputs, repeated runs and sensitivity scenarios remain separate collections. See [result definitions](docs/results.md). These are computational research outputs, not dietary prescriptions.

## Citation

Use [CITATION.cff](CITATION.cff) to cite this implementation. Publication details for the associated manuscript will be added when available.

```bibtex
@misc{daSilva2026DietOptimizationCode,
  author = {da Silva, Thalyson G. N. and de Oliveira, Thiago Q. and de Campos, Gustavo A. L. and Júnior, Bonfim A. and Barros, Ana L. B. P.},
  title = {Code for Optimizing LLM-Generated Diets for Sustainability},
  year = {2026},
  url = {https://github.com/thalyson004/ieee-repository-brazilian-diet-optimization}
}
```

## License

The software is distributed under the [MIT License](LICENSE). This license does not grant rights to third-party data, including TBCA records or the environmental workbook.
