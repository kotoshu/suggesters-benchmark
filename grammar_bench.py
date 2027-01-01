#!/usr/bin/env python3
"""Grammar correction benchmark lane (#429).

Decodes a pinned input slice with a published kotoshu grammar model
through the gem's serving path and scores it with the protocol's scorer.

    # German: strict span scorer over the 1,500 held-out corruption pairs
    # in data/grammar/de.heldout.tsv (gate: 4 rounds, MIN_CONFIDENCE 0.0)
    python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0

    # English: official CoNLL-14 test data and the official M2 scorer
    # (not redistributed here; supply your own copies)
    python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
        --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
        --rounds 4 --min-confidence 0.0

Requirements: Ruby, `gem install kotoshu onnxruntime` (kotoshu 1.0.24 or
newer). The model files are fetched from
https://huggingface.co/kotoshu/grammar-<lang> into grammar_models/
(override GRAMMAR_MODEL_DIR, or point --model-dir at an existing copy).

--min-confidence serving (the default) leaves MIN_CONFIDENCE unset so the
artifact's serving.json min_confidence applies: that is the calibrated
serving row (with any sentence-level accept_head enabled in serving.json).
--min-confidence 0.0 is the gate protocol: the tagger alone, with any
accept_head disabled (ACCEPT_HEAD=0).

Per-release rows and CI (#518): --decoded-out saves the decoded sentences,
--counts saves gold_score.py per-sentence counts (de), and --ci-json attaches
the ci block from a bootstrap_ci.py result to the row JSON. --compare checks
the fresh row against the frozen row with check_grammar.py (protocol fields,
point estimates, and the ci block when the frozen row carries one).

Exit status is 1 when --compare finds a row outside --tolerance.
"""
import argparse
import hashlib
import json
import os
import re
import resource
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import check_grammar
from bootstrap_ci import ci_block_from_bootstrap

