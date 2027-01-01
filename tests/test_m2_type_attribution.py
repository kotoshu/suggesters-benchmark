"""Tests for m2_type_attribution.py (#518).

All fixtures are synthetic: neither the CoNLL-14 data nor m2scorer is
redistributed in this repository. The m2scorer integration path is
exercised with a small synthetic levenshtein stub written into a temp
directory; the real official scorer is not needed by the test suite.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bootstrap_ci  # noqa: E402
import m2_type_attribution as m2  # noqa: E402

M2_FIXTURE = """\
S He go to school .
A 1 2|||SVA|||goes|||REQUIRED|||-NONE-|||0

S I saw a cat .
A 2 3|||ArtOrDet|||the|||REQUIRED|||-NONE-|||0

S She have a dog .
A 1 2|||SVA|||has|||REQUIRED|||-NONE-|||0

S The cat sat .
A -1 -1|||noop|||-NONE-|||REQUIRED|||-NONE-|||0
"""

# Matches SVA in sentences 1 and 3; proposes "an" at the ArtOrDet span
# (same-span false positive); adds an unrelated edit in sentence 4.
SYSTEM_WITH_FP = """\
He goes to school .
I saw an cat .
She has a dog .
The cat sit .
"""

# Matches SVA in sentences 1 and 3; misses ArtOrDet; leaves sentence 4 clean.
SYSTEM_CLEAN_MISS = """\
He goes to school .
I saw a cat .
She has a dog .
The cat sat .
"""

MULTI_ANNOTATOR_M2 = """\
S I saw a cat .
A 2 3|||ArtOrDet|||the|||REQUIRED|||-NONE-|||0
A 2 3|||ArtOrDet|||an|||REQUIRED|||-NONE-|||1
"""

STUB_LEVENSHTEIN = '''\
"""Minimal stand-in for m2scorer's levenshtein.py: one edit per sentence."""


def levenshtein_matrix(first, second, cost_ins=1, cost_del=1, cost_sub=2):
    return ((first, second), [])


def edit_graph(matrix, backpointers):
    src, cand = matrix
    pre = 0
    while pre < len(src) and pre < len(cand) and src[pre] == cand[pre]:
        pre += 1
    sufs = 0
    while (sufs < len(src) - pre and sufs < len(cand) - pre
           and src[len(src) - 1 - sufs] == cand[len(cand) - 1 - sufs]):
        sufs += 1
    s_end = len(src) - sufs
    c_end = len(cand) - sufs
    if pre == s_end and pre == c_end:
        return ([], [], {}, {})
    if pre == s_end:
        kind, orig, corr = "ins", "", " ".join(cand[pre:c_end])
    elif pre == c_end:
        kind, orig, corr = "del", " ".join(src[pre:s_end]), ""
    else:
        kind, orig, corr = "sub", " ".join(src[pre:s_end]), " ".join(cand[pre:c_end])
    edge = ((0, 0), (1, 1))
    return ([(0, 0), (1, 1)], [edge], {edge: 1},
            {edge: (kind, pre, s_end, orig, corr, 0)})


def merge_graph(V1, V2, E1, E2, dist1, dist2, edits1, edits2):
    return (V1, E1, dist1, edits1)


def transitive_arcs(V, E, dist, edits, max_unchanged_words=2, very_verbose=False):
    return (V, E, dist, edits)


def set_weights(E, dist, edits, gold_edits, verbose=False, very_verbose=False):
    out = dict(dist)
    for edge in E:
        e = edits[edge]
        edit = (e[1], e[2], e[3], e[4])
        for g in gold_edits:
            if (edit[0] == g[0] and edit[1] == g[1]
                    and edit[2] == g[2] and edit[3] in g[3]):
                out[edge] = -len(E)
                break
    return out


def best_edit_seq_bf(V, E, dist, edits, verby_verbose=False):
    seq = []
    for edge in reversed(E):
        e = edits[edge]
        if e[0] != "noop":
            seq.append((e[1], e[2], e[3], e[4]))
    return seq
