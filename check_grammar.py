#!/usr/bin/env python3
"""Compare a fresh grammar benchmark row with the frozen row in
results/grammar.json (#518).

Checks, and exits 1 on any drift:
- protocol/identity fields: lang, model_repo, artifact_sha256, slice,
  sentences, rounds, min_confidence, scorer (exact match);
- point estimates: precision, recall, f0.5 within --tolerance (default 0.005);
- CI block: when the frozen row carries "ci", the fresh row must carry a
  valid "ci" block with the same replicates, seed, alpha and method; each
  bound (f0.5_ci and optional precision_ci / recall_ci) must be within
  --ci-tolerance (default: --tolerance). A fresh row may carry a ci block
  when the frozen row has none, but it must be well formed.

Row ci block schema (also stated in results/grammar.json notes):

    "ci": {
      "f0.5_ci": [lo, hi],          # required, 95% percentile interval
      "precision_ci": [lo, hi],     # optional
      "recall_ci": [lo, hi],        # optional
      "replicates": 10000,          # required
      "seed": 20260102,             # required
      "alpha": 0.05,                # optional
      "method": "paired sentence-level bootstrap, percentile interval"  # optional
    }

Usage:
  python3 check_grammar.py fresh-row.json --frozen results/grammar.json \\
      --row de_gate [--tolerance 0.005] [--ci-tolerance 0.01]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
METRIC_KEYS = ("precision", "recall", "f0.5")
PROTOCOL_KEYS = ("lang", "model_repo", "artifact_sha256", "slice", "sentences",
                 "rounds", "min_confidence", "scorer")
CI_BOUND_KEYS = ("f0.5_ci", "precision_ci", "recall_ci")
CI_META_KEYS = ("replicates", "seed", "alpha", "method")


def _is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate_ci(ci):
    """Return a list of structural errors for a row 'ci' block."""
    errors = []
    if not isinstance(ci, dict):
        return ["ci: expected an object"]
    if "f0.5_ci" not in ci:
        errors.append("ci: missing f0.5_ci")
    for key in CI_BOUND_KEYS:
        if key not in ci:
            continue
        bounds = ci[key]
        if (not isinstance(bounds, (list, tuple)) or len(bounds) != 2
                or not all(_is_number(v) for v in bounds)):
            errors.append(f"ci.{key}: expected [lo, hi] numbers")
            continue
        lo, hi = bounds
        if lo > hi:
            errors.append(f"ci.{key}: lower bound {lo} > upper bound {hi}")
        if lo < 0 or hi > 1:
            errors.append(f"ci.{key}: bounds outside [0, 1]")
    for key in ("replicates", "seed"):
        if key not in ci:
            errors.append(f"ci: missing {key}")
        elif not _is_int(ci[key]):
            errors.append(f"ci.{key}: expected an integer")
    if _is_int(ci.get("replicates")) and ci["replicates"] <= 0:
        errors.append("ci.replicates: must be positive")
    if "alpha" in ci:
        if not _is_number(ci["alpha"]) or not (0 < ci["alpha"] < 1):
            errors.append("ci.alpha: expected a number in (0, 1)")
    if "method" in ci:
        if not isinstance(ci["method"], str) or not ci["method"].strip():
            errors.append("ci.method: expected a non-empty string")
    return errors


def compare_rows(fresh, frozen, tolerance=0.005, ci_tolerance=None):
    """Return a list of drift messages (empty when the fresh row matches)."""
    if ci_tolerance is None:
        ci_tolerance = tolerance
    drift = []
    for key in PROTOCOL_KEYS:
        if key not in frozen:
            continue
        if key not in fresh:
            drift.append(f"{key}: missing from fresh row")
            continue
        fv, gv = fresh[key], frozen[key]
        if _is_number(fv) and _is_number(gv):
            if abs(float(fv) - float(gv)) > 1e-9:
                drift.append(f"{key}: measured {fv} vs frozen {gv}")
        elif fv != gv:
            drift.append(f"{key}: measured {fv} vs frozen {gv}")
    for key in METRIC_KEYS:
        if key not in frozen:
            continue
        if key not in fresh or not _is_number(fresh[key]):
            drift.append(f"{key}: missing or non-numeric in fresh row")
            continue
        if abs(fresh[key] - frozen[key]) > tolerance:
            drift.append(
                f"{key}: measured {fresh[key]} vs frozen {frozen[key]} "
                f"(tolerance {tolerance})")

    frozen_ci = frozen.get("ci")
    fresh_ci = fresh.get("ci")
    if frozen_ci is not None:
        frozen_errors = validate_ci(frozen_ci)
        drift.extend(f"frozen {e}" for e in frozen_errors)
        if fresh_ci is None:
            drift.append("ci: missing from fresh row")
        else:
            fresh_errors = validate_ci(fresh_ci)
            drift.extend(fresh_errors)
            if not frozen_errors and not fresh_errors:
                for key in CI_META_KEYS:
                    if key not in frozen_ci:
                        continue
                    if key not in fresh_ci:
                        drift.append(f"ci.{key}: missing from fresh row")
                    elif fresh_ci[key] != frozen_ci[key]:
                        drift.append(
                            f"ci.{key}: measured {fresh_ci[key]} vs frozen "
                            f"{frozen_ci[key]}")
                for key in CI_BOUND_KEYS:
                    if key not in frozen_ci:
                        continue
                    if key not in fresh_ci:
                        drift.append(f"ci.{key}: missing from fresh row")
                        continue
                    f_lo, f_hi = fresh_ci[key]
                    g_lo, g_hi = frozen_ci[key]
                    if (abs(f_lo - g_lo) > ci_tolerance
                            or abs(f_hi - g_hi) > ci_tolerance):
                        drift.append(
                            f"ci.{key}: measured [{f_lo}, {f_hi}] vs frozen "
                            f"[{g_lo}, {g_hi}] (tolerance {ci_tolerance})")
    elif fresh_ci is not None:
        drift.extend(validate_ci(fresh_ci))
    return drift


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("fresh", help="fresh row JSON from grammar_bench.py")
    ap.add_argument("--frozen", default=str(HERE / "results/grammar.json"))
    ap.add_argument("--row", required=True,
                    help="row key in the frozen results, e.g. de_gate or en_serving")
    ap.add_argument("--tolerance", type=float, default=0.005,
                    help="point-estimate tolerance (default 0.005)")
    ap.add_argument("--ci-tolerance", type=float, default=None,
                    help="CI bound tolerance (default: --tolerance)")
    args = ap.parse_args()

    fresh = json.loads(Path(args.fresh).read_text(encoding="utf-8"))
    frozen_all = json.loads(Path(args.frozen).read_text(encoding="utf-8"))
    rows = frozen_all.get("rows", {})
    if args.row not in rows:
        raise SystemExit(f"frozen results have no row {args.row!r}")
    drift = compare_rows(fresh, rows[args.row], tolerance=args.tolerance,
                         ci_tolerance=args.ci_tolerance)
    if drift:
        print("DRIFT:\n  " + "\n  ".join(drift), file=sys.stderr)
        raise SystemExit(1)
    print(f"OK: {args.row} within tolerance of the frozen row")


if __name__ == "__main__":
    main()
