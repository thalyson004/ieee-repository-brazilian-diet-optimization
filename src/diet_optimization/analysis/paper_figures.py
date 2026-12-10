"""Generate the article figures from published aggregate results and diet plans."""
from pathlib import Path
from collections import defaultdict
import argparse
import csv
import json
import statistics
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

PROJECT = Path(__file__).resolve().parents[3]
DATA = PROJECT / "artifacts/results"
DEST = PROJECT / "results/figures"
PROFILES = [("Regular", "Regular", "Reg"), ("Vegetariana", "Vegetarian", "Vgt"), ("Vegana", "Vegan", "Vgn")]
METHODS = ["Base", "GA-Food", "GA-Meal", "LP-Meal"]
COLORS = ["#8da0cb", "#66c2a5", "#fc8d62", "#a6d854"]
DPI = 300
HEATMAP_CANVAS = [10, 7]


def heatmap_data(rows):
    """Select up to five observed deficits/excesses in the nine optimized plans."""
    from diet_optimization.analysis.plan_assessment import NUTRIENT_EN
    records = [r for r in rows if r["collection"] == "selected" and r["method"] in METHODS]
    lookup = {(r["method"], r["profile"], r["direction"], r["nutrient"]): r for r in records}
    scores = defaultdict(list)
    for row in records:
        if row["method"] != "Base":
            scores[(row["direction"], row["nutrient"])].append(
                float(row["mean_relative_violation_pct_when_violated"]) * int(row["violating_days"]) / int(row["days"]))
    columns = []
    for direction in ("lower", "upper"):
        ordered = sorted((k for k in scores if k[0] == direction and statistics.mean(scores[k]) > 0),
                         key=lambda k: (-statistics.mean(scores[k]), NUTRIENT_EN[k[1]]))[:5]
        if any(len(scores[k]) != 9 for k in ordered):
            raise ValueError("Expected nine selected solutions for every criterion")
        columns.extend({"direction": direction, "nutrient": nutrient,
                        "label": NUTRIENT_EN[nutrient], "selection_mean_pct": statistics.mean(scores[(direction, nutrient)])}
                       for direction, nutrient in ordered)
    if not columns:
        raise ValueError("No positive bound violations to plot")
    values, complete, cells, labels = [], [], [], []
    for method in METHODS:
        for _, profile, _ in PROFILES:
            labels.append(f"{method} ({profile})")
            row_values, row_complete = [], []
            for column in columns:
                record = lookup[(method, profile, column["direction"], column["nutrient"])]
                value = float(record["mean_relative_violation_pct_when_violated"]) * int(record["violating_days"]) / int(record["days"])
                covered = int(record["complete_days"]) == int(record["days"])
                row_values.append(value)
                row_complete.append(covered)
                cells.append({"method": method, "profile": profile, "direction": column["direction"],
                              "nutrient": column["nutrient"], "nutrient_en": column["label"],
                              "bound": float(record["target"]), "days": int(record["days"]),
                              "complete_days": int(record["complete_days"]),
                              "violating_days": int(record["violating_days"]), "mean_daily_relative_violation_pct": value})
            values.append(row_values)
            complete.append(row_complete)
    return {"rows": labels, "columns": columns, "values": values, "complete": complete,
            "selection": "Mean daily relative violation across nine selected meal-based optimized plans; base plans and LP-Food do not determine the selection.",
            "omitted_zero_criteria": {direction: [NUTRIENT_EN[k[1]] for k in scores
                                                  if k[0] == direction and statistics.mean(scores[k]) == 0]
                                      for direction in ("lower", "upper")},
            "zero_cells": "Blank; no calculated deviation in the displayed direction.",
            "coverage": "Recorded in the cell CSV and supplementary assessment, not marked with symbols in the figure."}, cells


