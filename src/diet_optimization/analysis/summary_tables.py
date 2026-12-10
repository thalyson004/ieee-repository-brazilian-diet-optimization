"""Export Tables S1-S3 from the published aggregate results."""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA = PROJECT_ROOT / "artifacts/results"
PROFILES = ("Regular", "Vegetarian", "Vegan")
METHODS = ("GA-Food", "GA-Meal")


def read_csv(name):
    with (DATA / name).open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def ranked_text(rows):
    parts = []
    for row in rows[:3]:
        value = float(row["mean_daily_relative_violation_pct"])
        number = f"{value:.1f}" if value >= 0.1 else f"{value:.3g}"
        marker = "†" if int(row["complete_days"]) < int(row["days"]) else ""
        parts.append(f"{row['nutrient_en']}{marker} ({number}%)")
    return ", ".join(parts) if parts else "None"


def export_tables(output):
    output.mkdir(parents=True, exist_ok=True)
    ranks = read_csv("nutrient-rankings.csv")
    rows = []
    groups = [(profile, method) for profile in PROFILES for method in (*METHODS, "LP-Meal")]
    groups.append(("Regular", "LP-Food"))
    for profile, method in groups:
        record = {"profile": "Shared basket" if method == "LP-Food" else profile, "formulation": method}
        for direction, field in (("lower", "deficits"), ("upper", "excesses")):
            selected = [r for r in ranks if r["collection"] == "selected" and r["profile"] == profile
                        and r["method"] == method and r["direction"] == direction and int(r["rank"]) > 0]
            selected.sort(key=lambda r: int(r["rank"]))
            record[field] = ranked_text(selected)
        rows.append(record)
    write_csv(output / "table-s1-nutrient-deviations.csv", rows)

    metrics = read_csv("run-variability-and-sensitivity.csv")
    lookup = {(r["method"], r["profile"], r["metric"]): r for r in metrics if r["experiment"] == "replication"}
    rows = []
    for method in METHODS:
        for profile in PROFILES:
            record = {"formulation": method, "profile": profile, "n": 10}
            for metric in ("carbon", "energy", "diversity"):
                row = lookup[(method, profile, metric)]
                record[metric + "_mean"] = f"{float(row['mean']):.1f}"
                record[metric + "_sd"] = f"{float(row['sd']):.1f}"
            rows.append(record)
    write_csv(output / "table-s2-repeated-run-results.csv", rows)

    rows = []
    for method in METHODS:
        for profile in PROFILES:
            record = {"formulation": method, "profile": profile, "n_per_scenario": 10}
            for experiment, label in (("hyperparameters", "parameters"), ("weights", "weights")):
                values = [float(r["mean"]) for r in metrics if r["experiment"] == experiment
                          and r["method"] == method and r["profile"] == profile and r["metric"] == "carbon"]
                record[label + "_min_gCO2eq_per_day"] = f"{min(values):.1f}"
                record[label + "_max_gCO2eq_per_day"] = f"{max(values):.1f}"
            rows.append(record)
    write_csv(output / "table-s3-sensitivity-ranges.csv", rows)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(f"Tables S1-S3: {export_tables(args.output)}")


if __name__ == "__main__":
    main()
