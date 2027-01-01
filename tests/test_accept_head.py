"""Tests for the shipped sentence-level accept head (#512): the gate row
decodes the tagger alone while the serving row honors serving.json."""
import json
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import grammar_bench  # noqa: E402


class GateProtocolTest(unittest.TestCase):
    def test_gate_disables_accept_head_only_at_zero_floor(self):
        self.assertTrue(grammar_bench.gate_decodes_model_only("0.0"))
        self.assertTrue(grammar_bench.gate_decodes_model_only("0"))
        self.assertTrue(grammar_bench.gate_decodes_model_only(0.0))
        self.assertFalse(grammar_bench.gate_decodes_model_only("serving"))
        self.assertFalse(grammar_bench.gate_decodes_model_only("0.8"))
        self.assertFalse(grammar_bench.gate_decodes_model_only("0.5"))
        self.assertFalse(grammar_bench.gate_decodes_model_only("0.25"))

    def test_decoder_reads_accept_head_switch(self):
        src = (ROOT / "grammar_decode.rb").read_text(encoding="utf-8")
        self.assertIn('ENV["ACCEPT_HEAD"] == "0"', src)
        self.assertIn("accept_head: accept_head", src)


class ShippedAcceptHeadRowTest(unittest.TestCase):
    def test_serving_row_records_accept_head(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        row = data["rows"]["en_serving"]
        self.assertEqual(row["min_confidence"], 0.8)
        head = row.get("accept_head")
        self.assertIsNotNone(head, "en_serving row must record the accept head")
        self.assertTrue(head["enabled"])
        self.assertEqual(head["threshold"], 0.5)
        self.assertEqual(
            head["sha256"],
            "7520003004dbb5993c9ea6cd61a93754d5652c0f641cdebd6da867255d22f645")
        # the gate row stays tagger-only and states no accept head
        self.assertEqual(data["rows"]["en_gate"]["min_confidence"], 0.0)
        self.assertNotIn("accept_head", data["rows"]["en_gate"])

    def test_protocol_note_names_en_serving_and_gate(self):
        data = json.loads((ROOT / "results/grammar.json").read_text())
        hits = [n for n in data["notes"]
                if "accept_head" in n and "en_serving" in n]
        self.assertTrue(hits, "no notes entry documents the accept-head row")
        self.assertTrue(any("en_gate" in n for n in hits))


if __name__ == "__main__":
    unittest.main()
