"""Tests for the per-row ci block: bootstrap_ci.py --row-json/--row-out and
grammar_bench.py's ci attachment and compare path (#518)."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bootstrap_ci  # noqa: E402
import check_grammar  # noqa: E402
import grammar_bench  # noqa: E402

FROZEN = json.loads((ROOT / "results/grammar.json").read_text(encoding="utf-8"))
DE_GATE = FROZEN["rows"]["de_gate"]

COUNTS = [[1, 0, 0], [0, 0, 1], [1, 0, 0], [0, 1, 0], [1, 0, 1]]


class BootstrapRowAttachTest(unittest.TestCase):
    def test_ci_block_from_bootstrap(self):
        result = {
            "method": "paired sentence-level bootstrap, percentile interval",
            "replicates": 100,
            "seed": 20260102,
            "alpha": 0.05,
            "systems": {"a": {
                "precision": 0.6, "recall": 0.5, "f0.5": 0.55,
                "precision_ci": [0.4, 0.8],
                "recall_ci": [0.3, 0.7],
                "f0.5_ci": [0.45, 0.65],
            }},
        }
        block = bootstrap_ci.ci_block_from_bootstrap(result)
        self.assertEqual(block["f0.5_ci"], [0.45, 0.65])
        self.assertEqual(block["precision_ci"], [0.4, 0.8])
        self.assertEqual(block["recall_ci"], [0.3, 0.7])
        self.assertEqual(block["replicates"], 100)
        self.assertEqual(block["seed"], 20260102)
        self.assertEqual(block["alpha"], 0.05)
        self.assertEqual(check_grammar.validate_ci(block), [])

    def test_cli_attaches_ci_to_row_without_changing_point_estimates(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            counts = td / "counts.json"
            counts.write_text(json.dumps(
                {"scorer": "gold_score strict span", "sentences": len(COUNTS),
                 "per_sentence": COUNTS}), encoding="utf-8")
            row = copy.deepcopy(DE_GATE)
            row["decode_seconds"] = 1.0
            row_path = td / "row.json"
            row_path.write_text(json.dumps(row, indent=1), encoding="utf-8")
            out_path = td / "row-with-ci.json"
            ci_path = td / "ci.json"
            proc = subprocess.run(
                [sys.executable, str(ROOT / "bootstrap_ci.py"),
                 "--counts-a", str(counts), "--replicates", "200",
                 "--seed", "7", "--row-json", str(row_path),
                 "--row-out", str(out_path), "--out", str(ci_path)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(out_path.read_text(encoding="utf-8"))
            ci = json.loads(ci_path.read_text(encoding="utf-8"))
            for key in ("lang", "model_repo", "artifact_sha256", "precision",
                        "recall", "f0.5", "decode_seconds"):
                self.assertEqual(out[key], row[key], key)
            self.assertEqual(check_grammar.validate_ci(out["ci"]), [])
            self.assertEqual(out["ci"]["replicates"], 200)
            self.assertEqual(out["ci"]["seed"], 7)
            self.assertEqual(out["ci"]["f0.5_ci"], ci["systems"]["a"]["f0.5_ci"])
            self.assertEqual(out["ci"]["precision_ci"],
                             ci["systems"]["a"]["precision_ci"])
            # the attached block compares equal to itself as a frozen row
            frozen = copy.deepcopy(row)
            frozen["ci"] = copy.deepcopy(out["ci"])
            self.assertEqual(check_grammar.compare_rows(out, frozen), [])

    def test_row_json_rejects_second_system(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            counts = td / "counts.json"
            counts.write_text(json.dumps({"per_sentence": COUNTS}), encoding="utf-8")
            row_path = td / "row.json"
            row_path.write_text(json.dumps(DE_GATE), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, str(ROOT / "bootstrap_ci.py"),
                 "--counts-a", str(counts), "--counts-b", str(counts),
                 "--replicates", "10", "--row-json", str(row_path),
                 "--row-out", str(td / "out.json")],
                capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("do not pass a second system", proc.stderr)


class GrammarBenchCiTest(unittest.TestCase):
    def test_compare_uses_check_grammar_protocol_and_ci(self):
        fresh = copy.deepcopy(DE_GATE)
        self.assertEqual(grammar_bench.compare(fresh, DE_GATE, 0.005), [])
        fresh["artifact_sha256"] = "different"
        drift = grammar_bench.compare(fresh, DE_GATE, 0.005)
        self.assertTrue(any("artifact_sha256" in d for d in drift), drift)

    def test_en_counts_flag_is_rejected_before_decode(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "grammar_bench.py"), "--lang", "en",
             "--counts", "/nonexistent/counts.json", "--model-dir", "/nonexistent"],
            capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--counts is for --lang de", proc.stderr)

    def test_help_lists_new_flags(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "grammar_bench.py"), "--help"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for flag in ("--decoded-out", "--counts", "--ci-json"):
            self.assertIn(flag, proc.stdout)


class CommittedMeasuredRowsTest(unittest.TestCase):
    """The frozen rows carry measured CI blocks backed by committed counts."""

    COUNTS_FOR_ROW = {
        "en_gate": "en_gate.json",
        "en_serving": "en_serving.json",
        "de_gate": "de_gate.json",
        "de_serving": "de_serving.json",
    }

    def test_every_frozen_row_has_a_valid_ci_block(self):
        for row_key, row in FROZEN["rows"].items():
            self.assertIn("ci", row, row_key)
            self.assertEqual(check_grammar.validate_ci(row["ci"]), [], row_key)
            self.assertEqual(row["ci"]["replicates"], 10000, row_key)
            self.assertEqual(row["ci"]["seed"], 20260102, row_key)
            for bound_key, point_key in (("precision_ci", "precision"),
                                         ("recall_ci", "recall"),
                                         ("f0.5_ci", "f0.5")):
                lo, hi = row["ci"][bound_key]
                self.assertLessEqual(lo, row[point_key], (row_key, bound_key))
                self.assertGreaterEqual(hi, row[point_key], (row_key, bound_key))

    def test_committed_counts_reproduce_frozen_point_estimates(self):
        for row_key, fname in self.COUNTS_FOR_ROW.items():
            data = json.loads(
                (ROOT / "results/counts" / fname).read_text(encoding="utf-8"))
            row = FROZEN["rows"][row_key]
            self.assertEqual(data["sentences"], row["sentences"], row_key)
            self.assertEqual(len(data["per_sentence"]), row["sentences"], row_key)
            p, r, f = bootstrap_ci.aggregate(data["per_sentence"])
            self.assertEqual(round(p, 4), round(row["precision"], 4), row_key)
            self.assertEqual(round(r, 4), round(row["recall"], 4), row_key)
            self.assertEqual(round(f, 4), round(row["f0.5"], 4), row_key)

    def test_attribution_files_reproduce_row_metrics(self):
        for row_key in ("en_gate", "en_serving"):
            attr = json.loads(
                (ROOT / "results/attribution" / f"{row_key}.json").read_text(
                    encoding="utf-8"))
            row = FROZEN["rows"][row_key]
            self.assertEqual(attr["schema"], "kotoshu.m2-type-attribution/v1")
            self.assertEqual(attr["method"], "official-m2scorer")
            self.assertTrue(attr["exact_official_matching"])
            self.assertEqual(attr["max_unchanged_words"], 2)
            for key in ("precision", "recall", "f0.5"):
                self.assertEqual(round(attr[key], 4), round(row[key], 4),
                                 (row_key, key))
            self.assertEqual(sum(t["matched"] for t in attr["by_type"]),
                             attr["correct"])
            self.assertEqual(
                sum(t["proposed"] for t in attr["by_type"])
                + attr["untagged_false_positives"], attr["proposed"])
            self.assertEqual(sum(t["gold"] for t in attr["by_type"]),
                             attr["gold"])
            self.assertIn("ArtOrDet", {t["type"] for t in attr["by_type"]})

    def test_committed_counts_reproduce_frozen_ci(self):
        # Replaying the bootstrap from the committed counts with the recorded
        # seed and replicates reproduces the frozen ci block to the digit.
        data = json.loads(
            (ROOT / "results/counts/de_gate.json").read_text(encoding="utf-8"))
        draws, _, _ = bootstrap_ci.bootstrap_counts(
            data["per_sentence"], replicates=10000, seed=20260102)
        summary = bootstrap_ci.summarize(draws, 0.05)
        ci = FROZEN["rows"]["de_gate"]["ci"]
        self.assertEqual(ci["f0.5_ci"], summary["f0.5"]["ci"])
        self.assertEqual(ci["precision_ci"], summary["precision"]["ci"])
        self.assertEqual(ci["recall_ci"], summary["recall"]["ci"])

    def test_paired_ci_file(self):
        paired = json.loads(
            (ROOT / "results/ci/en_gate_vs_serving.json").read_text(
                encoding="utf-8"))
        self.assertEqual(paired["difference"]["definition"], "a - b")
        gate = FROZEN["rows"]["en_gate"]["f0.5"]
        serving = FROZEN["rows"]["en_serving"]["f0.5"]
        estimate = paired["difference"]["f0.5"]["estimate"]
        self.assertAlmostEqual(estimate, gate - serving, delta=0.0002)
        lo, hi = paired["difference"]["f0.5"]["ci"]
        self.assertLessEqual(lo, hi)
        self.assertGreaterEqual(paired["difference"]["f0.5"]["p_value"], 0.0)
        self.assertLessEqual(paired["difference"]["f0.5"]["p_value"], 1.0)


if __name__ == "__main__":
    unittest.main()