def render_heatmap(input_file=None, dest=DEST, csv_dest=None):
    dest.mkdir(parents=True, exist_ok=True)
    with (input_file or DATA / "nutrient-violations.csv").open(encoding="utf-8-sig") as stream:
        data, cells = heatmap_data(list(csv.DictReader(stream)))
    annotations = []
    for values in data["values"]:
        annotations.append(["" if value == 0 else "<0.1" if value < 0.1 else f"{value:.1f}" for value in values])
    fig, ax = plt.subplots(figsize=HEATMAP_CANVAS)
    sns.heatmap(pd.DataFrame(data["values"], index=data["rows"], columns=[c["label"] for c in data["columns"]]),
                annot=np.array(annotations), fmt="", cmap="YlOrRd", vmin=0, vmax=100,
                mask=np.array(data["values"]) == 0,
                linewidths=0.5, linecolor="#e5e5e5", ax=ax,
                cbar_kws={"label": "Mean daily deviation (%)", "ticks": [0, 20, 40, 60, 80, 100]},
                annot_kws={"fontsize": 14})
    # Cell borders provide the grid; the theme grid would draw crosses in masked cells.
    ax.grid(False)
    n_lower = sum(c["direction"] == "lower" for c in data["columns"])
    ax.axvline(n_lower, color="black", linewidth=1.5)
    ax.text(n_lower / 2, -0.25, "Deficits", ha="center", va="bottom", fontsize=16)
    ax.text((n_lower + len(data["columns"])) / 2, -0.25, "Excesses", ha="center", va="bottom", fontsize=16)
    ax.set_xticklabels(ax.get_xticklabels(), rotation=60, ha="right", fontsize=14)
    ax.set_yticklabels(ax.get_yticklabels(), fontsize=14)
    fig.tight_layout()
    name = "heatmap_adequacao_nutricional"
    vector_dest = dest
    vector_dest.mkdir(parents=True, exist_ok=True)
    for extension in ("png", "pdf", "svg"):
        folder = dest if extension == "png" else vector_dest
        fig.savefig(folder / f"{name}.{extension}", dpi=DPI, bbox_inches="tight")
    plt.close(fig)
    with (csv_dest or dest / "heatmap-values.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(cells[0]))
        writer.writeheader()
        writer.writerows(cells)
    return data


def annotate(ax, fmt=".0f"):
    """Place numeric labels above the bars."""
    for patch in [bar for container in ax.containers for bar in container]:
        height = patch.get_height()
        if height > 0:
            ax.text(patch.get_x() + patch.get_width() / 2, height,
                    f"{height:{fmt}}", ha="center", va="bottom",
                    fontsize=14, rotation=60)


def save(fig, name):
    fig.tight_layout()
    for extension in ("png", "pdf", "svg"):
        fig.savefig(DEST / Path(name).with_suffix("." + extension), dpi=DPI, bbox_inches="tight")
    plt.close(fig)


def main(argv=None):
    global DEST
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--heatmap-only", action="store_true")
    parser.add_argument("--input", type=Path, default=DATA / "nutrient-violations.csv")
    parser.add_argument("--output", type=Path, default=DEST)
    args = parser.parse_args(argv)
    DEST = args.output.resolve()
    DEST.mkdir(parents=True, exist_ok=True)
    plt.rcdefaults()
    plt.rcParams.update({"figure.dpi": 150, "savefig.dpi": 300, "font.size": 16,
                         "axes.titlesize": 16, "axes.labelsize": 16,
                         "xtick.labelsize": 14, "ytick.labelsize": 14,
                         "legend.fontsize": 14})
    sns.set_style("whitegrid")
    if args.heatmap_only:
        metadata_dest = DEST
        metadata_dest.mkdir(parents=True, exist_ok=True)
        data = render_heatmap(args.input, args.output, metadata_dest / "heatmap-values.csv")
        (metadata_dest / "heatmap-metadata.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"Heatmap: {args.output}; cell values and metadata: {metadata_dest}")
        return
    with (PROJECT / "artifacts/reference/reference-tables/tabela_consolidada.csv").open(encoding="utf-8-sig") as stream:
        table = {(r["Dieta"], r["Nutriente"]): r for r in csv.DictReader(stream)}
    x = np.arange(len(PROFILES))
    width = 0.15
    figure_data = {}
    for field, name, ylabel, legend in [
        ("Pegada de Carbono", "pegada_carbono_comparativo.png", "Carbon Footprint (gCO2eq/day)", "upper right"),
        ("Energia", "adequacao_energetica_comparativo.png", "Energy (kcal/day)", "lower left"),
    ]:
        fig, ax = plt.subplots(figsize=(10, 5))
        maximum = 0
        series = {}
        if field == "Energia":
            ax.axhline(2000, color="red", linestyle="--", linewidth=1.2, label="Goal (2000 kcal)")
            ax.axhspan(1900, 2100, alpha=0.1, color="red", label="Range ±5%")
        for index, method in enumerate(METHODS):
            values = [float(table[(profile, field)][method]) for profile, _, _ in PROFILES]
            series[method] = values
            maximum = max(maximum, *values)
            ax.bar(x + index * width, values, width, label=method, color=COLORS[index])
        ax.set_ylabel(ylabel)
        ax.set_xticks(x + width * (len(METHODS) - 1) / 2)
        ax.set_xticklabels([label for _, label, _ in PROFILES])
        ax.set_ylim(0, maximum * 1.15)
        ax.legend(loc=legend)
        ax.grid(axis="y", alpha=0.3)
        annotate(ax)
        figure_data[name] = series
        save(fig, name)

    means = {}
    for key, _, _ in PROFILES:
        for method, folder in [
            ("Base", "diets-base"), ("GA-Food", "optimized-diets/ag-alimentos"),
            ("GA-Meal", "optimized-diets/ag-refeicoes"), ("LP-Meal", "optimized-diets/pl-refeicoes"),
        ]:
            suffix = {"Regular": "regular", "Vegetariana": "vegetariana", "Vegana": "vegana"}[key]
            name = ("dietas-" if method == "Base" else "otimizada-dietas-") + suffix + ".json"
            plans = json.loads((PROJECT / folder / name).read_text(encoding="utf-8"))
            counts = [len({food["alimento"] for meals in plan.values() for items in meals.values() for food in items}) for plan in plans]
            means[(key, method)] = sum(counts) / len(counts)
    fig, ax = plt.subplots(figsize=(10, 5))
    diversity = {}
    for index, method in enumerate(METHODS):
        values = [means[(p, method)] for p, _, _ in PROFILES]
        diversity[method] = values
        ax.bar(x + index * width, values, width, label=method, color=COLORS[index])
    ax.set_xticks(x + width * (len(METHODS) - 1) / 2)
    ax.set_xticklabels([label for _, label, _ in PROFILES])
    ax.set_ylabel("Mean Unique Foods")
    ax.set_ylim(0, max(means.values()) * 1.15)
    ax.legend(loc="lower left", fontsize=12)
    ax.grid(axis="y", alpha=0.3)
    annotate(ax, ".1f")
    figure_data["diversidade_alimentar.png"] = diversity
    save(fig, "diversidade_alimentar.png")

    figure_data["heatmap_adequacao_nutricional.png"] = render_heatmap(args.input, DEST)
    from PIL import Image
    report = {
        "theme": "whitegrid",
        "font_family": plt.rcParams["font.family"],
        "resolved_font_name": matplotlib.font_manager.FontProperties().get_name(),
        "font_size": plt.rcParams["font.size"],
        "axes_label_size": plt.rcParams["axes.labelsize"],
        "legend_font_size": plt.rcParams["legend.fontsize"],
        "annotation_font_size": 14, "annotation_rotation": 60,
        "grid": "both axes", "dpi": DPI, "bar_canvas_inches": [10, 5],
        "heatmap_canvas_inches": HEATMAP_CANVAS,
        "heatmap_annotation_font_size": 14, "heatmap_colormap": "YlOrRd",
        "heatmap_no_violation_cells": "blank", "heatmap_coverage_symbols": False,
        "heatmap_manuscript_format": "png",
        "heatmap_formats": ["png", "pdf", "svg"],
        "legend_locations": {"carbon": "upper right", "energy": "lower left", "diversity": "lower left"},
        "files": {}, "data": figure_data,
    }
    for name in figure_data:
        with Image.open(DEST / name) as image:
            report["files"][name] = {"pixels": list(image.size), "dpi": list(image.info["dpi"])}
    (DEST / "figure-data.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("Generated four article figures at 300 dpi, with numerical annotations.")


if __name__ == "__main__":
    main()
