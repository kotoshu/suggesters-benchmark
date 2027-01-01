"""Tests for known_failures.py (#518)."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import known_failures  # noqa: E402

RESULTS = {
    "spec": "kotoshu.grammar-benchmark/v1",
    "measured": "2026-12-31",
    "environment": "test runner",
    "notes": [],
    "rows": {
        "en_gate": {
            "lang": "en", "model_repo": "kotoshu/grammar-en",
            "artifact_sha256": "abc123", "artifact_bytes": 1234,
            "slice": "conll14_sources.txt", "sentences": 10, "rounds": 4,
            "min_confidence": 0.0, "precision": 0.6, "recall": 0.4,
            "f0.5": 0.55, "scorer": "official M2 scorer",
        },
        "en_serving": {
            "lang": "en", "model_repo": "kotoshu/grammar-en",
            "artifact_sha256": "abc123", "artifact_bytes": 1234,
            "slice": "conll14_sources.txt", "sentences": 10, "rounds": 4,
            "min_confidence": 0.8, "precision": 0.65, "recall": 0.35,
            "f0.5": 0.56, "scorer": "official M2 scorer",
        },
        "de_gate": {
            "lang": "de", "model_repo": "kotoshu/grammar-de",
            "artifact_sha256": "def456", "artifact_bytes": 4321,
            "slice": "data/grammar/de.heldout.tsv", "sentences": 2, "rounds": 4,
            "min_confidence": 0.0, "precision": 0.9, "recall": 0.5,
            "f0.5": 0.8, "scorer": "strict span scorer (gold_score.py)",
        },
        "de_serving": {
            "lang": "de", "model_repo": "kotoshu/grammar-de",
            "artifact_sha256": "def456", "artifact_bytes": 4321,
            "slice": "data/grammar/de.heldout.tsv", "sentences": 2, "rounds": 4,
            "min_confidence": 0.0, "precision": 0.9, "recall": 0.5,
            "f0.5": 0.8, "scorer": "strict span scorer (gold_score.py)",
        },
    },
}

ATTRIBUTION = {
    "schema": "kotoshu.m2-type-attribution/v1",
    "method": "official-m2scorer",
    "exact_official_matching": True,
    "max_unchanged_words": 2,
    "sentences": 10,
    "precision": 0.6667, "recall": 0.6667, "f0.5": 0.6667,
    "correct": 2, "proposed": 3, "gold": 3,
    "untagged_false_positives": 1,
    "by_type": [
        {"type": "ArtOrDet", "gold": 1, "matched": 0, "missed": 1,
         "proposed": 1, "precision": 0.0, "recall": 0.0, "f0.5": 0.0,
         "share_of_misses": 1.0},
        {"type": "SVA", "gold": 2, "matched": 2, "missed": 0,
         "proposed": 2, "precision": 1.0, "recall": 1.0, "f0.5": 1.0,
         "share_of_misses": 0.0},
    ],
    "notes": [],
}

EXAMPLE = {
    "sentence": 1, "source": "I saw a cat .",
    "start": 2, "end": 3, "orig": "a", "corr": ["the"],
    "type": "ArtOrDet", "candidate": "I saw a cat .",
}


class CardGenerationTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.tmp = Path(self.td.name)
        self.results_path = self.tmp / "grammar.json"
        self.results = copy.deepcopy(RESULTS)
        self.results["rows"]["en_gate"]["ci"] = {
            "f0.5_ci": [0.51, 0.59],
            "precision_ci": [0.55, 0.65],
            "recall_ci": [0.35, 0.45],
            "replicates": 10000,
            "seed": 20260102,
            "alpha": 0.05,
            "method": "paired sentence-level bootstrap, percentile interval",
        }
        self.results_path.write_text(json.dumps(self.results), encoding="utf-8")
        self.attr_dir = self.tmp / "attribution"
        self.attr_dir.mkdir()
        (self.attr_dir / "en_gate.json").write_text(
            json.dumps(ATTRIBUTION), encoding="utf-8")
        self.examples_dir = self.tmp / "examples"
        self.examples_dir.mkdir()
        (self.examples_dir / "en_gate.jsonl").write_text(
            json.dumps(EXAMPLE) + "\n", encoding="utf-8")
        self.de_slice = self.tmp / "de.slice.tsv"
        self.de_slice.write_text(
            "Das ist ein satz .\tDas ist ein Satz .\n"
            "Gleicher satz .\tGleicher satz .\n"
            "Zweite zeile hier .\tZweite Zeile hier .\n",
            encoding="utf-8")
        self.out_dir = self.tmp / "cards"

    def tearDown(self):
        self.td.cleanup()

    def _run_cli(self, *extra):
        return subprocess.run(
            [sys.executable, str(ROOT / "known_failures.py"),
             "--results", str(self.results_path),
             "--out-dir", str(self.out_dir),
             "--attribution-dir", str(self.attr_dir),
             "--examples-dir", str(self.examples_dir),
             "--de-slice", str(self.de_slice), *extra],
            capture_output=True, text=True)

    def test_generates_card_per_row_and_index(self):
        proc = self._run_cli()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        for name in ("README.md", "en_gate.md", "en_serving.md",
                     "de_gate.md", "de_serving.md"):
            self.assertTrue((self.out_dir / name).exists(), name)
        index = (self.out_dir / "README.md").read_text(encoding="utf-8")
        for row in RESULTS["rows"]:
            self.assertIn(f"[{row}.md]({row}.md)", index)

    def test_attribution_table_ci_and_examples(self):
        self._run_cli()
        card = (self.out_dir / "en_gate.md").read_text(encoding="utf-8")
        self.assertIn("[0.5100, 0.5900]", card)
        self.assertIn("10,000 replicates", card)
        self.assertIn("seed 20260102", card)
        self.assertIn("| `ArtOrDet` | 1 | 0 | 1 | 1 | 0.0000 | 0.0000 | 0.0000 | 1.0000 |", card)
        self.assertIn("| `SVA` | 2 | 2 | 0 | 2 | 1.0000 | 1.0000 | 1.0000 | 0.0000 |", card)
        self.assertIn("Untagged false positives: 1", card)
        self.assertIn("Largest shares of missed gold edits: `ArtOrDet` 100.0%", card)
        self.assertIn("`a` -> `the`", card)
        self.assertNotIn("Not yet computed for this row", card)

    def test_placeholder_for_unattributed_en_row(self):
        self._run_cli()
        card = (self.out_dir / "en_serving.md").read_text(encoding="utf-8")
        self.assertIn("Not yet computed for this row", card)
        self.assertIn("not yet computed", card)
        self.assertIn("Prior error analysis (earlier checkpoint, not this row)", card)
        self.assertIn("ArtOrDet", card)
        self.assertIn("kotoshu/TODO.grammar/13-error-analysis.md", card)
        self.assertIn("--m2scorer", card)

    def test_german_card_placeholder_and_slice_examples(self):
        self._run_cli()
        card = (self.out_dir / "de_gate.md").read_text(encoding="utf-8")
        self.assertIn("no error-type labels", card)
        self.assertIn("Benchmark slice examples", card)
        self.assertIn("Das ist ein satz .", card)
        # identical pairs are not used as examples
        self.assertNotIn("Gleicher satz .", card)
        self.assertIn("Zweite zeile hier .", card)

    def test_check_mode_detects_drift(self):
        self.assertEqual(self._run_cli().returncode, 0)
        proc = self._run_cli("--check")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        card = self.out_dir / "en_gate.md"
        card.write_text(card.read_text(encoding="utf-8") + "\nextra\n",
                        encoding="utf-8")
        proc = self._run_cli("--check")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("STALE", proc.stderr)

    def test_committed_cards_are_current(self):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "known_failures.py"), "--check"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("known-failures cards are up to date", proc.stdout)


if __name__ == "__main__":
    unittest.main()