'''


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "m2_type_attribution.py"), *args],
        capture_output=True, text=True)


class ParseM2Test(unittest.TestCase):
    def test_parses_types_and_drops_noop(self):
        with tempfile.TemporaryDirectory() as td:
            gold = Path(td) / "gold.m2"
            gold.write_text(M2_FIXTURE, encoding="utf-8")
            sources, gold_edits = m2.parse_m2(gold)
        self.assertEqual(sources, ["He go to school .", "I saw a cat .",
                                   "She have a dog .", "The cat sat ."])
        self.assertEqual(len(gold_edits), 4)
        first = gold_edits[0][0]
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0], (1, 2, "go", ["goes"], "SVA"))
        self.assertEqual(gold_edits[1][0][0][4], "ArtOrDet")
        self.assertEqual(gold_edits[3], {0: []})


class BuiltinAttributionTest(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.tmp = Path(self.td.name)
        self.gold = self.tmp / "gold.m2"
        self.gold.write_text(M2_FIXTURE, encoding="utf-8")
        self.sys_fp = self.tmp / "sys_fp.txt"
        self.sys_fp.write_text(SYSTEM_WITH_FP, encoding="utf-8")
        self.sys_miss = self.tmp / "sys_miss.txt"
        self.sys_miss.write_text(SYSTEM_CLEAN_MISS, encoding="utf-8")

    def tearDown(self):
        self.td.cleanup()

    def _run(self, system_path, *extra):
        out = self.tmp / "out.json"
        counts = self.tmp / "counts.json"
        proc = run_cli(str(system_path), str(self.gold), "--json", str(out),
                       "--counts", str(counts), *extra)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(out.read_text()), json.loads(counts.read_text()), proc.stdout

    def test_per_type_counts_with_false_positive(self):
        result, counts, stdout = self._run(self.sys_fp)
        self.assertEqual(result["method"], "builtin-difflib-approx")
        self.assertFalse(result["exact_official_matching"])
        self.assertEqual(result["sentences"], 4)
        self.assertEqual(result["correct"], 2)
        self.assertEqual(result["proposed"], 4)
        self.assertEqual(result["gold"], 3)
        self.assertAlmostEqual(result["precision"], 0.5)
        self.assertAlmostEqual(result["recall"], 0.6667, places=4)
        self.assertAlmostEqual(result["f0.5"], 0.5263, places=4)
        self.assertEqual(result["untagged_false_positives"], 1)

        rows = {r["type"]: r for r in result["by_type"]}
        self.assertEqual(set(rows), {"SVA", "ArtOrDet"})
        sva = rows["SVA"]
        self.assertEqual((sva["gold"], sva["matched"], sva["missed"], sva["proposed"]),
                         (2, 2, 0, 2))
        self.assertEqual((sva["precision"], sva["recall"], sva["f0.5"]), (1.0, 1.0, 1.0))
        art = rows["ArtOrDet"]
        self.assertEqual((art["gold"], art["matched"], art["missed"], art["proposed"]),
                         (1, 0, 1, 1))
        self.assertEqual((art["precision"], art["recall"], art["f0.5"]), (0.0, 0.0, 0.0))
        self.assertEqual(art["share_of_misses"], 1.0)
        self.assertEqual(result["false_positive_attribution"]["gold-span"], 1)
        self.assertEqual(result["false_positive_attribution"]["untagged"], 1)
        # per-type totals reconcile with the corpus totals
        self.assertEqual(sum(r["matched"] for r in result["by_type"]),
                         result["correct"])
        self.assertEqual(sum(r["proposed"] for r in result["by_type"])
                         + result["untagged_false_positives"], result["proposed"])
        self.assertIn("ArtOrDet", stdout)

        # counts feed bootstrap_ci.py and reproduce the point estimates
        self.assertEqual(counts["sentences"], 4)
        p, r, f = bootstrap_ci.aggregate(counts["per_sentence"])
        self.assertAlmostEqual(p, result["precision"], places=4)
        self.assertAlmostEqual(r, result["recall"], places=4)
        self.assertAlmostEqual(f, result["f0.5"], places=4)

    def test_missed_type_reports_zero_recall(self):
        result, counts, _ = self._run(self.sys_miss)
        self.assertEqual(result["correct"], 2)
        self.assertEqual(result["proposed"], 2)
        self.assertEqual(result["gold"], 3)
        self.assertAlmostEqual(result["precision"], 1.0)
        self.assertAlmostEqual(result["recall"], 0.6667, places=4)
        self.assertAlmostEqual(result["f0.5"], 0.9091, places=4)
        rows = {r["type"]: r for r in result["by_type"]}
        art = rows["ArtOrDet"]
        self.assertEqual((art["gold"], art["matched"], art["missed"], art["proposed"]),
                         (1, 0, 1, 0))
        # no proposals -> m2scorer comp_p convention reports precision 1.0
        self.assertEqual(art["precision"], 1.0)
        self.assertEqual(art["recall"], 0.0)
        self.assertEqual(art["f0.5"], 0.0)
        self.assertEqual(result["untagged_false_positives"], 0)

    def test_unmatched_export(self):
        unmatched = self.tmp / "unmatched.jsonl"
        proc = run_cli(str(self.sys_miss), str(self.gold),
                       "--unmatched", str(unmatched))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        rows = [json.loads(line) for line in unmatched.read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["type"], "ArtOrDet")
        self.assertEqual(rows[0]["orig"], "a")
        self.assertEqual(rows[0]["corr"], ["the"])
        self.assertEqual(rows[0]["candidate"], "I saw a cat .")
        self.assertEqual(rows[0]["sentence"], 1)
        self.assertEqual((rows[0]["start"], rows[0]["end"]), (2, 3))

    def test_false_positive_attribution_rules(self):
        gold = [(3, 4, "a", ["the"], "ArtOrDet"),
                (7, 8, "x", ["y"], "Prep")]
        self.assertEqual(
            m2.attribute_false_positive((3, 4, "a", "an"), gold),
            ("ArtOrDet", "gold-span"))
        self.assertEqual(
            m2.attribute_false_positive((2, 5, "saw a", "saw"), gold),
            ("ArtOrDet", "gold-overlap"))
        self.assertEqual(
            m2.attribute_false_positive((0, 1, "I", "We"), gold),
            (None, "untagged"))

    def test_line_count_mismatch_fails(self):
        short = self.tmp / "short.txt"
        short.write_text("He goes to school .\n", encoding="utf-8")
        proc = run_cli(str(short), str(self.gold))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("line count mismatch", proc.stderr)


class MultiAnnotatorTest(unittest.TestCase):
    def test_annotator_matching_the_system_edit_is_chosen(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            gold = td / "gold.m2"
            gold.write_text(MULTI_ANNOTATOR_M2, encoding="utf-8")
            sources, gold_edits = m2.parse_m2(gold)
            self.assertEqual(set(gold_edits[0]), {0, 1})
            for system, expected in (("I saw an cat .", "an"),
                                     ("I saw the cat .", "the")):
                records = m2.score_corpus(sources, gold_edits, [system])
                self.assertEqual(len(records), 1)
                self.assertEqual(records[0]["gold"][0][3], [expected])
                core, per_sentence, _ = m2.summarize(records)
                self.assertEqual(core["correct"], 1)
                self.assertEqual(core["by_type"][0]["type"], "ArtOrDet")
                self.assertEqual(core["by_type"][0]["recall"], 1.0)
                self.assertEqual(per_sentence, [[1, 0, 0]])


class StubM2ScorerTest(unittest.TestCase):
    """Exercise the --m2scorer integration with a synthetic stub."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.tmp = Path(self.td.name)
        self.scripts = self.tmp / "m2scorer" / "scripts"
        self.scripts.mkdir(parents=True)
        (self.scripts / "levenshtein.py").write_text(STUB_LEVENSHTEIN, encoding="utf-8")
        (self.scripts / "m2scorer.py").write_text("# stub entry point\n", encoding="utf-8")
        self.gold = self.tmp / "gold.m2"
        self.gold.write_text(M2_FIXTURE, encoding="utf-8")
        self.system = self.tmp / "sys.txt"
        self.system.write_text(SYSTEM_WITH_FP, encoding="utf-8")

    def tearDown(self):
        self.td.cleanup()

    def test_path_forms_and_official_method_flag(self):
        for path in (self.scripts / "m2scorer.py", self.scripts, self.tmp / "m2scorer"):
            out = self.tmp / "out.json"
            proc = run_cli(str(self.system), str(self.gold),
                           "--m2scorer", str(path), "--json", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            result = json.loads(out.read_text())
            self.assertEqual(result["method"], "official-m2scorer")
            self.assertTrue(result["exact_official_matching"])
            self.assertEqual(result["correct"], 2)
            self.assertEqual(result["proposed"], 4)
            self.assertEqual(result["gold"], 3)
            rows = {r["type"]: r for r in result["by_type"]}
            self.assertEqual(rows["ArtOrDet"]["proposed"], 1)
            self.assertEqual(result["untagged_false_positives"], 1)

    def test_m2scorer_dir_alias(self):
        proc = run_cli(str(self.system), str(self.gold),
                       "--m2scorer-dir", str(self.tmp / "m2scorer"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("official-m2scorer", proc.stdout)

    def test_matches_fallback_on_single_edit_fixture(self):
        out_stub = self.tmp / "stub.json"
        out_builtin = self.tmp / "builtin.json"
        r1 = run_cli(str(self.system), str(self.gold),
                     "--m2scorer", str(self.scripts), "--json", str(out_stub))
        r2 = run_cli(str(self.system), str(self.gold), "--json", str(out_builtin))
        self.assertEqual(r1.returncode, 0, r1.stderr)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        a = json.loads(out_stub.read_text())
        b = json.loads(out_builtin.read_text())
        for key in ("precision", "recall", "f0.5", "correct", "proposed", "gold",
                    "untagged_false_positives", "by_type"):
            self.assertEqual(a[key], b[key], key)

    def test_missing_m2scorer_is_an_error_not_a_fallback(self):
        proc = run_cli(str(self.system), str(self.gold),
                       "--m2scorer", str(self.tmp / "nope"))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("--m2scorer", proc.stderr)
        self.assertEqual(proc.stdout, "")


if __name__ == "__main__":
    unittest.main()