HERE = Path(__file__).resolve().parent
HF = "https://huggingface.co"
MODEL_FILES = [
    "gec-tagger.int8.onnx", "labels.json", "pieces.json", "charsmap.json",
    "vocab.json", "merges.txt", "serving.json", "accept_head.json",
    "prefix_space",
]
REQUIRED = ("gec-tagger.int8.onnx", "labels.json")
DE_SLICE = HERE / "data/grammar/de.heldout.tsv"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_model(repo, dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name in MODEL_FILES:
        p = dest / name
        if p.exists():
            continue
        url = f"{HF}/{repo}/resolve/main/{name}"
        req = urllib.request.Request(url, headers={"User-Agent": "kotoshu-grammar-bench"})
        try:
            with urllib.request.urlopen(req, timeout=600) as resp, open(p, "wb") as out:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    out.write(chunk)
        except urllib.error.HTTPError as e:
            if p.exists():
                p.unlink()
            if e.code in (401, 404) and name not in REQUIRED:
                continue
            raise
    for name in REQUIRED:
        if not (dest / name).exists():
            raise SystemExit(f"model file missing: {dest / name}")
    return dest


def read_sources(lang, args):
    if lang == "de":
        path = Path(args.slice or DE_SLICE)
        lines = [l.rstrip("\n").split("\t")[0] for l in open(path, encoding="utf-8") if l.strip()]
    else:
        if not args.conll14_dir:
            raise SystemExit("--conll14-dir with conll14_sources.txt and "
                             "official-2014.combined.m2 is required for en")
        path = Path(args.conll14_dir) / "conll14_sources.txt"
        lines = [l.rstrip("\n") for l in open(path, encoding="utf-8") if l.strip()]
    return lines[: args.max] if args.max else lines


def percentile(sorted_values, q):
    """Linear-interpolated percentile, q in [0, 1] (same rule as bootstrap_ci)."""
    if not sorted_values:
        return 0.0
    pos = q * (len(sorted_values) - 1)
    lo = int(pos // 1)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def gate_decodes_model_only(min_confidence):
    """Gate rows (explicit MIN_CONFIDENCE 0.0) decode the tagger alone: a
    sentence-level accept head enabled in serving.json is disabled through
    ACCEPT_HEAD=0. Serving rows (and other explicit floors) keep the
    artifact's serving configuration."""
    if min_confidence == "serving":
        return False
    return float(min_confidence) == 0.0


def decode(model_dir, sources, rounds, min_confidence, decoded_out=""):
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "sources.txt"
        out = Path(td) / "decoded.txt"
        timings_path = Path(td) / "timings.txt"
        src.write_text("\n".join(sources) + "\n", encoding="utf-8")
        env = dict(os.environ, ROUNDS=str(rounds), TIMINGS_OUT=str(timings_path))
        env.pop("MIN_CONFIDENCE", None)
        env.pop("ACCEPT_HEAD", None)
        if min_confidence != "serving":
            env["MIN_CONFIDENCE"] = str(min_confidence)
        if gate_decodes_model_only(min_confidence):
            env["ACCEPT_HEAD"] = "0"
        t0 = time.monotonic()
        proc = subprocess.run(
            ["ruby", str(HERE / "grammar_decode.rb"), str(model_dir), str(src), str(out)],
            env=env, text=True, capture_output=True)
        elapsed = time.monotonic() - t0
        if proc.returncode != 0:
            raise SystemExit(f"decode failed ({proc.returncode}):\n{proc.stderr[-3000:]}")
        decoded = out.read_text(encoding="utf-8")
        timings = ([float(x) for x in timings_path.read_text().split()]
                   if timings_path.exists() else [])
    if decoded_out:
        Path(decoded_out).write_text(decoded, encoding="utf-8")
    peak_kb = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    # ru_maxrss is KiB on Linux and bytes on macOS
    peak_mb = peak_kb / (1024 * 1024) if sys.platform == "darwin" else peak_kb / 1024
    return decoded, elapsed, peak_mb, timings


def score_de(decoded, limit=0, counts_out=""):
    gold_lines = [l for l in open(DE_SLICE, encoding="utf-8") if l.strip()]
    if limit:
        gold_lines = gold_lines[:limit]
    with tempfile.TemporaryDirectory() as td:
        sys_out = Path(td) / "system.txt"
        sys_out.write_text(decoded, encoding="utf-8")
        gold_tsv = Path(td) / "gold.tsv"
        gold_tsv.write_text("".join(gold_lines), encoding="utf-8")
        cmd = [sys.executable, str(HERE / "gold_score.py"), str(gold_tsv), str(sys_out)]
        if counts_out:
            cmd += ["--counts", str(counts_out)]
        proc = subprocess.run(cmd, text=True, capture_output=True)
        if proc.returncode != 0:
            raise SystemExit(f"gold_score failed:\n{proc.stderr[-2000:]}")
        res = json.loads(proc.stdout.strip().splitlines()[-1])
    res["scorer"] = "strict span scorer (gold_score.py)"
    return res


def score_en(decoded, args):
    if not args.m2scorer or not args.conll14_dir:
        raise SystemExit("--conll14-dir and --m2scorer are required to score en")
    gold_m2 = Path(args.conll14_dir) / "official-2014.combined.m2"
    if not gold_m2.exists():
        raise SystemExit(f"missing official CoNLL-14 gold: {gold_m2}")
    with tempfile.TemporaryDirectory() as td:
        sys_out = Path(td) / "system.txt"
        sys_out.write_text(decoded, encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, args.m2scorer, "--max_unchanged_words", "2",
             str(sys_out), str(gold_m2)],
            text=True, capture_output=True)
        if proc.returncode != 0:
            raise SystemExit(f"m2scorer failed:\n{proc.stderr[-2000:]}")
        out = proc.stdout
    vals = {}
    for key, pat in (("precision", r"Precision\s*:\s*([\d.]+)"),
                     ("recall", r"Recall\s*:\s*([\d.]+)"),
                     ("f0.5", r"F_0\.5\s*:\s*([\d.]+)")):
        m = re.search(pat, out)
        if not m:
            raise SystemExit(f"m2scorer output missing {key}:\n{out[-2000:]}")
        vals[key] = float(m.group(1))
    vals["scorer"] = "official M2 scorer (m2scorer.py, --max_unchanged_words 2)"
    return vals


def compare(result, frozen, tolerance):
    return check_grammar.compare_rows(result, frozen, tolerance=tolerance)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--lang", required=True, choices=["en", "de"])
    ap.add_argument("--model-repo", default="")
    ap.add_argument("--model-dir", default="")
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--min-confidence", default="serving")
    ap.add_argument("--slice", default="")
    ap.add_argument("--conll14-dir", default="")
    ap.add_argument("--m2scorer", default="")
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--json", default="")
    ap.add_argument("--decoded-out", default="",
                    help="save the decoded sentences here (input for "
                         "m2_type_attribution.py on en)")
    ap.add_argument("--counts", default="",
                    help="de: write per-sentence [tp, fp, fn] counts for bootstrap_ci.py")
    ap.add_argument("--ci-json", default="",
                    help="attach the ci block from this bootstrap_ci.py result JSON")
    ap.add_argument("--compare", default="",
                    help="frozen results JSON (results/grammar.json) to check against")
    ap.add_argument("--compare-row", default="",
                    help="row key in the frozen file (default: <lang>_gate or <lang>_serving)")
    ap.add_argument("--tolerance", type=float, default=0.005)
    args = ap.parse_args()

    if args.counts and args.lang != "de":
        raise SystemExit("--counts is for --lang de (gold_score.py counts); for en "
                         "use --decoded-out and run m2_type_attribution.py --counts")
    repo = args.model_repo or f"kotoshu/grammar-{args.lang}"
    if args.model_dir:
        model_dir = Path(args.model_dir)
    else:
        root = Path(os.environ.get("GRAMMAR_MODEL_DIR", HERE / "grammar_models"))
        model_dir = fetch_model(repo, root / repo.split("/")[-1])

    sources = read_sources(args.lang, args)
    decoded, elapsed, peak_mb, timings = decode(
        model_dir, sources, args.rounds, args.min_confidence,
        decoded_out=args.decoded_out)
    metrics = (score_de(decoded, len(sources), counts_out=args.counts)
               if args.lang == "de" else score_en(decoded, args))

    accept_head = None
    if args.min_confidence == "serving":
        serving = json.loads((model_dir / "serving.json").read_text()) if (model_dir / "serving.json").exists() else {}
        mc = serving.get("min_confidence", 0.0)
        head = serving.get("accept_head") or {}
        if head.get("enabled"):
            accept_head = {"enabled": True, "threshold": head.get("threshold")}
            head_path = model_dir / "accept_head.json"
            if head_path.exists():
                accept_head["sha256"] = sha256_file(head_path)
    else:
        mc = float(args.min_confidence)
    model_path = model_dir / "gec-tagger.int8.onnx"
    result = {
        "lang": args.lang,
        "model_repo": repo,
        "artifact_sha256": sha256_file(model_path),
        "artifact_bytes": model_path.stat().st_size,
        "slice": str(DE_SLICE.relative_to(HERE)) if args.lang == "de" and not args.slice else (args.slice or "conll14_sources.txt"),
        "sentences": len(sources),
        "rounds": args.rounds,
        "min_confidence": mc,
        "precision": metrics["precision"],
        "recall": metrics["recall"],
        "f0.5": metrics["f0.5"],
        "scorer": metrics["scorer"],
        "decode_seconds": round(elapsed, 1),
        "ms_per_sentence": round(1000 * elapsed / len(sources), 1),
        "ms_per_sentence_p50": (round(percentile(sorted(timings), 0.5), 1)
                                if timings else None),
        "ms_per_sentence_p95": (round(percentile(sorted(timings), 0.95), 1)
                                if timings else None),
        "peak_rss_mb": round(peak_mb, 1),
    }
    if accept_head is not None:
        result["accept_head"] = accept_head
    if args.ci_json:
        try:
            boot = json.loads(Path(args.ci_json).read_text(encoding="utf-8"))
            result["ci"] = ci_block_from_bootstrap(boot)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            raise SystemExit(f"--ci-json {args.ci_json}: not a bootstrap_ci.py result ({exc})")
        ci_errors = check_grammar.validate_ci(result["ci"])
        if ci_errors:
            raise SystemExit(f"--ci-json {args.ci_json}: invalid ci block: "
                             + "; ".join(ci_errors))
    print(json.dumps(result, indent=1))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1) + "\n")
    if args.compare:
        frozen = json.loads(Path(args.compare).read_text())
        row_name = args.compare_row or f"{args.lang}_{'gate' if mc == 0.0 else 'serving'}"
        if row_name not in frozen.get("rows", {}):
            raise SystemExit(f"frozen results have no row {row_name!r}")
        drift = compare(result, frozen["rows"][row_name], args.tolerance)
        if drift:
            print("DRIFT: " + "; ".join(drift), file=sys.stderr)
            raise SystemExit(1)
        print(f"OK: {row_name} within {args.tolerance} of the frozen numbers")


if __name__ == "__main__":
    main()
