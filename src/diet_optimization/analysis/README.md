# Analysis modules

| Module | Purpose |
| --- | --- |
| `summary_tables.py` | Tables S1–S3 from the published aggregate results |
| `paper_figures.py` | The four manuscript figures |
| `plan_assessment.py` | Daily and plan-mean nutrient conformity for retained plans |
| `article_outputs.py` | Numerical tables and figures for an optimization workspace |
| `statistics.py` | Nutrient totals and footprint metrics |
| `run_statistics.py` | Summaries across independent optimization runs |
| `controlled_results.py` | Recalculation of the first whole-meal control, Tables S4–S5, and earlier confidence intervals |
| `timed_results.py` | Recalculation of the ten-second follow-up, Table S6, and regular daily diagnosis |

```bash
diet-experiment supplement
diet-experiment figures
diet-experiment assess
```

Tables S1–S3 and the figures can be regenerated without TBCA access. Plan assessment requires independently obtained nutrient maps. See [data sources](../../../docs/data.md) and [result files](../../../docs/results.md).

The two controlled-result modules verify saved experiments without running
optimization. They require the locally obtained composition records for an
independent food-quantity recalculation. Their commands and output files are
documented in the [main README](../../../README.md#run).
