"""Tests for check_frozen_changes.py (#518)."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import check_frozen_changes as cfc  # noqa: E402

BASE = {
    "spec": "kotoshu.grammar-benchmark/v1",
    "notes": ["initial note"],
    "rows": {
        "en_gate": {"f0.5": 0.6, "artifact_sha256": "aaa"},
        "de_gate": {"f0.5": 0.8, "artifact_sha256": "bbb"},
    },
}

SUGGEST_BASE = {
    "note": "original note",
    "engines": {"kotoshu": {"nonword": {"top1": 0.88}}},
}


class CompareResultsTest(unittest.TestCase):
    def test_no_changes_passes(self):
        self.assertEqual(cfc.compare_results(BASE, copy.deepcopy(BASE)), [])

    def test_row_changed_without_note_fails(self):
        head = copy.deepcopy(BASE)
        head["rows"]["de_gate"]["f0.5"] = 0.81
        errors = cfc.compare_results(BASE, head)
        self.assertEqual(len(errors), 1)
        self.assertIn("de_gate", errors[0])

    def test_row_changed_with_matching_note_passes(self):
        head = copy.deepcopy(BASE)
        head["rows"]["de_gate"]["f0.5"] = 0.81
        head["notes"].append("de_gate: re-measured after the 2027-01-15 decode run")
        self.assertEqual(cfc.compare_results(BASE, head), [])

    def test_row_changed_with_unrelated_note_fails(self):
        head = copy.deepcopy(BASE)
        head["rows"]["de_gate"]["f0.5"] = 0.81
        head["notes"].append("en_gate: unrelated protocol note")
        errors = cfc.compare_results(BASE, head)
        self.assertEqual(len(errors), 1)
        self.assertIn("de_gate", errors[0])

    def test_ci_block_added_counts_as_row_change(self):
        head = copy.deepcopy(BASE)
        head["rows"]["en_gate"]["ci"] = {
            "f0.5_ci": [0.58, 0.62], "replicates": 10000, "seed": 20260102}
        errors = cfc.compare_results(BASE, head)
        self.assertTrue(any("en_gate" in e for e in errors), errors)
        head["notes"].append("en_gate: filled the ci block from counts run")
        self.assertEqual(cfc.compare_results(BASE, head), [])

    def test_row_removed_requires_note(self):
        head = copy.deepcopy(BASE)
        del head["rows"]["de_gate"]
        errors = cfc.compare_results(BASE, head)
        self.assertTrue(any("de_gate" in e and "removed" in e for e in errors), errors)
        head["notes"].append("de_gate: removed (artifact withdrawn)")
        self.assertEqual(cfc.compare_results(BASE, head), [])

    def test_new_row_needs_no_note(self):
        head = copy.deepcopy(BASE)
        head["rows"]["en_serving"] = {"f0.5": 0.61}
        self.assertEqual(cfc.compare_results(BASE, head), [])

    def test_note_only_change_passes(self):
        head = copy.deepcopy(BASE)
        head["notes"].append("schema note about ci blocks")
        self.assertEqual(cfc.compare_results(BASE, head), [])

    def test_replaced_note_counts_as_new(self):
        head = copy.deepcopy(BASE)
        head["rows"]["de_gate"]["f0.5"] = 0.81
        head["notes"] = ["de_gate: updated protocol note"]
        self.assertEqual(cfc.compare_results(BASE, head), [])


class CompareSuggestTest(unittest.TestCase):
    def test_engines_changed_without_note_update_fails(self):
        head = copy.deepcopy(SUGGEST_BASE)
        head["engines"]["kotoshu"]["nonword"]["top1"] = 0.881
        errors = cfc.compare_suggest(SUGGEST_BASE, head)
        self.assertEqual(len(errors), 1)
        self.assertIn("note", errors[0])

    def test_engines_changed_with_note_update_passes(self):
        head = copy.deepcopy(SUGGEST_BASE)
        head["engines"]["kotoshu"]["nonword"]["top1"] = 0.881
        head["note"] = "re-measured kotoshu 1.0.25"
        self.assertEqual(cfc.compare_suggest(SUGGEST_BASE, head), [])


class FrozenCheckCliTest(unittest.TestCase):
    def _run(self, base, head, base_suggest=None):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            (td / "base.json").write_text(json.dumps(base), encoding="utf-8")
            (td / "head.json").write_text(json.dumps(head), encoding="utf-8")
            cmd = [sys.executable, str(ROOT / "check_frozen_changes.py"),
                   "--base-file", str(td / "base.json"),
                   "--results", str(td / "head.json"),
                   "--suggest", str(td / "absent.json")]
            if base_suggest is not None:
                (td / "base-suggest.json").write_text(
                    json.dumps(base_suggest), encoding="utf-8")
                (td / "head-suggest.json").write_text(
                    json.dumps(head["_suggest"]), encoding="utf-8")
                cmd += ["--suggest-base-file", str(td / "base-suggest.json"),
                        "--suggest", str(td / "head-suggest.json")]
            return subprocess.run(cmd, capture_output=True, text=True)

    def test_cli_ok(self):
        proc = self._run(BASE, copy.deepcopy(BASE))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK", proc.stdout)

    def test_cli_fails_on_unannotated_row_change(self):
        head = copy.deepcopy(BASE)
        head["rows"]["en_gate"]["f0.5"] = 0.61
        proc = self._run(BASE, head)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("FROZEN ROW CHECK FAILED", proc.stderr)
        self.assertIn("en_gate", proc.stderr)

    def test_cli_suggest_check(self):
        head = copy.deepcopy(BASE)
        head["_suggest"] = copy.deepcopy(SUGGEST_BASE)
        head["_suggest"]["engines"]["kotoshu"]["nonword"]["top1"] = 0.9
        proc = self._run(BASE, head, base_suggest=SUGGEST_BASE)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("engines changed", proc.stderr)


if __name__ == "__main__":
    unittest.main()
