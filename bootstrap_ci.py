#!/usr/bin/env python3
"""Paired sentence-level bootstrap for grammar benchmark rows (#518).

Given one or two systems scored over the same sentences, resample
sentences with replacement (fixed seed), recompute precision, recall
and F0.5 from the per-sentence (tp, fp, fn) counts on each replicate,
and report the 95% percentile confidence interval of each metric and of
the paired difference (system A - system B). The paired difference uses
the same resampled sentence indices for both systems, so the interval
reflects that the systems were measured on identical sentences.

Inputs are either a gold TSV plus decoded system files (scored with
gold_score.py's strict span scorer), or per-sentence counts written by
`gold_score.py --counts COUNTS.json` (strict span) or
`m2_type_attribution.py --counts COUNTS.json` (official M2 matching):

    python3 bootstrap_ci.py --gold data/grammar/de.heldout.tsv \\
        --system-a decoded-a.txt --system-b decoded-b.txt \\
        --label-a current --label-b candidate --out ci.json

    python3 bootstrap_ci.py --counts-a counts-a.json --counts-b counts-b.json

    # attach the system-A ci block to a benchmark row JSON (#518)
    python3 bootstrap_ci.py --counts-a counts-a.json \\
        --row-json row.json --row-out row-with-ci.json

The point estimates reproduce gold_score.py to the digit; the interval
is the bootstrap percentile interval over --replicates resamples
(default 10000) with --seed (default 20260102) so every run is
reproducible. Pure standard library: the resampling is deterministic on
every Python 3.
"""
import argparse
import json
import math
import random
import sys
from pathlib import Path

try:
    from gold_score import aggregate, score_corpus
except ImportError:  # executed from another working directory
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from gold_score import aggregate, score_corpus

DEFAULT_SEED = 20260102


def percentile(sorted_values, q):
    """Linear-interpolated percentile of a sorted list, q in [0, 1]."""
    if not sorted_values:
        return 0.0
    pos = q * (len(sorted_values) - 1)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def metrics_from_sums(tp, fp, fn):
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f05 = 1.25 * precision * recall / (0.25 * precision + recall) if (precision + recall) else 0.0
    return precision, recall, f05


def bootstrap_counts(counts_a, counts_b=None, replicates=10000, seed=DEFAULT_SEED):
    """Resample sentences with replacement; return draw lists for each metric.

    counts_a and counts_b are lists of [tp, fp, fn]. When counts_b is
    given the same resampled indices drive both systems (paired).
    Counts are packed into one integer per sentence (20 bits per field)
    so the inner loop is one addition per system per draw.
    """
    n = len(counts_a)
    if n == 0:
        raise ValueError("no sentences to resample")
    if counts_b is not None and len(counts_b) != n:
        raise ValueError(f"counts length mismatch: {n} vs {len(counts_b)}")

    shift = 20
    mask = (1 << shift) - 1

    def pack(counts):
        total = sum(c[0] + c[1] + c[2] for c in counts)
        if total > mask:
            raise ValueError(f"edit counts too large to pack: {total} > {mask}")
        return [c[0] + (c[1] << shift) + (c[2] << (2 * shift)) for c in counts]

    packed_a = pack(counts_a)
    packed_b = pack(counts_b) if counts_b is not None else None

    rng = random.Random(seed)
    draws_a = {"precision": [], "recall": [], "f0.5": []}
    draws_b = {"precision": [], "recall": [], "f0.5": []} if counts_b is not None else None
    draws_diff = {"precision": [], "recall": [], "f0.5": []} if counts_b is not None else None

    for _ in range(replicates):
        sa = 0
        sb = 0
        for i in rng.choices(range(n), k=n):
            sa += packed_a[i]
            if packed_b is not None:
                sb += packed_b[i]
        tp = sa & mask
        fp = (sa >> shift) & mask
        fn = sa >> (2 * shift)
        pa, ra, fa = metrics_from_sums(tp, fp, fn)
        draws_a["precision"].append(pa)
        draws_a["recall"].append(ra)
        draws_a["f0.5"].append(fa)
        if packed_b is not None:
            btp = sb & mask
            bfp = (sb >> shift) & mask
            bfn = sb >> (2 * shift)
            pb, rb, fb = metrics_from_sums(btp, bfp, bfn)
            draws_b["precision"].append(pb)
            draws_b["recall"].append(rb)
            draws_b["f0.5"].append(fb)
            draws_diff["precision"].append(pa - pb)
            draws_diff["recall"].append(ra - rb)
            draws_diff["f0.5"].append(fa - fb)

    return draws_a, draws_b, draws_diff


def summarize(draws, alpha):
    """Percentile CI for each metric of one system's draws."""
    out = {}
    for metric, values in draws.items():
        ordered = sorted(values)
        out[metric] = {
            "ci": [round(percentile(ordered, alpha / 2), 4),
                   round(percentile(ordered, 1 - alpha / 2), 4)],
            "bootstrap_mean": round(sum(values) / len(values), 4),
            "bootstrap_sd": round((sum((v - sum(values) / len(values)) ** 2 for v in values)
                                   / max(1, len(values) - 1)) ** 0.5, 4),
        }
    return out


