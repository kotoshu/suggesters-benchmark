"""Tests for the Q6 additions: latency percentiles, frozen-row latency
fields, attribution consistency and the submission template."""
import json
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import grammar_bench  # noqa: E402


class PercentileTest(unittest.TestCase):
    def test_matches_bootstrap_ci_rule(self):
        values = [10.0, 20.0, 30.0, 40.0]
        self.assertEqual(grammar_bench.percentile(values, 0.5), 25.0)
        self.assertEqual(grammar_bench.percentile(values, 0.0), 10.0)
        self.assertEqual(grammar_bench.percentile(values, 1.0), 40.0)
        self.assertAlmostEqual(grammar_bench.percentile(values, 0.95), 38.5)
        self.assertEqual(grammar_bench.percentile([], 0.5), 0.0)


class LatencyFieldsTest(unittest.TestCase):
    def test_every_frozen_row_has_latency_distribution(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        rows = data["rows"]
        self.assertEqual(set(rows),
                         {"en_gate", "en_serving", "de_gate", "de_serving"})
        for name, row in rows.items():
            p50 = row.get("ms_per_sentence_p50")
            p95 = row.get("ms_per_sentence_p95")
            self.assertIsNotNone(p50, name)
            self.assertIsNotNone(p95, name)
            self.assertGreater(p50, 0, name)
            self.assertLessEqual(p50, p95, name)
            if "ms_per_sentence" in row:
                self.assertLessEqual(p50, row["ms_per_sentence"], name)
        # de_serving is the same decode as de_gate
        self.assertEqual(rows["de_serving"]["ms_per_sentence_p50"],
                         rows["de_gate"]["ms_per_sentence_p50"])

    def test_latency_change_has_a_notes_entry_naming_the_rows(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        hits = [n for n in data["notes"] if "ms_per_sentence_p50" in n]
        self.assertTrue(hits, "no notes entry documents the latency fields")
        for name in ("en_gate", "en_serving", "de_gate", "de_serving"):
            self.assertTrue(any(name in n for n in hits), name)


class AttributionAndTemplateTest(unittest.TestCase):
    def test_attribution_tables_reproduce_rows(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        for row, rel in (("en_gate", "results/attribution/en_gate.json"),
                         ("en_serving", "results/attribution/en_serving.json")):
            table = json.loads((ROOT / rel).read_text())
            self.assertEqual(table["precision"], data["rows"][row]["precision"])
            self.assertEqual(table["recall"], data["rows"][row]["recall"])
            self.assertEqual(table["f0.5"], data["rows"][row]["f0.5"])
            self.assertTrue(table["exact_official_matching"])
            self.assertEqual(sum(t["gold"] for t in table["by_type"]),
                             table["gold"])
            self.assertEqual(sum(t["matched"] for t in table["by_type"]),
                             table["correct"])

    def test_submission_template_is_valid(self):
        row = json.loads((ROOT / "submissions/row.template.json").read_text())
        for key in ("system", "lang", "runner", "row"):
            self.assertIn(key, row)
        r = row["row"]
        for key in ("precision", "recall", "f0.5", "rounds", "min_confidence",
                    "artifact_sha256", "ms_per_sentence_p50",
                    "ms_per_sentence_p95", "peak_rss_mb", "ci"):
            self.assertIn(key, r)
        ci = r["ci"]
        for key in ("f0.5_ci", "replicates", "seed"):
            self.assertIn(key, ci)
        self.assertEqual(len(ci["f0.5_ci"]), 2)
        # the template's ci block passes the repo validator
        import check_grammar
        self.assertEqual(check_grammar.validate_ci(ci), [])


if __name__ == "__main__":
    unittest.main()
