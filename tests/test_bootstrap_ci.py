"""Tests for gold_score.py counts and bootstrap_ci.py (#518)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bootstrap_ci  # noqa: E402
import gold_score  # noqa: E402


class GoldScoreCountsTest(unittest.TestCase):
    def test_sentence_counts_and_aggregate(self):
        gold = [("He go to school.", "He goes to school."),
                ("The cat sat.", "The cat sat."),
                ("She have a dog.", "She has a dog.")]
        system = ["He goes to school.", "The cat sat.", "She have a dog."]
        counts, kept = gold_score.score_corpus(gold, system)
        self.assertEqual(counts, [[1, 0, 0], [0, 0, 0], [0, 0, 1]])
        precision, recall, f05 = gold_score.aggregate(counts)
        self.assertAlmostEqual(precision, 1.0)
        self.assertAlmostEqual(recall, 0.5)
        self.assertAlmostEqual(f05, 0.8333, places=4)
        self.assertEqual(kept, 1)

    def test_inflation_guard_charges_all_system_edits(self):
        corrupted = "He go to school."
        corrected = "He goes to school now yes really extra many words"
        sys_edits = len(gold_score.edits(corrupted.split(), corrected.split()))
        gold_edits = len(gold_score.edits(corrupted.split(), "He goes to school.".split()))
        tp, fp, fn, kept = gold_score.sentence_counts(corrupted, "He goes to school.", corrected)
        self.assertEqual(tp, 0)
        self.assertEqual(fp, sys_edits)
        self.assertEqual(fn, gold_edits)
        self.assertEqual(kept, 0)


class BootstrapTest(unittest.TestCase):
    def setUp(self):
        # Six sentences: A corrects all, B half.
        self.a = [[1, 0, 0], [1, 0, 0], [0, 0, 1], [1, 0, 0], [0, 0, 1], [1, 0, 0]]
        self.b = [[1, 0, 0], [1, 0, 0], [0, 1, 1], [1, 0, 0], [0, 1, 1], [1, 0, 0]]

    def test_reproducible_with_fixed_seed(self):
        da1, _, _ = bootstrap_ci.bootstrap_counts(self.a, replicates=50, seed=7)
        da2, _, _ = bootstrap_ci.bootstrap_counts(self.a, replicates=50, seed=7)
        da3, _, _ = bootstrap_ci.bootstrap_counts(self.a, replicates=50, seed=8)
        self.assertEqual(da1, da2)
        self.assertNotEqual(da1["f0.5"], da3["f0.5"])

    def test_ci_brackets_the_point_estimate(self):
        da, db, dd = bootstrap_ci.bootstrap_counts(self.a, self.b, replicates=200, seed=1)
        pa, ra, fa = gold_score.aggregate(self.a)
        summary = bootstrap_ci.system_summary(self.a, da, 0.05, "a")
        self.assertEqual(summary["f0.5"], round(fa, 4))
        lo, hi = summary["f0.5_ci"]
        self.assertLessEqual(lo, summary["f0.5"])
        self.assertGreaterEqual(hi, summary["f0.5"])
        self.assertLessEqual(lo, hi)
        # A is better than B on this corpus, so the paired difference is positive.
        self.assertGreater(gold_score.aggregate(self.a)[2], gold_score.aggregate(self.b)[2])
        diff = bootstrap_ci.summarize_difference(dd, 0.05)["f0.5"]
        self.assertLessEqual(diff["ci"][0], diff["ci"][1])

    def test_identical_systems_have_zero_difference(self):
        _, _, dd = bootstrap_ci.bootstrap_counts(self.a, self.a, replicates=100, seed=3)
        diff = bootstrap_ci.summarize_difference(dd, 0.05)["f0.5"]
        self.assertEqual(diff["ci"], [0.0, 0.0])
        self.assertEqual(diff["p_value"], 1.0)

    def test_dominant_system_has_significant_positive_difference(self):
        # Every sentence: A matches the edit, B misses it or adds a false one.
        a = [[1, 0, 0]] * 40
        b = [[0, 1, 1]] * 40
        _, _, dd = bootstrap_ci.bootstrap_counts(a, b, replicates=200, seed=5)
        diff = bootstrap_ci.summarize_difference(dd, 0.05)["f0.5"]
        self.assertGreater(diff["ci"][0], 0.0)
        self.assertEqual(diff["p_value"], 0.0)

    def test_cli_gold_path_and_counts_path_agree(self):
        gold = [("He go to school.", "He goes to school."),
                ("The cat sat.", "The cat sat."),
                ("She have a dog.", "She has a dog.")]
        sys_a = ["He goes to school.", "The cat sat.", "She has a dog."]
        sys_b = ["He goes to school.", "The cat sat.", "She have a dog."]
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gold_tsv = td / "gold.tsv"
            gold_tsv.write_text("\n".join(f"{c}\t{cl}" for c, cl in gold) + "\n")
            (td / "a.txt").write_text("\n".join(sys_a) + "\n")
            (td / "b.txt").write_text("\n".join(sys_b) + "\n")
            out1 = td / "ci_gold.json"
            r1 = subprocess.run([sys.executable, str(ROOT / "bootstrap_ci.py"),
                                 "--gold", str(gold_tsv), "--system-a", str(td / "a.txt"),
                                 "--system-b", str(td / "b.txt"),
                                 "--replicates", "100", "--out", str(out1)],
                                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(out1.read_text()), json.loads(r1.stdout))
            # counts file route
            subprocess.run([sys.executable, str(ROOT / "gold_score.py"), str(gold_tsv),
                            str(td / "a.txt"), "--counts", str(td / "a.counts.json")],
                           capture_output=True, text=True, check=True)
            subprocess.run([sys.executable, str(ROOT / "gold_score.py"), str(gold_tsv),
                            str(td / "b.txt"), "--counts", str(td / "b.counts.json")],
                           capture_output=True, text=True, check=True)
            r2 = subprocess.run([sys.executable, str(ROOT / "bootstrap_ci.py"),
                                 "--counts-a", str(td / "a.counts.json"),
                                 "--counts-b", str(td / "b.counts.json"),
                                 "--replicates", "100"],
                                capture_output=True, text=True, check=True)
            d1 = json.loads(out1.read_text())
            d2 = json.loads(r2.stdout)
            self.assertEqual(d1["systems"]["a"]["f0.5"], d2["systems"]["a"]["f0.5"])
            self.assertEqual(d1["difference"]["f0.5"]["estimate"], d2["difference"]["f0.5"]["estimate"])
            self.assertEqual(d1["systems"]["a"]["f0.5_ci"], d2["systems"]["a"]["f0.5_ci"])


if __name__ == "__main__":
    unittest.main()
