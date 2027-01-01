#!/usr/bin/env python3
"""Generate the known-failures cards for the measured grammar rows (#518).

One card per row in results/grammar.json (en_gate, en_serving, de_gate,
de_serving) plus an index in cards/README.md. Each card shows the measured
row (point estimates and 95% CI when the row carries a "ci" block), the
per-error-type table when results/attribution/<row>.json exists, and honest
placeholders plus the exact commands to compute what is not yet measured.

Usage:
  python3 known_failures.py            # regenerate cards/ from the inputs
  python3 known_failures.py --check    # exit 1 if cards/ is out of date

Inputs:
  results/grammar.json                       frozen measured rows
  results/attribution/<row>.json             m2_type_attribution.py --json output
  cards/examples/<row>.jsonl                 optional redistributable missed
                                             edits (m2_type_attribution.py
                                             --unmatched output); never commit
                                             CoNLL-14 sentence text
  data/grammar/de.heldout.tsv                German held-out slice (CC BY-SA)

Cards are generated artifacts: do not edit them by hand. The tests workflow
runs `known_failures.py --check` so a card cannot drift from its inputs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Prior typed error analysis on record (latest first): the earlier penta
# checkpoint measured 2026-10-03 on official CoNLL-14 gold. It is context for
# the English cards only and is explicitly NOT a measurement of the shipped
# v0.6.0 row. Source: kotoshu/TODO.grammar/13-error-analysis.md.
PRIOR_EN_ANALYSIS = {
    "checkpoint": "penta",
    "measured": "2026-10-03",
    "f0.5": "0.419",
    "gold_edits": 5598,
    "source": "kotoshu/TODO.grammar/13-error-analysis.md",
    "rows": [
        ("Wci", 810, "9%", "15.6%"),
        ("ArtOrDet", 756, "19%", "12.9%"),
        ("Mec", 708, "15%", "12.7%"),
        ("Prep", 589, "21%", "9.9%"),
        ("Nn", 423, "23%", "6.9%"),
        ("SVA", 250, "32%", "3.6%"),
    ],
}


def escape_cell(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def fmt_metric(value):
    if value is None:
        return "not recorded"
    return f"{float(value):.4f}"


def fmt_count(value):
    return f"{int(value):,}"


def shorten(text, limit=160):
    text = text.replace("\n", " ").replace("|", "\\|")
    if len(text) > limit:
        return text[:limit - 1].rstrip() + "..."
    return text


def ci_value(row, key):
    ci = row.get("ci")
    if not isinstance(ci, dict) or key not in ci:
        return None
    bounds = ci[key]
    if (not isinstance(bounds, (list, tuple)) or len(bounds) != 2
            or not all(isinstance(v, (int, float)) and not isinstance(v, bool)
                       for v in bounds)
            or bounds[0] > bounds[1]):
        return None
    return bounds


def ci_note(row):
    ci = row.get("ci")
    if not isinstance(ci, dict):
        return None
    parts = []
    if "replicates" in ci:
        parts.append(f"{ci['replicates']:,} replicates")
    if "seed" in ci:
        parts.append(f"seed {ci['seed']}")
    if "alpha" in ci:
        parts.append(f"alpha {ci['alpha']}")
    if ci.get("method"):
        parts.append(str(ci["method"]))
    return "; ".join(parts) if parts else None


def benchmark_label(row):
    slice_name = row.get("slice", "slice")
    sentences = row.get("sentences")
    if sentences is None:
        return str(slice_name)
    return f"`{slice_name}` ({fmt_count(sentences)})"


def render_score_table(row):
    lines = ["| metric | value | 95% CI |", "|---|---|---|"]
    for label, key in (("precision", "precision"),
                       ("recall", "recall"),
                       ("F0.5", "f0.5")):
        bounds = ci_value(row, f"{key}_ci")
        ci_text = f"[{bounds[0]:.4f}, {bounds[1]:.4f}]" if bounds else "not yet computed"
        lines.append(f"| {label} | {fmt_metric(row.get(key))} | {ci_text} |")
    return "\n".join(lines)


def render_attribution(row_key, attribution, examples, max_examples):
    method = attribution.get("method", "unknown")
    exact = attribution.get("exact_official_matching")
    lines = [
        "## Per-error-type attribution",
        "",
        f"Source: `results/attribution/{row_key}.json` (method `{method}`, "
        f"max_unchanged_words {attribution.get('max_unchanged_words', '?')}, "
        f"exact official matching: {'yes' if exact else 'no'}).",
        "",
    ]
    if method != "official-m2scorer":
        lines += [
            "Approximation: this attribution used the built-in difflib alignment, "
            "not the official m2scorer matching; pass `--m2scorer` to "
            "`m2_type_attribution.py` for the official protocol.",
            "",
        ]
    lines += [
        f"Corpus totals: precision {fmt_metric(attribution.get('precision'))}, "
        f"recall {fmt_metric(attribution.get('recall'))}, "
        f"F0.5 {fmt_metric(attribution.get('f0.5'))} "
        f"(correct {attribution.get('correct')} / proposed "
        f"{attribution.get('proposed')} / gold {attribution.get('gold')}).",
        "",
        "| type | gold | matched | missed | proposed | P | R | F0.5 | miss share |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for item in attribution.get("by_type", []):
        lines.append(
            f"| `{escape_cell(item.get('type'))}` | {item.get('gold', 0)} | "
            f"{item.get('matched', 0)} | {item.get('missed', 0)} | "
            f"{item.get('proposed', 0)} | {fmt_metric(item.get('precision'))} | "
            f"{fmt_metric(item.get('recall'))} | {fmt_metric(item.get('f0.5'))} | "
            f"{fmt_metric(item.get('share_of_misses'))} |")
    untagged = attribution.get("untagged_false_positives", 0)
    lines += [
        "",
        f"Untagged false positives: {untagged}. Per-type precision attributes an "
        "unmatched system edit to the gold edit type with the same span, else an "
        "overlapping span. A type with no proposed edits reports precision 1.0 "
        "(m2scorer `comp_p` convention).",
    ]
    by_type = attribution.get("by_type", [])
    top_misses = sorted(
        (item for item in by_type if item.get("share_of_misses", 0) > 0),
        key=lambda item: (-item.get("share_of_misses", 0), item.get("type", "")))[:5]
    if top_misses:
        lines += [
            "",
            "Largest shares of missed gold edits: "
            + ", ".join(f"`{t.get('type')}` {100 * t.get('share_of_misses', 0):.1f}%"
                        for t in top_misses)
            + ".",
        ]
    lines += [
        "",
        "### Examples of missed gold edits",
        "",
    ]
    if examples:
        lines += [
            "First missed edits from `cards/examples/"
            f"{row_key}.jsonl` (redistributable examples only).",
            "",
            "| type | sentence | gold edit | system output |",
            "|---|---|---|---|",
        ]
        for rec in examples[:max_examples]:
            corr = rec.get("corr") or [""]
            corr_text = " / ".join(c for c in corr if c != "") or "(delete)"
            orig = rec.get("orig") or "(insert)"
            gold_edit = f"`{escape_cell(orig)}` -> `{escape_cell(corr_text)}`"
            lines.append(
                f"| `{escape_cell(rec.get('type', '?'))}` | {rec.get('sentence', '?')} | "
                f"{gold_edit} | {shorten(rec.get('candidate', ''))} |")
    else:
        lines.append(
            f"No redistributable missed-edit examples are committed for this row "
            f"(expected optional input `cards/examples/{row_key}.jsonl`). "
            "Run `m2_type_attribution.py --unmatched missed.jsonl` locally to "
            "inspect them; do not commit CoNLL-14 sentence text.")
    return "\n".join(lines)


def render_slice_examples(de_slice_path, count=3, max_len=120):
    """First short gold pairs from the committed German slice."""
    if not de_slice_path.exists():
        return None, 0
    pairs = []
    total = 0
    for line in de_slice_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        total += 1
        fields = line.split("\t")
        if len(fields) != 2:
            continue
        if (fields[0] != fields[1]
                and max(len(fields[0]), len(fields[1])) <= max_len
                and len(pairs) < count):
            pairs.append((fields[0], fields[1]))
    lines = [
        "### Benchmark slice examples (gold pairs, not identified misses)",
        "",
        f"`{de_slice_path.name}` carries {fmt_count(total)} held-out "
        "(corrupted, clean) pairs. First "
        f"{len(pairs)} short differing pairs, for shape:",
        "",
        "| corrupted | clean |",
        "|---|---|",
    ]
    for corrupted, clean in pairs:
        lines.append(f"| {escape_cell(shorten(corrupted, 160))} | "
                     f"{escape_cell(shorten(clean, 160))} |")
    return "\n".join(lines), total


def render_prior_en_analysis():
    info = PRIOR_EN_ANALYSIS
    lines = [
        "## Prior error analysis (earlier checkpoint, not this row)",
        "",
        f"Measured {info['measured']} on the earlier `{info['checkpoint']}` "
        f"checkpoint (F0.5 {info['f0.5']} on official CoNLL-14 gold), not on the "
        "artifact measured above. Source: "
        f"`{info['source']}`. It is the only typed error analysis on record and "
        "is kept as context until the per-type attribution above is run.",
        "",
        "| type | gold edits | hit | share of all misses |",
        "|---|---|---|---|",
    ]
    for etype, gold, hit, share in info["rows"]:
        lines.append(f"| {etype} | {gold} | {hit} | {share} |")
    return "\n".join(lines)


def render_no_attribution(row_key, row, lang):
    lines = [
        "## Per-error-type attribution",
        "",
        "Not yet computed for this row.",
        "",
    ]
    if lang == "de":
        lines += [
            "The German slice `data/grammar/de.heldout.tsv` carries no error-type "
            "labels and is scored by the strict span scorer (`gold_score.py`), so "
            "a per-type table does not exist for this row. The measured score "
            "above and the slice examples below are the available measured "
            "content; an attribution file `results/attribution/de_gate.json` (or "
            "`de_serving.json`) would be rendered here if a typed gold is adopted.",
            "",
        ]
    else:
        lines += [
            "The M2 error-type breakdown needs the decoded output of the pinned "
            "artifact on the CoNLL-14 slice. Decoded outputs are not retained in "
            "this repository and the CoNLL-14 data is not redistributed here, so "
            "no per-type recall is claimed for this row yet.",
            "",
            "To compute it and refresh this card:",
            "",
            "```bash",
            "# decoded.txt: output of grammar_bench.py --decoded-out decoded.txt",
            "python3 m2_type_attribution.py decoded.txt /path/to/official-2014.combined.m2 \\",
            "    --m2scorer /path/to/m2scorer/scripts/m2scorer.py \\",
            "    --max-unchanged-words 2 \\",
            f"    --json results/attribution/{row_key}.json \\",
            f"    --counts counts-{row_key}.json",
            "python3 known_failures.py",
            "```",
            "",
        ]
    return "\n".join(lines)


def render_card(row_key, row, results, attribution=None, examples=None,
                de_slice_path=None, max_examples=5):
    lang = row.get("lang", "")
    header = [
        f"# Known failures — `{row_key}` (`{row.get('model_repo', '?')}`)",
        "",
        f"Measured row `{row_key}` in [`results/grammar.json`](../results/grammar.json)"
        + (f", measured {results['measured']}." if results.get("measured") else "."),
        "",
        f"- Model: `{row.get('model_repo', '?')}`",
        f"- Artifact: sha256 `{row.get('artifact_sha256', 'not recorded')}`"
        + (f", {fmt_count(row['artifact_bytes'])} bytes"
           if isinstance(row.get("artifact_bytes"), int) else ""),
        f"- Benchmark: {benchmark_label(row)}",
        f"- Protocol: {row.get('rounds', '?')} rounds, MIN_CONFIDENCE "
        f"{row.get('min_confidence', '?')}, slice `{row.get('slice', '?')}`",
        f"- Scorer: {row.get('scorer', 'not recorded')}",
    ]
    head = row.get("accept_head") or {}
    if head.get("enabled"):
        header.append(
            f"- Accept head: enabled at threshold {head.get('threshold', '?')}"
            + (f", sha256 `{head['sha256']}`" if head.get("sha256") else ""))
    if results.get("environment"):
        header.append(f"- Environment: {results['environment']}")
    header += [
        "",
        "## Measured score",
        "",
        render_score_table(row),
    ]
    ci_meta = ci_note(row)
    if ci_meta:
        header += ["", f"CI: {ci_meta} (from `bootstrap_ci.py`)."]
    else:
        header += [
            "",
            "No `ci` block is recorded for this row yet; the interval fields show "
            "`not yet computed` until a decode run writes per-sentence counts and "
            "the bootstrap fills them (see the README section on CI rows).",
        ]

    sections = ["\n".join(header), ""]
    if attribution is not None:
        sections += [render_attribution(row_key, attribution, examples, max_examples), ""]
    else:
        sections += [render_no_attribution(row_key, row, lang), ""]
        if lang == "en":
            sections += [render_prior_en_analysis(), ""]
        if lang == "de" and de_slice_path is not None:
            slice_section, _total = render_slice_examples(de_slice_path)
            if slice_section:
                sections += [slice_section, ""]
    sections += [
        "[Leaderboard](../LEADERBOARD.md) | [Benchmark README](../README.md) | "
        "[All cards](README.md)",
        "",
    ]
    return "\n".join(sections)


def render_index(results):
    lines = [
        "# Known-failures cards",
        "",
        "Generated by `python3 known_failures.py` from `results/grammar.json` and "
        "any `results/attribution/<row>.json` files; do not edit by hand. "
        "`python3 known_failures.py --check` fails when a card is out of date (the "
        "tests workflow runs it).",
        "",
        "| row | model | benchmark | P | R | F0.5 | card |",
        "|---|---|---|---|---|---|---|",
    ]
    for row_key, row in results.get("rows", {}).items():
        lines.append(
            f"| `{row_key}` | `{row.get('model_repo', '?')}` | "
            f"{benchmark_label(row)} | {fmt_metric(row.get('precision'))} | "
            f"{fmt_metric(row.get('recall'))} | {fmt_metric(row.get('f0.5'))} | "
            f"[{row_key}.md]({row_key}.md) |")
    lines += [
        "",
        "Each card carries the measured row, the per-error-type table when "
        "`results/attribution/<row>.json` is present, and honest placeholders "
        "with the commands that fill the missing attribution.",
        "",
    ]
    return "\n".join(lines)


def load_jsonl(path):
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    return records


def generate(results_path, out_dir, attribution_dir, examples_dir,
             de_slice_path, max_examples=5):
    """Return {relative file name: content} for all generated cards."""
    results = json.loads(Path(results_path).read_text(encoding="utf-8"))
    files = {"README.md": render_index(results)}
    for row_key, row in results.get("rows", {}).items():
        attr_path = Path(attribution_dir) / f"{row_key}.json"
        attribution = (json.loads(attr_path.read_text(encoding="utf-8"))
                       if attr_path.exists() else None)
        ex_path = Path(examples_dir) / f"{row_key}.jsonl"
        examples = load_jsonl(ex_path) if ex_path.exists() else None
        files[f"{row_key}.md"] = render_card(
            row_key, row, results, attribution=attribution, examples=examples,
            de_slice_path=Path(de_slice_path) if de_slice_path else None,
            max_examples=max_examples)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default=str(HERE / "results/grammar.json"))
    ap.add_argument("--out-dir", default=str(HERE / "cards"))
    ap.add_argument("--attribution-dir", default=str(HERE / "results/attribution"))
    ap.add_argument("--examples-dir", default=str(HERE / "cards/examples"))
    ap.add_argument("--de-slice", default=str(HERE / "data/grammar/de.heldout.tsv"))
    ap.add_argument("--max-examples", type=int, default=5)
    ap.add_argument("--check", action="store_true",
                    help="compare generated cards with out-dir and exit 1 on drift")
    args = ap.parse_args()

    files = generate(args.results, args.out_dir, args.attribution_dir,
                     args.examples_dir, args.de_slice, args.max_examples)
    out_dir = Path(args.out_dir)
    if args.check:
        stale = []
        for name, content in files.items():
            path = out_dir / name
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(str(path))
        if stale:
            print("STALE cards (run python3 known_failures.py):\n  "
                  + "\n  ".join(stale), file=sys.stderr)
            raise SystemExit(1)
        print(f"OK: {len(files)} known-failures cards are up to date")
        return
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (out_dir / name).write_text(content, encoding="utf-8")
    print(f"wrote {len(files)} files to {out_dir}")


if __name__ == "__main__":
    main()