def summarize_difference(draws, alpha):
    out = {}
    for metric, values in draws.items():
        ordered = sorted(values)
        le_zero = sum(1 for v in values if v <= 0)
        ge_zero = sum(1 for v in values if v >= 0)
        p_value = min(1.0, 2.0 * min(le_zero, ge_zero) / len(values))
        out[metric] = {
            "ci": [round(percentile(ordered, alpha / 2), 4),
                   round(percentile(ordered, 1 - alpha / 2), 4)],
            "p_value": round(p_value, 6),
        }
    return out


def system_summary(counts, draws, alpha, label):
    precision, recall, f05 = aggregate(counts)
    summary = summarize(draws, alpha)
    return {
        "label": label,
        "sentences": len(counts),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f0.5": round(f05, 4),
        "precision_ci": summary["precision"]["ci"],
        "recall_ci": summary["recall"]["ci"],
        "f0.5_ci": summary["f0.5"]["ci"],
        "bootstrap": summary,
    }


def ci_block_from_bootstrap(result):
    """Build the row 'ci' block from a bootstrap_ci.py result JSON (#518).

    The block attaches to one measured row (system A) in
    results/grammar.json; check_grammar.py compares it when the frozen row
    carries one.
    """
    system = result["systems"]["a"]
    return {
        "f0.5_ci": list(system["f0.5_ci"]),
        "precision_ci": list(system["precision_ci"]),
        "recall_ci": list(system["recall_ci"]),
        "replicates": result["replicates"],
        "seed": result["seed"],
        "alpha": result.get("alpha", 0.05),
        "method": result.get("method",
                             "paired sentence-level bootstrap, percentile interval"),
    }


def load_counts(path):
    data = json.loads(Path(path).read_text())
    counts = data.get("per_sentence") if isinstance(data, dict) else None
    if counts is None:
        raise SystemExit(f"{path}: no per_sentence counts (expected gold_score.py --counts output)")
    return counts


def counts_from_gold(gold_path, system_path):
    gold = [l.rstrip("\n").split("\t") for l in open(gold_path, encoding="utf-8") if l.strip()]
    system = [l.rstrip("\n") for l in open(system_path, encoding="utf-8")]
    counts, _kept = score_corpus(gold, system)
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gold", default="", help="gold TSV: corrupted<TAB>clean lines")
    ap.add_argument("--system-a", default="", help="decoded sentences for system A")
    ap.add_argument("--system-b", default="", help="decoded sentences for system B (optional)")
    ap.add_argument("--counts-a", default="", help="per-sentence counts JSON for system A")
    ap.add_argument("--counts-b", default="", help="per-sentence counts JSON for system B")
    ap.add_argument("--label-a", default="system-a")
    ap.add_argument("--label-b", default="system-b")
    ap.add_argument("--replicates", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--alpha", type=float, default=0.05)
    ap.add_argument("--out", default="", help="write the result JSON here")
    ap.add_argument("--row-json", default="",
                    help="existing row JSON to attach the ci block to (single system A)")
    ap.add_argument("--row-out", default="",
                    help="write the row JSON with its ci block here (with --row-json)")
    a = ap.parse_args()

    if bool(a.row_json) != bool(a.row_out):
        raise SystemExit("--row-json and --row-out must be given together")

    if a.counts_a:
        counts_a = load_counts(a.counts_a)
    elif a.gold and a.system_a:
        counts_a = counts_from_gold(a.gold, a.system_a)
    else:
        raise SystemExit("give --counts-a or both --gold and --system-a")

    counts_b = None
    if a.counts_b:
        counts_b = load_counts(a.counts_b)
    elif a.system_b:
        if not a.gold:
            raise SystemExit("--system-b needs --gold")
        counts_b = counts_from_gold(a.gold, a.system_b)
    if counts_b is not None and len(counts_b) != len(counts_a):
        raise SystemExit(f"sentence count mismatch: A has {len(counts_a)}, B has {len(counts_b)}")

    draws_a, draws_b, draws_diff = bootstrap_counts(
        counts_a, counts_b, replicates=a.replicates, seed=a.seed)

    result = {
        "method": "paired sentence-level bootstrap, percentile interval",
        "replicates": a.replicates,
        "seed": a.seed,
        "alpha": a.alpha,
        "sentences": len(counts_a),
        "metrics": ["precision", "recall", "f0.5"],
        "systems": {"a": system_summary(counts_a, draws_a, a.alpha, a.label_a)},
    }
    pa, ra, fa = aggregate(counts_a)
    if counts_b is not None:
        result["systems"]["b"] = system_summary(counts_b, draws_b, a.alpha, a.label_b)
        pb, rb, fb = aggregate(counts_b)
        diff = summarize_difference(draws_diff, a.alpha)
        result["difference"] = {
            "definition": "a - b",
            "precision": {"estimate": round(pa - pb, 4), **diff["precision"]},
            "recall": {"estimate": round(ra - rb, 4), **diff["recall"]},
            "f0.5": {"estimate": round(fa - fb, 4), **diff["f0.5"]},
        }
    text = json.dumps(result, indent=1)
    print(text)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    if a.row_json:
        if counts_b is not None:
            raise SystemExit("--row-json attaches system A's ci block; "
                             "do not pass a second system")
        row = json.loads(Path(a.row_json).read_text(encoding="utf-8"))
        row["ci"] = ci_block_from_bootstrap(result)
        Path(a.row_out).write_text(json.dumps(row, indent=1) + "\n",
                                   encoding="utf-8")


if __name__ == "__main__":
    main()
