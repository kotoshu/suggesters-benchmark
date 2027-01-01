#!/usr/bin/env python3
"""Per-error-type attribution of a decoded system against official CoNLL-14
M2 gold (#518).

Reports corpus-level precision, recall and F0.5 together with a per-error-type
table (M2 annotation types: ArtOrDet, Nn, Vt, SVA, Prep, ...): gold edits,
matched edits, missed edits, proposed edits, precision, recall, F0.5 and the
share of all misses.

Usage:
  # official matching: import the user-supplied m2scorer's own levenshtein
  # module, so corpus P/R/F0.5 reproduce m2scorer.py (--max_unchanged_words 2)
  python3 m2_type_attribution.py decoded.txt official-2014.combined.m2 \\
      --m2scorer /path/to/m2scorer/scripts/m2scorer.py \\
      --max-unchanged-words 2 --json attribution.json \\
      --counts counts.json --unmatched missed.jsonl

  # without m2scorer: built-in difflib approximation (see Approx below)
  python3 m2_type_attribution.py decoded.txt official-2014.combined.m2

Approx: without --m2scorer the script falls back to its own token alignment
(difflib.SequenceMatcher opcodes over whitespace tokens), matched against
gold edits by span and correction. It does not apply m2scorer's edit graph or
its max_unchanged_words-transitive-arc merging, so P/R/F0.5 can differ from
m2scorer.py. The fallback is for attribution exploration; pass --m2scorer for
the official protocol. Neither m2scorer nor the CoNLL-14 data is redistributed
with this repository.

Per-type precision attributes a proposed system edit to an error type as
follows: a matched system edit takes the type of the gold edit it matched; an
unmatched (false positive) system edit takes the most common type of the gold
edit(s) with the same token span, else of the gold edit(s) with an overlapping
span, else it is counted under untagged_false_positives (the sum of proposed
counts over by_type plus untagged_false_positives equals the corpus proposed
count). A type with no proposed edits reports precision 1.0 (the m2scorer
comp_p convention).

--counts writes per-sentence [tp, fp, fn] counts in the format bootstrap_ci.py
reads, so paired-bootstrap confidence intervals can be computed over the
official M2 matching as well as the strict span scorer.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import importlib
import json
import sys
from pathlib import Path

SCHEMA = "kotoshu.m2-type-attribution/v1"
DEFAULT_OTHER_TYPE = "Other"


# ---------------------------------------------------------------------------
# M2 parsing (mirrors m2scorer.load_annotation, keeping the error type)


def paragraphs(lines, is_separator=lambda x: x == "\n", joiner="".join):
    paragraph = []
    for line in lines:
        if is_separator(line):
            if paragraph:
                yield joiner(paragraph)
                paragraph = []
        else:
            paragraph.append(line)
    if paragraph:
        yield joiner(paragraph)


def parse_m2(gold_path):
    """Return (source_sentences, gold_edits).

    gold_edits[i] maps annotator id -> list of
    (start, end, original, corrections, type) tuples. Token offsets and the
    annotator split follow the official m2scorer loader; edits of type "noop"
    are dropped (their offsets are -1).
    """
    text = Path(gold_path).read_text(encoding="utf-8")
    source_sentences, gold_edits = [], []
    for block in paragraphs(text.splitlines(True)):
        item = block.splitlines(False)
        sentence = [line[2:].strip() for line in item if line.startswith("S ")]
        if not sentence:
            raise ValueError(f"{gold_path}: block without an 'S ' line")
        annotations = collections.defaultdict(list)
        for line in item[1:]:
            if line.startswith("I ") or line.startswith("S "):
                continue
            if not line.startswith("A "):
                raise ValueError(f"{gold_path}: expected an 'A ' line, got {line[:40]!r}")
            fields = line[2:].split("|||")
            if len(fields) < 6:
                raise ValueError(f"{gold_path}: malformed 'A ' line (need 6 |||-fields): {line[:60]!r}")
            offsets = fields[0].split()
            start_offset, end_offset = int(offsets[0]), int(offsets[1])
            etype = fields[1].strip()
            if etype == "noop":
                start_offset = end_offset = -1
            corrections = [c.strip() if c != "-NONE-" else "" for c in fields[2].split("||")]
            original = " ".join(" ".join(sentence).split()[start_offset:end_offset])
            annotator = int(fields[5].strip())
            annotations[annotator].append(
                (start_offset, end_offset, original, corrections, etype))
        tok_offset = 0
        for this_sentence in sentence:
            tok_offset += len(this_sentence.split())
            source_sentences.append(this_sentence)
            this_edits = {}
            for annotator, annotation in annotations.items():
                this_edits[annotator] = [
                    e for e in annotation
                    if e[0] <= tok_offset and e[1] <= tok_offset
                    and e[0] >= 0 and e[1] >= 0]
            if not this_edits:
                this_edits[0] = []
            gold_edits.append(this_edits)
    return source_sentences, gold_edits


# ---------------------------------------------------------------------------
# Matching helpers


def equals_ignore_whitespace_casing(a, b):
    return a.replace(" ", "").lower() == b.replace(" ", "").lower()


def match_edits(edit_seq, gold):
    """Mirror m2scorer.matchSeq and return (edit_seq position, gold index).

    edit_seq is in m2scorer order (last edit first): matchSeq walks
    reversed(edit_seq) and matches each edit to the next gold edit with the
    same token span, original text and a matching correction. Returning the
    position instead of the edit tuple keeps duplicate tuples unambiguous.
    """
    pairs = []
    last_index = 0
    for pos in range(len(edit_seq) - 1, -1, -1):
        e = edit_seq[pos]
        for i in range(last_index, len(gold)):
            g = gold[i]
            if e[0] == g[0] and e[1] == g[1] and e[2] == g[2] and e[3] in g[3]:
                pairs.append((pos, i))
                last_index = i + 1
                break
    return pairs


def edit_matches_gold(edit, gold):
    """m2scorer.matchEdit over (start, end, original, correction)."""
    return (edit[0] == gold[0] and edit[1] == gold[1]
            and edit[2] == gold[2] and edit[3] in gold[3])


def _comp_p(correct, proposed):
    return correct / proposed if proposed else 1.0


def _comp_r(correct, gold):
    return correct / gold if gold else 1.0


def _comp_f1(correct, proposed, gold, beta):
    denom = beta * beta * gold + proposed
    if denom == 0:
        return 1.0 if correct == 0 else 0.0
    return (1 + beta * beta) * correct / denom


def select_annotator(candidates, stat_correct, stat_proposed, stat_gold, beta):
    """Official m2scorer annotator choice (batch_multi_pre_rec_f1).

    candidates are dicts with "gold", "editSeq" and "pairs" (from
    match_edits). Selection uses cumulative corpus counts and the same
    three-part tie-break as the official scorer.
    """
    sqbeta = beta * beta
    f1_max = -1.0
    max_stat_correct = -1.0
    min_stat_proposed = float("inf")
    min_stat_gold = float("inf")
    best = None
    for cand in candidates:
        gold_count = len(cand["gold"])
        correct_local = stat_correct + len(cand["pairs"])
        proposed_local = stat_proposed + len(cand["editSeq"])
        gold_local = stat_gold + gold_count
        p_local = _comp_p(correct_local, proposed_local)
        r_local = _comp_r(correct_local, gold_local)
        f1_local = _comp_f1(correct_local, proposed_local, gold_local, beta)
        if (f1_max < f1_local
                or (f1_max == f1_local and max_stat_correct < correct_local)
                or (f1_max == f1_local and max_stat_correct == correct_local
                    and min_stat_proposed + sqbeta * min_stat_gold
                    > proposed_local + sqbeta * gold_local)):
            f1_max = f1_local
            best = cand
            max_stat_correct = correct_local
            min_stat_proposed = proposed_local
            min_stat_gold = gold_local
    return best


# ---------------------------------------------------------------------------
# Built-in approximation (no m2scorer available)


def builtin_edits(source, candidate):
    """Token edits from difflib.SequenceMatcher, in source order.

    Each edit is (start, end, original, correction) with token offsets into
    the source, the same shape m2scorer uses. This is an approximation: it
    does not merge nearby edits through max_unchanged_words transitive arcs.
    """
    src = source.split()
    cand = candidate.split()
    sm = difflib.SequenceMatcher(None, src, cand, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        orig = " ".join(src[i1:i2])
        corr = " ".join(cand[j1:j2])
        if tag == "insert":
            out.append((i1, i1, "", corr))
        elif tag == "delete":
            out.append((i1, i2, orig, ""))
        else:
            out.append((i1, i2, orig, corr))
    return out


# ---------------------------------------------------------------------------
# Official m2scorer adapter


def resolve_m2scorer(path):
    """Locate the directory holding m2scorer's levenshtein.py and util.py.

    Accepts the path to m2scorer.py, the scripts directory, or the m2scorer
    root directory (the one containing scripts/).
    """
    p = Path(path).expanduser().resolve()
    if p.is_file():
        scripts = p.parent
    elif p.is_dir():
        if (p / "levenshtein.py").exists():
            scripts = p
        elif (p / "scripts" / "levenshtein.py").exists():
            scripts = p / "scripts"
        else:
            raise SystemExit(
                f"--m2scorer {path}: no levenshtein.py in {p} or {p / 'scripts'}")
    else:
        raise SystemExit(f"--m2scorer {path}: no such file or directory")
    if not (scripts / "levenshtein.py").exists():
        raise SystemExit(f"--m2scorer {path}: {scripts / 'levenshtein.py'} not found")
    return scripts


def load_m2scorer(scripts_dir):
    """Import the user-supplied m2scorer levenshtein module."""
    scripts = Path(scripts_dir).resolve()
    # Drop cached modules from an earlier directory so a second call cannot
    # silently reuse the wrong levenshtein.py.
    for name in ("levenshtein", "util"):
        sys.modules.pop(name, None)
    scripts_str = str(scripts)
    while scripts_str in sys.path:
        sys.path.remove(scripts_str)
    sys.path.insert(0, scripts_str)
    lev = importlib.import_module("levenshtein")
    lev_file = getattr(lev, "__file__", None)
    if not lev_file or Path(lev_file).resolve().parent != scripts:
        raise SystemExit(
            f"could not import levenshtein from {scripts} (got {lev_file})")
    for attr in ("levenshtein_matrix", "edit_graph", "merge_graph",
                 "transitive_arcs", "set_weights", "best_edit_seq_bf"):
        if not hasattr(lev, attr):
            raise SystemExit(
                f"{lev_file} is not an m2scorer levenshtein module: missing {attr}")
    return lev


# ---------------------------------------------------------------------------
# Scoring and attribution


def score_corpus(sources, gold_edits, systems, *, method="builtin-difflib-approx", lev=None,
                 max_unchanged_words=2, beta=0.5,
                 ignore_whitespace_casing=False):
    """Score aligned sentences and return per-sentence chosen records.

    method is "official-m2scorer" (lev must be the imported m2scorer
    levenshtein module) or "builtin-difflib-approx". Each record carries the
    chosen annotator's typed gold edits, the proposed edit sequence and the
    (edit_seq position, gold index) matches.
    """
    if len(systems) != len(sources):
        raise ValueError(
            f"line count mismatch: {len(systems)} system lines vs "
            f"{len(sources)} gold sentences")
    if method == "official-m2scorer" and lev is None:
        raise ValueError("official-m2scorer method needs the m2scorer module")
    if method not in ("official-m2scorer", "builtin-difflib-approx"):
        raise ValueError(f"unknown method: {method}")

    records = []
    stat_correct = stat_proposed = stat_gold = 0
    for idx, (candidate, source, golds_set) in enumerate(
            zip(systems, sources, gold_edits)):
        candidates = []
        if method == "official-m2scorer":
            candidate_tok = candidate.split()
            source_tok = source.split()
            lmatrix1, backpointers1 = lev.levenshtein_matrix(source_tok, candidate_tok, 1, 1, 1)
            lmatrix2, backpointers2 = lev.levenshtein_matrix(source_tok, candidate_tok, 1, 1, 2)
            V1, E1, dist1, edits1 = lev.edit_graph(lmatrix1, backpointers1)
            V2, E2, dist2, edits2 = lev.edit_graph(lmatrix2, backpointers2)
            V, E, dist, edits = lev.merge_graph(V1, V2, E1, E2, dist1, dist2, edits1, edits2)
            V, E, dist, edits = lev.transitive_arcs(
                V, E, dist, edits, max_unchanged_words, False)
            for annotator, gold in golds_set.items():
                plain = [tuple(g[:4]) for g in gold]
                localdist = lev.set_weights(E, dist, edits, plain, False, False)
                edit_seq = lev.best_edit_seq_bf(V, E, localdist, edits, False)
                if ignore_whitespace_casing:
                    edit_seq = [ed for ed in edit_seq
                                if not equals_ignore_whitespace_casing(ed[2], ed[3])]
                pairs = match_edits(edit_seq, plain)
                candidates.append({"annotator": annotator, "gold": gold,
                                   "editSeq": edit_seq, "pairs": pairs})
        else:
            edit_seq = list(reversed(builtin_edits(source, candidate)))
            if ignore_whitespace_casing:
                edit_seq = [ed for ed in edit_seq
                            if not equals_ignore_whitespace_casing(ed[2], ed[3])]
            for annotator, gold in golds_set.items():
                plain = [tuple(g[:4]) for g in gold]
                pairs = match_edits(edit_seq, plain)
                candidates.append({"annotator": annotator, "gold": gold,
                                   "editSeq": edit_seq, "pairs": pairs})

        best = select_annotator(
            candidates, stat_correct, stat_proposed, stat_gold, beta)
        records.append({
            "index": idx,
            "source": source,
            "candidate": candidate,
            "annotator": best["annotator"],
            "gold": best["gold"],
            "editSeq": best["editSeq"],
            "pairs": best["pairs"],
        })
        stat_correct += len(best["pairs"])
        stat_proposed += len(best["editSeq"])
        stat_gold += len(best["gold"])
    return records


def _edit_type(gold_edit):
    etype = gold_edit[4] if len(gold_edit) > 4 else ""
    return etype or DEFAULT_OTHER_TYPE


def _most_common_type(gold_edits):
    counts = collections.Counter(_edit_type(g) for g in gold_edits)
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def attribute_false_positive(edit, gold):
    """Type (or None) and rule name for an unmatched system edit."""
    start, end = edit[0], edit[1]
    same_span = [g for g in gold if g[0] == start and g[1] == end]
    if same_span:
        return _most_common_type(same_span), "gold-span"
    if end > start:
        overlapping = [g for g in gold
                       if max(start, g[0]) < min(end, g[1])]
        if overlapping:
            return _most_common_type(overlapping), "gold-overlap"
    return None, "untagged"


def summarize(records, beta=0.5):
    """Aggregate records into corpus metrics, per-type rows and unmatched edits.

    Returns (core_result, per_sentence_counts, unmatched_edits).
    """
    stat_correct = stat_proposed = stat_gold = 0
    by_type = collections.defaultdict(lambda: {"gold": 0, "matched": 0, "fp": 0})
    untagged_fp = 0
    fp_attribution = collections.Counter()
    per_sentence = []
    unmatched = []

    for rec in records:
        gold = rec["gold"]
        edit_seq = rec["editSeq"]
        pairs = rec["pairs"]
        matched_by_pos = {pos: gidx for pos, gidx in pairs}
        matched_gold = {gidx for _, gidx in pairs}

        for j, g in enumerate(gold):
            etype = _edit_type(g)
            by_type[etype]["gold"] += 1
            if j in matched_gold:
                by_type[etype]["matched"] += 1
            else:
                unmatched.append({
                    "sentence": rec["index"],
                    "source": rec["source"],
                    "start": g[0],
                    "end": g[1],
                    "orig": g[2],
                    "corr": list(g[3]),
                    "type": etype,
                    "candidate": rec["candidate"],
                })

        for pos, edit in enumerate(edit_seq):
            if pos in matched_by_pos:
                # Matched system edits inherit the matched gold type, which is
                # already tallied under "matched" for that type.
                continue
            etype, rule = attribute_false_positive(edit, gold)
            fp_attribution[rule] += 1
            if etype is None:
                untagged_fp += 1
            else:
                by_type[etype]["fp"] += 1

        tp = len(pairs)
        proposed = len(edit_seq)
        n_gold = len(gold)
        per_sentence.append([tp, proposed - tp, n_gold - tp])
        stat_correct += tp
        stat_proposed += proposed
        stat_gold += n_gold

    precision = stat_correct / stat_proposed if stat_proposed else 1.0
    recall = stat_correct / stat_gold if stat_gold else 1.0
    f05 = (1.25 * precision * recall / (0.25 * precision + recall)
           if (0.25 * precision + recall) else 0.0)
    total_misses = stat_gold - stat_correct

    rows = []
    for etype in sorted(by_type, key=lambda t: (-by_type[t]["gold"], t)):
        counts = by_type[etype]
        gold_n = counts["gold"]
        matched = counts["matched"]
        missed = gold_n - matched
        proposed = matched + counts["fp"]
        p_t = matched / proposed if proposed else 1.0
        r_t = matched / gold_n if gold_n else 1.0
        f_t = (1.25 * p_t * r_t / (0.25 * p_t + r_t)
               if (0.25 * p_t + r_t) else 0.0)
        rows.append({
            "type": etype,
            "gold": gold_n,
            "matched": matched,
            "missed": missed,
            "proposed": proposed,
            "precision": round(p_t, 4),
            "recall": round(r_t, 4),
            "f0.5": round(f_t, 4),
            "share_of_misses": round(missed / total_misses, 4) if total_misses else 0.0,
        })

    core = {
        "sentences": len(records),
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f0.5": round(f05, 4),
        "correct": int(stat_correct),
        "proposed": int(stat_proposed),
        "gold": int(stat_gold),
        "untagged_false_positives": int(untagged_fp),
        "false_positive_attribution": dict(sorted(fp_attribution.items())),
        "by_type": rows,
    }
    return core, per_sentence, unmatched


# ---------------------------------------------------------------------------
# CLI


def format_report(result):
    lines = [
        f"P {result['precision']:.4f} R {result['recall']:.4f} "
        f"F0.5 {result['f0.5']:.4f}  (correct {result['correct']} / "
        f"proposed {result['proposed']} / gold {result['gold']})",
        f"method: {result['method']}",
        "",
        f"{'type':12s} {'gold':>5s} {'hit':>5s} {'miss':>5s} {'prop':>5s} "
        f"{'P':>6s} {'R':>6s} {'F0.5':>6s} {'miss-share':>10s}",
    ]
    for row in result["by_type"]:
        lines.append(
            f"{row['type']:12s} {row['gold']:5d} {row['matched']:5d} "
            f"{row['missed']:5d} {row['proposed']:5d} "
            f"{row['precision']:6.3f} {row['recall']:6.3f} "
            f"{row['f0.5']:6.3f} {row['share_of_misses']:10.3f}")
    lines.append(f"untagged false positives: {result['untagged_false_positives']}")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("system", help="decoded sentences, one per line")
    ap.add_argument("gold", help="official M2 gold file (e.g. official-2014.combined.m2)")
    ap.add_argument("--m2scorer", default="",
                    help="path to m2scorer.py, its scripts dir, or the m2scorer root; "
                         "uses the official edit matching when given")
    ap.add_argument("--m2scorer-dir", default="",
                    help="alias for --m2scorer (directory form, as in factory/m2_type_attribution.py)")
    ap.add_argument("--max-unchanged-words", type=int, default=2,
                    help="m2scorer --max_unchanged_words (official matching only; default 2)")
    ap.add_argument("--beta", type=float, default=0.5)
    ap.add_argument("--ignore-whitespace-casing", action="store_true",
                    help="m2scorer --ignore_whitespace_casing")
    ap.add_argument("--json", default="", help="write the attribution JSON here")
    ap.add_argument("--counts", default="",
                    help="write per-sentence [tp, fp, fn] counts for bootstrap_ci.py")
    ap.add_argument("--unmatched", default="",
                    help="write missed gold edits (JSON lines) for inspection")
    args = ap.parse_args()

    scorer_path = args.m2scorer or args.m2scorer_dir
    if scorer_path:
        lev = load_m2scorer(resolve_m2scorer(scorer_path))
        method = "official-m2scorer"
    else:
        lev = None
        method = "builtin-difflib-approx"

    sources, gold_edits = parse_m2(args.gold)
    systems = [line.strip() for line in
               Path(args.system).read_text(encoding="utf-8").splitlines()]
    if len(systems) != len(sources):
        raise SystemExit(
            f"line count mismatch: {len(systems)} system lines vs "
            f"{len(sources)} gold sentences in {args.gold}")

    records = score_corpus(
        sources, gold_edits, systems, method=method, lev=lev,
        max_unchanged_words=args.max_unchanged_words, beta=args.beta,
        ignore_whitespace_casing=args.ignore_whitespace_casing)
    core, per_sentence, unmatched = summarize(records, beta=args.beta)

    notes = [
        "Gold edits and error types come from the M2 file; per-type counts use "
        "the annotator subset chosen by the official cumulative-F1 selection.",
        "Per-type precision attributes an unmatched system edit to the most "
        "common type of the gold edit(s) with the same span, else an overlapping "
        "span, else untagged_false_positives; matched system edits take the type "
        "of the matched gold edit.",
        "A type with no proposed edits reports precision 1.0 (the m2scorer "
        "comp_p convention).",
    ]
    if method == "official-m2scorer":
        notes.insert(0, "Matching uses the user-supplied official m2scorer "
                        "levenshtein module (same edit graph, annotator selection "
                        "and matching as m2scorer.py).")
    else:
        notes.insert(0, "Approximation: built-in difflib token alignment without "
                        "m2scorer's edit graph or max_unchanged_words transitive-arc "
                        "merging; P/R/F0.5 can differ from m2scorer.py. Pass "
                        "--m2scorer for the official matching.")

    result = {
        "schema": SCHEMA,
        "method": method,
        "exact_official_matching": method == "official-m2scorer",
        "max_unchanged_words": args.max_unchanged_words,
        "beta": args.beta,
        **core,
        "notes": notes,
    }
    print(format_report(result))
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    if args.counts:
        scorer = ("official M2 scorer (m2scorer.py, --max_unchanged_words %d)"
                  % args.max_unchanged_words
                  if method == "official-m2scorer"
                  else "builtin-difflib-approx (m2_type_attribution.py)")
        counts = {"scorer": scorer, "sentences": len(records),
                  "per_sentence": per_sentence}
        Path(args.counts).write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
    if args.unmatched:
        with open(args.unmatched, "w", encoding="utf-8") as fh:
            for rec in unmatched:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
