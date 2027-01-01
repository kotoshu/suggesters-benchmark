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


if __name__ == "__main__":
    unittest.main()
