# Data sources and preparation

## Plans and correspondences

`diets-base/` contains 50 five-day plans for each regular, vegetarian and vegan profile. Food quantities are in grams. Gemini 3 Flash generated the plans through chat using the Portuguese templates in `prompts/`. Optimization begins with these supplied plans, separately from chat generation.

[maps/food-identifiers.csv](../maps/food-identifiers.csv) links 300 food labels to the TBCA codes used in the selected and repeated-run collections. It also gives environmental lookup labels and preparation terms. Select the appropriate code column rather than mixing the two collections.

Prepared foods are matched directly to prepared-food records. Missing nutritional fields contribute zero in the implemented totals and are flagged in the assessment. [Supplementary Material](../supplementary/supplementary-material.pdf) describes the nutritional assessment and food correspondences in Sections 1 and 3.

## Required local inputs

TBCA nutrient records and partial extracts cannot be redistributed. Researchers must obtain the relevant values independently from [TBCA](https://www.tbca.net.br/) and prepare:

1. `maps/base/mapa-sustentavel-nome.json`: source food name to intermediate food name.
2. `maps/base/mapa-nome-tbca.json`: intermediate name to TBCA code.
3. `maps/derived/mapa-sustentavel-tbca.json`: source food name to TBCA code.
4. `maps/base/mapa-tbca-completo.json`: independently obtained nutrient values per 100 g, keyed by TBCA code, in a `nutrientes` object.

The first two name maps may use the source labels as intermediate names. The composed map must use the appropriate code from the correspondence table. [local-nutrient-map-example.json](../maps/local-nutrient-map-example.json) describes the nutrient-map structure using null placeholders. These placeholders are not executable nutrient values.

For selected-output reconstruction, place the corresponding files under `artifacts/reference/table-input-maps/`, retaining their `base/` and `derived/` subdirectories. Repeated-run calculations use `maps/`. The matching environmental coefficients are supplied as `base/mapa-sustentavel-pegadas.json` in both locations. They originate from the [POF food-footprint workbook](https://osf.io/g9d5y/).

Alternative local map directories can be selected when assessing retained plans:

```bash
diet-experiment assess --selected-maps /path/to/selected-maps --repeated-maps /path/to/repeated-maps
```

The project does not download TBCA or access a TBCA API. Replacing TBCA with another composition database changes the experiment. Obtaining the same records is necessary for full numerical reproduction.

## What can be reproduced without TBCA

`diet-experiment supplement` exports Tables S1–S3 from the published aggregate results. `diet-experiment figures` uses those results and food quantities to recreate the manuscript figures. Neither command recalculates nutrient composition or runs the optimizers.
