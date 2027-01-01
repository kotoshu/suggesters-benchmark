"""Tests for check_grammar.py and the frozen-row CI comparison (#518)."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import check_grammar  # noqa: E402
import check_results  # noqa: E402

FROZEN = json.loads((ROOT / "results/grammar.json").read_text(encoding="utf-8"))
DE_GATE = FROZEN["rows"]["de_gate"]

CI_BLOCK = {
    "f0.5_ci": [0.7910, 0.8120],
    "precision_ci": [0.9600, 0.9760],
    "recall_ci": [0.4600, 0.4900],
    "replicates": 10000,
    "seed": 20260102,
    "alpha": 0.05,
    "method": "paired sentence-level bootstrap, percentile interval",
}


class ValidateCiTest(unittest.TestCase):
    def test_valid_block(self):
        self.assertEqual(check_grammar.validate_ci(CI_BLOCK), [])

    def test_minimal_block(self):
        self.assertEqual(
            check_grammar.validate_ci(
                {"f0.5_ci": [0.5, 0.6], "replicates": 100, "seed": 1}), [])

    def test_invalid_blocks(self):
        cases = [
            (None, "expected an object"),
            ({"replicates": 1, "seed": 1}, "missing f0.5_ci"),
            ({"f0.5_ci": [0.6, 0.5], "replicates": 1, "seed": 1}, "lower bound"),
            ({"f0.5_ci": [0.5, 1.5], "replicates": 1, "seed": 1}, "outside [0, 1]"),
            ({"f0.5_ci": [0.5], "replicates": 1, "seed": 1}, "[lo, hi]"),
            ({"f0.5_ci": [0.5, 0.6], "seed": 1}, "missing replicates"),
            ({"f0.5_ci": [0.5, 0.6], "replicates": 0, "seed": 1}, "must be positive"),
            ({"f0.5_ci": [0.5, 0.6], "replicates": 1}, "missing seed"),
            ({"f0.5_ci": [0.5, 0.6], "replicates": 1, "seed": 1,
              "alpha": 1.5}, "ci.alpha"),
            ({"f0.5_ci": [0.5, 0.6], "replicates": 1, "seed": 1,
              "method": " "}, "ci.method"),
        ]
        for block, needle in cases:
            errors = check_grammar.validate_ci(block)
            self.assertTrue(any(needle in e for e in errors),
                            (block, errors, needle))


class CompareRowsTest(unittest.TestCase):
    def test_identical_frozen_row_passes(self):
        self.assertEqual(check_grammar.compare_rows(DE_GATE, DE_GATE), [])

    def test_point_estimate_drift_and_tolerance(self):
        fresh = copy.deepcopy(DE_GATE)
        fresh["f0.5"] = DE_GATE["f0.5"] + 0.01
        drift = check_grammar.compare_rows(fresh, DE_GATE, tolerance=0.005)
        self.assertEqual(len(drift), 1)
        self.assertIn("f0.5", drift[0])
        self.assertIn("tolerance 0.005", drift[0])
        # within tolerance passes
        fresh["f0.5"] = DE_GATE["f0.5"] + 0.004
        self.assertEqual(check_grammar.compare_rows(fresh, DE_GATE, tolerance=0.005), [])

    def test_protocol_field_drift(self):
        for key, value in (("artifact_sha256", "0" * 64),
                           ("min_confidence", 0.5),
                           ("rounds", 1),
                           ("scorer", "other scorer"),
                           ("sentences", 1499)):
            fresh = copy.deepcopy(DE_GATE)
            fresh[key] = value
            drift = check_grammar.compare_rows(fresh, DE_GATE)
            self.assertTrue(any(key in d for d in drift), (key, drift))

    def test_frozen_ci_requires_matching_fresh_ci(self):
        frozen = copy.deepcopy(DE_GATE)
        frozen["ci"] = copy.deepcopy(CI_BLOCK)
        fresh = copy.deepcopy(DE_GATE)
        fresh["ci"] = copy.deepcopy(CI_BLOCK)
        self.assertEqual(check_grammar.compare_rows(fresh, frozen), [])

        missing = copy.deepcopy(DE_GATE)
        missing.pop("ci", None)
        drift = check_grammar.compare_rows(missing, frozen)
        self.assertIn("ci: missing from fresh row", drift)

        moved = copy.deepcopy(fresh)
        moved["ci"]["f0.5_ci"] = [0.7800, 0.8200]
        drift = check_grammar.compare_rows(moved, frozen, tolerance=0.005)
        self.assertTrue(any("ci.f0.5_ci" in d for d in drift), drift)

        meta = copy.deepcopy(fresh)
        meta["ci"]["replicates"] = 1000
        drift = check_grammar.compare_rows(meta, frozen)
        self.assertTrue(any("ci.replicates" in d for d in drift), drift)

        seed = copy.deepcopy(fresh)
        seed["ci"]["seed"] = 7
        drift = check_grammar.compare_rows(seed, frozen)
        self.assertTrue(any("ci.seed" in d for d in drift), drift)

        malformed = copy.deepcopy(fresh)
        del malformed["ci"]["seed"]
        drift = check_grammar.compare_rows(malformed, frozen)
        self.assertTrue(any("ci: missing seed" in d for d in drift), drift)

    def test_ci_tolerance_override(self):
        frozen = copy.deepcopy(DE_GATE)
        frozen["ci"] = copy.deepcopy(CI_BLOCK)
        fresh = copy.deepcopy(DE_GATE)
        fresh["ci"] = copy.deepcopy(CI_BLOCK)
        fresh["ci"]["f0.5_ci"] = [0.7800, 0.8200]
        self.assertTrue(check_grammar.compare_rows(fresh, frozen, tolerance=0.005))
        self.assertEqual(
            check_grammar.compare_rows(fresh, frozen, tolerance=0.005,
                                       ci_tolerance=0.05), [])

    def test_frozen_without_ci_accepts_valid_fresh_ci(self):
        frozen = copy.deepcopy(DE_GATE)
        frozen.pop("ci", None)
        fresh = copy.deepcopy(DE_GATE)
        fresh["ci"] = copy.deepcopy(CI_BLOCK)
        self.assertEqual(check_grammar.compare_rows(fresh, frozen), [])

    def test_frozen_without_ci_rejects_malformed_fresh_ci(self):
        frozen = copy.deepcopy(DE_GATE)
        frozen.pop("ci", None)
        fresh = copy.deepcopy(DE_GATE)
        fresh["ci"] = {"f0.5_ci": [0.5, 0.4], "replicates": 1, "seed": 1}
        drift = check_grammar.compare_rows(fresh, frozen)
        self.assertTrue(any("lower bound" in d for d in drift), drift)


class CheckGrammarCliTest(unittest.TestCase):
    def test_cli_ok_and_drift(self):
        frozen = {"rows": {"de_gate": copy.deepcopy(DE_GATE)}}
        fresh = copy.deepcopy(DE_GATE)
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "frozen.json").write_text(json.dumps(frozen), encoding="utf-8")
            fresh_path = td / "fresh.json"
            fresh_path.write_text(json.dumps(fresh), encoding="utf-8")
            base_cmd = [sys.executable, str(ROOT / "check_grammar.py"),
                        str(fresh_path), "--frozen", str(td / "frozen.json"),
                        "--row", "de_gate"]
            proc = subprocess.run(base_cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("OK: de_gate", proc.stdout)

            fresh["f0.5"] = 0.5
            fresh_path.write_text(json.dumps(fresh), encoding="utf-8")
            proc = subprocess.run(base_cmd, capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("DRIFT", proc.stderr)
            self.assertIn("f0.5", proc.stderr)

            proc = subprocess.run(
                [sys.executable, str(ROOT / "check_grammar.py"),
                 str(fresh_path), "--frozen", str(td / "frozen.json"),
                 "--row", "nope"], capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("no row", proc.stderr)


class ExistingCheckResultsTest(unittest.TestCase):
    def test_committed_suggest_results_reproduce_themselves(self):
        frozen = json.loads((ROOT / "results/suggest-en.json").read_text(encoding="utf-8"))
        self.assertEqual(check_results.compare(frozen, frozen, 0.01), [])
        proc = subprocess.run(
            [sys.executable, str(ROOT / "check_results.py"),
             str(ROOT / "results/suggest-en.json"),
             "--frozen", str(ROOT / "results/suggest-en.json"),
             "--tolerance", "0.01"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK: suggestion report within tolerance", proc.stdout)

    def test_committed_suggest_drift_is_reported(self):
        frozen = json.loads((ROOT / "results/suggest-en.json").read_text(encoding="utf-8"))
        report = json.loads(json.dumps(frozen))
        report["engines"]["kotoshu"]["nonword"]["top1"] -= 0.05
        drift = check_results.compare(report, frozen, 0.01)
        self.assertTrue(any("nonword/top1" in d for d in drift), drift)


if __name__ == "__main__":
    unittest.main()
