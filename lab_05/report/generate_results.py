"""Данные вычислительных экспериментов для отчёта."""
from dataclasses import asdict
import json
from pathlib import Path
import sys

REPORT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(REPORT_DIR.parent / "src"))

from simulation import find_capacities, simulate


def main() -> None:
    target, seed = 300, 42
    run = find_capacities(target, seed)
    first, second = (computer.peak_queue for computer in run.computers)
    capacity_checks = []
    for capacities in ((first, second), (first - 1, second), (first, second - 1)):
        checked = simulate(target, seed, capacities)
        capacity_checks.append({
            "capacities": capacities,
            "losses": [computer.lost for computer in checked.computers],
        })

    series = [find_capacities(target, value) for value in range(100)]
    first_peaks = [run.computers[0].peak_queue for run in series]
    second_peaks = [run.computers[1].peak_queue for run in series]
    data = {
        "target": target,
        "seed": seed,
        "run": asdict(run),
        "capacity_checks": capacity_checks,
        "series": {
            "runs": len(series),
            "first": [min(first_peaks), max(first_peaks)],
            "second": [min(second_peaks), max(second_peaks)],
            "arrivals": sum(run.arrivals for run in series),
            "refused": sum(run.refused for run in series),
        },
    }
    (REPORT_DIR / "results.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
