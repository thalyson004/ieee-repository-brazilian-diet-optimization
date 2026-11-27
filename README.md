# Optimizing LLM-Generated Diets for Sustainability

Code, diet plans and results for *Optimizing LLM-Generated Diets for Sustainability: A Comparison of Genetic Algorithms and Linear Programming Across Brazilian Dietary Profiles*.

## Supplementary material

The [Supplementary Material (PDF)](supplementary/supplementary-material.pdf) contains the nutritional assessment, repeated-run results, sensitivity analyses, food correspondences and reproduction details accompanying the article.

| Cited item | Contents | Location |
| --- | --- | --- |
| Table S1 | Largest daily nutrient deficits and excesses in the selected outputs | [CSV](supplementary/table-s1-nutrient-deviations.csv) |
| Table S2 | Repeated-run carbon, energy and diversity results, mean and sample SD, ten runs per group | [CSV](supplementary/table-s2-repeated-run-results.csv) |
| Table S3 | Ranges of scenario mean carbon footprints under parameter and weight changes | [CSV](supplementary/table-s3-sensitivity-ranges.csv) |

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

## Install

Python 3.11 or newer is required.

```bash
python -m pip install -e .
```

## Run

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
| `supplementary/` | Supplementary PDF, Tables S1–S3 and joint-conformity and weight-sensitivity CSVs |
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
