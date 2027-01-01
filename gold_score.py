"""Objective corruption-gold scorer: token-level P/R/F0.5 for a model's
corrections against held-out (corrupted, clean) gold pairs.

This gives EVERY language an objective, reproducible metric — no license
gates, no judge subjectivity. The gold is the corruption pack's own
known ground truth on a held-out slice the teacher never saw.

Usage:
  python3 gold_score.py GOLD.tsv SYSTEM.txt [--json OUT.json]
  python3 gold_score.py GOLD.tsv SYSTEM.txt --counts COUNTS.json

GOLD.tsv lines: "corrupted\tclean" (tab-separated).
SYSTEM.txt: one corrected sentence per line, same order/count.

With --counts, the per-sentence (tp, fp, fn) counts are written to
COUNTS.json for bootstrap_ci.py (the paired sentence-level bootstrap);
the aggregate numbers are unchanged.
"""
import argparse
import difflib
import json


def _norm(line):
    """CJK lines carry no inter-word spaces while decoder output is
    space-joined — compare at CHARACTER level for majority-CJK
    lines (see the join below for why stripping alone is unsafe)."""
    cjk = sum(1 for ch in line
              if "\u4e00" <= ch <= "\u9fff" or "\uac00" <= ch <= "\ud7af"
              or "\u3040" <= ch <= "\u30ff")
    if cjk >= 0.3 * max(1, len(line)):
        # CHARACTER-level tokens: space-stripping alone glues appended
        # junk onto the single CJK token, blinding edit spans and the
        # inflation guard alike.
        return " ".join(line.replace(" ", ""))
    return line


def edits(src_tokens, tgt_tokens):
    """Token spans where src and tgt differ: (is_insert, src_span, tgt_span)."""
    sm = difflib.SequenceMatcher(None, src_tokens, tgt_tokens, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            out.append((i1, i2, src_tokens[i1:i2], tgt_tokens[j1:j2]))
    return out


def overlap(a, b):
    lo, hi = max(a[0], b[0]), min(a[1], b[1])
    return max(0, hi - lo)


def sentence_counts(corrupted, clean, corrected):
    """Score one sentence pair.

    Returns (tp, fp, fn, clean_kept): matched system edits, unmatched
    system edits, unmatched gold edits, and whether the sentence had no
    gold edit and got no system edit. The pathological-inflation guard
    (output far longer than its input) charges every system edit as a
    false positive and every gold edit as a miss, exactly like the
    aggregate loop always did.
    """
    c2, cl2, co2 = _norm(corrupted), _norm(clean), _norm(corrected)
    gt = edits(c2.split(), cl2.split())
    sysd = edits(c2.split(), co2.split())
    kept = 1 if not gt and not sysd else 0
    if len(co2.split()) > 1.5 * len(c2.split()) + 2:
        return 0, len(sysd), len(gt), kept
    matched = 0
    for s in sysd:
        span = (s[0], s[1])
        slen = span[1] - span[0]
        # A system edit may only match a gold edit of comparable size:
        # a giant delete span overlapping a 1-char gold edit is the
        # mass-deletion signature, not a correction.
        hit = any(overlap(span, (g[0], g[1])) > 0
                  and slen <= 3 * (g[1] - g[0]) + 3 for g in gt)
        if hit:
            matched += 1
    return matched, len(sysd) - matched, max(0, len(gt) - matched), kept


def aggregate(counts):
    """Aggregate per-sentence (tp, fp, fn) triples into raw P, R, F0.5."""
    tp = sum(c[0] for c in counts)
    fp = sum(c[1] for c in counts)
    fn = sum(c[2] for c in counts)
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f05 = 1.25 * precision * recall / (0.25 * precision + recall) if (precision + recall) else 0.0
    return precision, recall, f05


def score_corpus(gold, system):
    """Score aligned (corrupted, clean) gold pairs against system lines.

    Returns (counts, clean_kept) where counts is a list of [tp, fp, fn]
    per sentence.
    """
    assert len(gold) == len(system), f"line mismatch: {len(gold)} gold vs {len(system)} system"
    counts = []
    clean_kept = 0
    for (corrupted, clean), corrected in zip(gold, system):
        tp_s, fp_s, fn_s, kept = sentence_counts(corrupted, clean, corrected)
        counts.append([tp_s, fp_s, fn_s])
        clean_kept += kept
    return counts, clean_kept


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("gold_tsv")
    ap.add_argument("system_txt")
    ap.add_argument("--json", default="")
    ap.add_argument("--counts", default="",
                    help="write per-sentence [tp, fp, fn] counts for bootstrap_ci.py")
    a = ap.parse_args()

    gold = [l.rstrip("\n").split("\t") for l in open(a.gold_tsv) if l.strip()]
    system = [l.rstrip("\n") for l in open(a.system_txt)]
    counts, clean_kept = score_corpus(gold, system)
    precision, recall, f05 = aggregate(counts)
    result = {"sentences": len(gold), "gold_edits": sum(c[0] + c[2] for c in counts),
              "precision": round(precision, 4), "recall": round(recall, 4),
              "f0.5": round(f05, 4), "clean_kept": clean_kept}
    print(json.dumps(result))
    if a.json:
        open(a.json, "w").write(json.dumps(result, indent=1))
    if a.counts:
        open(a.counts, "w").write(json.dumps(
            {"scorer": "gold_score strict span", "sentences": len(gold),
             "per_sentence": counts}, indent=1) + "\n")


if __name__ == "__main__":
    main()
