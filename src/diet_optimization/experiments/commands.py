"""Run the article experiments and save results and logs."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ACTIONS = ("supplement", "figures", "assess", "tables", "optimize", "parameters", "weights", "environment")


def commands_for(action, workspace, runs=10, seed=20260939, selected_maps=None, repeated_maps=None):
    prefix = [sys.executable, "-m"]
    if action == "supplement":
        return [prefix + ["diet_optimization.analysis.summary_tables", "--output", str(workspace / "tables")]]
    if action == "figures":
        return [prefix + ["diet_optimization.analysis.paper_figures", "--output", str(workspace / "figures")]]
    if action == "assess":
        command = prefix + ["diet_optimization.analysis.plan_assessment", "--output", str(workspace / "assessment")]
        for flag, path in (("--selected-maps", selected_maps), ("--replication-maps", repeated_maps)):
            if path is not None:
                command += [flag, str(path)]
        return [command]
    if action in ("tables", "optimize"):
        return [prefix + ["diet_optimization.experiments.runner", "--mode", "supplied" if action == "tables" else "rerun",
                          "--runs", str(runs), "--seed", str(seed), "--output-dir", str(workspace / "output")]]
    modules = {"parameters": "parameter_sensitivity", "weights": "weight_sensitivity", "environment": "environmental_sensitivity"}
    if action not in modules:
        raise ValueError(f"Unknown experiment: {action}")
    command = prefix + ["diet_optimization.experiments." + modules[action], "--output-dir", str(workspace / "output")]
    if action != "environment":
        command += ["--runs", str(runs), "--seed", str(seed)]
    return [command]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--selected-maps", type=Path)
    parser.add_argument("--repeated-maps", type=Path)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    seed = args.seed if args.seed is not None else 20260941 if args.action == "weights" else 20260939
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + "_" + uuid4().hex[:8]
    results = PROJECT_ROOT / "results"
    logs = PROJECT_ROOT / "logs"
    workspace = results / f"{args.action}_{run_id}"
    workspace.mkdir(parents=True, exist_ok=False)
    logs.mkdir(parents=True, exist_ok=True)
    log_path = logs / f"{args.action}_{run_id}.log"
    commands = commands_for(args.action, workspace, args.runs, seed, args.selected_maps, args.repeated_maps)
    started = time.perf_counter()
    status, error = "completed", None
    environment = os.environ.copy()
    environment["PYTHONIOENCODING"] = "utf-8"
    with log_path.open("x", encoding="utf-8") as log:
        try:
            for command in commands:
                log.write("$ " + subprocess.list2cmdline(command) + "\n")
                child = subprocess.Popen(command, cwd=PROJECT_ROOT, env=environment, stdout=subprocess.PIPE,
                                         stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
                for line in child.stdout:
                    print(line, end="")
                    log.write(line)
                if child.wait():
                    raise RuntimeError(f"Experiment command failed with exit code {child.returncode}")
        except Exception as exc:
            status, error = "failed", str(exc)
            log.write(error + "\n")
    manifest = {"experiment": args.action, "status": status, "run_id": run_id,
                "duration_seconds": time.perf_counter() - started,
                "runs": args.runs if args.action in ("optimize", "parameters", "weights") else None,
                "seed": seed if args.action in ("optimize", "parameters", "weights") else None,
                "output": str(workspace.relative_to(PROJECT_ROOT)),
                "log": str(log_path.relative_to(PROJECT_ROOT)), "commands": commands, "error": error}
    summary = results / f"{args.action}_{run_id}.json"
    with summary.open("x", encoding="utf-8") as stream:
        json.dump(manifest, stream, indent=2)
        stream.write("\n")
    print(f"Results: {summary}\nLog: {log_path}")
    if status != "completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
