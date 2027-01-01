"""Tests for the #516 additions: latency percentiles, M² attribution helpers
and the frozen result files' interval/latency fields."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import grammar_bench  # noqa: E402
import m2_type_attribution as m2  # noqa: E402


class PercentileTest(unittest.TestCase):
    def test_matches_bootstrap_ci_rule(self):
        values = [10.0, 20.0, 30.0, 40.0]
        self.assertEqual(grammar_bench.percentile(values, 0.5), 25.0)
        self.assertEqual(grammar_bench.percentile(values, 0.0), 10.0)
        self.assertEqual(grammar_bench.percentile(values, 1.0), 40.0)
        self.assertAlmostEqual(grammar_bench.percentile(values, 0.95), 38.5)
        self.assertEqual(grammar_bench.percentile([], 0.5), 0.0)


class M2AttributionTest(unittest.TestCase):
    def test_match_seq_pairs_edits_with_gold_indices(self):
        # edit = (start, end, original, corrections); match seq walks the
        # gold edits in order and returns the matched gold index per edit.
        gold = [(0, 1, "a", ["b"]), (2, 3, "c", ["d"])]
        edits = [(2, 3, "c", "d"), (0, 1, "a", "b")]
        matched = m2.match_seq_with_gold(edits, gold)
        self.assertEqual(len(matched), 2)
        self.assertEqual(sorted(i for _, i in matched), [0, 1])

    def test_comp_f1_matches_f05_formula(self):
        # 1 correct, 2 proposed, 4 gold -> P 0.5, R 0.25, F0.5 0.4167
        self.assertAlmostEqual(m2.comp_f1(1, 2, 4, 0.5), 0.41666, places=4)
        p = 1 / 2
        r = 1 / 4
        self.assertAlmostEqual(m2.comp_f1(1, 2, 4, 0.5),
                               1.25 * p * r / (0.25 * p + r), places=6)

    def test_row_loader_extracts_error_types(self):
        # load_m2_with_types takes the same m2scorer.load_annotation blocks;
        # test the parser directly on a minimal two-sentence block.
        m2_text = (
            "S The cat go .\n"
            "A 2 3|||Vt|||goes|||REQUIRED|||-NONE-|||1\n"
            "\n"
            "S A dog .\n"
            "A -1 -1|||noop|||-NONE-|||REQUIRED|||-NONE-|||0\n"
            "\n"
        )
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            gold = Path(td) / "mini.m2"
            gold.write_text(m2_text, encoding="utf-8")
            sources, edits = m2.load_m2_with_types(str(gold), paragraphs_from)
        self.assertEqual(sources, ["The cat go .", "A dog ."])
        self.assertEqual(edits[0][1][0][4], "Vt")
        self.assertEqual(edits[1], {0: []})


def paragraphs_from(lines):
    """util.paragraphs equivalent: yield each blank-line-delimited block as
    one joined string (the same contract load_m2_with_types expects)."""
    blocks, cur = [], []
    for line in lines:
        if line.strip() == "":
            if cur:
                blocks.append("".join(cur))
                cur = []
        else:
            cur.append(line)
    if cur:
        blocks.append("".join(cur))
    return blocks


class FrozenResultsTest(unittest.TestCase):
    def test_every_measured_row_has_ci_and_latency(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        rows = data["rows"]
        self.assertEqual(set(rows), {"en_gate", "en_serving", "de_gate", "de_serving"})
        for name in ("en_gate", "en_serving", "de_gate"):
            row = rows[name]
            for key in ("precision_ci", "recall_ci", "f0.5_ci"):
                lo, hi = row[key]
                self.assertLessEqual(lo, hi, f"{name} {key}")
            for key in ("ms_per_sentence_p50", "ms_per_sentence_p95"):
                self.assertGreater(row[key], 0, f"{name} {key}")
            self.assertLessEqual(row["ms_per_sentence_p50"], row["ms_per_sentence_p95"])
        # de_serving is the same decode as de_gate
        self.assertEqual(rows["de_gate"]["f0.5_ci"], rows["de_serving"]["f0.5_ci"])

    def test_ci_files_are_consistent_with_rows(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        ci_en = json.loads((ROOT / "results/ci-en.json").read_text())
        ci_de = json.loads((ROOT / "results/ci-de.json").read_text())
        self.assertEqual(ci_en["systems"]["a"]["f0.5_ci"], data["rows"]["en_gate"]["f0.5_ci"])
        self.assertEqual(ci_en["systems"]["b"]["f0.5_ci"], data["rows"]["en_serving"]["f0.5_ci"])
        self.assertEqual(ci_de["systems"]["a"]["f0.5_ci"], data["rows"]["de_gate"]["f0.5_ci"])
        self.assertEqual(ci_en["sentences"], 1312)
        self.assertEqual(ci_de["sentences"], 1500)
        # paired difference: interval brackets the point estimate
        diff = ci_en["difference"]["f0.5"]
        self.assertLessEqual(diff["ci"][0], diff["estimate"])
        self.assertGreaterEqual(diff["ci"][1], diff["estimate"])

    def test_m2_type_tables_reproduce_the_rows(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        for row, path in (("en_gate", "results/m2-types-en-gate.json"),
                          ("en_serving", "results/m2-types-en-serving.json")):
            table = json.loads((ROOT / path).read_text())
            self.assertEqual(table["precision"], data["rows"][row]["precision"])
            self.assertEqual(table["recall"], data["rows"][row]["recall"])
            self.assertEqual(table["f05"], data["rows"][row]["f0.5"])
            self.assertEqual(sum(t["gold"] for t in table["by_type"]), table["gold"])
            self.assertEqual(sum(t["correct"] for t in table["by_type"]), table["correct"])

    def test_submission_template_is_valid_json(self):
        row = json.loads((ROOT / "submissions/row.template.json").read_text())
        for key in ("system", "lang", "artifact_sha256", "rounds",
                    "min_confidence", "precision", "recall", "f0.5",
                    "ci", "ms_per_sentence_p95", "peak_rss_mb"):
            self.assertIn(key, row)


if __name__ == "__main__":
    unittest.main()
