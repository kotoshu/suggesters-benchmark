#!/usr/bin/env python3
"""Compare a fresh suggest-benchmark report with the frozen numbers
(results/suggest-en.json) and exit 1 when any metric drifts beyond
--tolerance. Used by the CI benchmark job (#424)."""
import argparse
import json
import sys
from pathlib import Path


def compare(report, frozen, tolerance):
    drift = []
    for engine, classes in frozen["engines"].items():
        for klass, metrics in classes.items():
            got = report.get("engines", {}).get(engine, {}).get(klass)
            if got is None:
                drift.append(f"{engine}/{klass}: missing from report")
                continue
            for key in ("top1", "top3", "top5"):
                if abs(got.get(key, -1) - metrics[key]) > tolerance:
                    drift.append(f"{engine}/{klass}/{key}: measured {got.get(key)} "
                                 f"vs frozen {metrics[key]}")
    return drift


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report")
    ap.add_argument("--frozen", default="results/suggest-en.json")
    ap.add_argument("--tolerance", type=float, default=0.01)
    args = ap.parse_args()
    report = json.loads(Path(args.report).read_text())
    frozen = json.loads(Path(args.frozen).read_text())
    drift = compare(report, frozen, args.tolerance)
    if drift:
        print("DRIFT:\n  " + "\n  ".join(drift), file=sys.stderr)
        sys.exit(1)
    print("OK: suggestion report within tolerance of the frozen numbers")


if __name__ == "__main__":
    main()
