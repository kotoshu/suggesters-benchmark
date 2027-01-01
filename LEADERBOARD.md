# On-device grammar-correction leaderboard

One table for grammatical-error correction by systems that run on the device
— a single model file, CPU only, no network — measured on the public
protocol in this repository (`grammar_bench.py`, `lanes.yaml`). Published
reference rows that are *not* on-device are listed separately, attributed,
and are not comparable rows of the same class.

The benchmark is CoNLL-2014 for English (official M² scorer,
`--max_unchanged_words 2`, 1,312 sentences) and the held-out corruption
slice `data/grammar/de.heldout.tsv` for German (strict span scorer,
1,500 pairs). Both decode through the kotoshu gem's serving path at 4
rounds; `MIN_CONFIDENCE 0.0` is the gate row, the artifact's
`serving.json` value is the calibrated serving row.

## Measured rows

Measured 2026-12-31 on an x86-64 CPU runner (HF Jobs `cpu-performance`,
`ruby:3.4`, kotoshu 1.0.24 x86_64-linux, onnxruntime 0.11.9). Frozen
numbers and the exact per-row JSON are in `results/grammar.json`.

| system | lang | benchmark | P | R | F0.5 | rounds | MIN_CONF | scorer | artifact sha256 | model size | ms/sentence incl load (p50 / p95) | peak RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kotoshu `grammar-en` v0.6.0 (gate) | en | CoNLL-14 (1,312) | 0.6630 | 0.4570 | **0.6082** | 4 | 0.0 | official M² | `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701` | 844,761,900 B | 169.2 (148.3 / 354.1) | 3255.9 MB |
| kotoshu `grammar-en` v0.6.0 (serving) | en | CoNLL-14 (1,312) | 0.7069 | 0.4093 | **0.6172** | 4 | 0.8 | official M² | `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701` | 844,761,900 B | 157.6 (142.9 / 314.3) | 3296.1 MB |
| kotoshu `grammar-de` (gate = serving) | de | `de.heldout.tsv` (1,500) | 0.9686 | 0.4748 | **0.8018** | 4 | 0.0 | strict span | `8427c45f84d34505e7e69b6f127fb473fe553b474d69c86c643c3fdac004699b` | 281,995,931 B | 61.8 (54.0 / 122.9) | 1150.9 MB |

`ms/sentence` includes model load (one decode pass over the whole slice).
`p50 / p95` are per-sentence decode wall times in milliseconds, excluding
model load, from the 2027-01-02 re-decode on the same runner
(`grammar_decode.rb` `TIMINGS_OUT`, summarised by `grammar_bench.py` as
`ms_per_sentence_p50` / `ms_per_sentence_p95`); the point estimates
reproduced the frozen rows within tolerance. The per-sentence distribution
is right-skewed: long sentences dominate the p95 tail. The German slice
carries one edit per sentence, so the 4-round decode equals the 1-round
decode stated on the kotoshu grammar models page.

Known-failures cards for each measured row: [en_gate](cards/en_gate.md),
[en_serving](cards/en_serving.md), [de_gate](cards/de_gate.md),
[de_serving](cards/de_serving.md); index and generation notes in
[cards/README.md](cards/README.md). The English cards carry the measured
per-error-type table (official M² matching); the German cards record that the
slice has no error-type labels and show short gold pairs. `known_failures.py
--check` keeps them in sync with `results/grammar.json`.

### 95% confidence intervals

Computed 2027-01-02 with `bootstrap_ci.py` (10,000 sentence-level bootstrap
replicates, seed 20260102, percentile interval) from the per-sentence counts
of a fresh decode on the same runner; the fresh rows reproduce the artifact
sha256 and point estimates above to the digit. The counts are committed in
`results/counts/`, and the `ci` blocks are in `results/grammar.json`.

| row | P | P 95% CI | R | R 95% CI | F0.5 | F0.5 95% CI |
|---|---|---|---|---|---|---|
| en_gate | 0.6630 | [0.6434, 0.6828] | 0.4570 | [0.4360, 0.4778] | 0.6082 | [0.5899, 0.6264] |
| en_serving | 0.7069 | [0.6859, 0.7282] | 0.4093 | [0.3885, 0.4293] | 0.6172 | [0.5975, 0.6366] |
| de_gate (= de_serving) | 0.9686 | [0.9554, 0.9810] | 0.4748 | [0.4493, 0.5004] | 0.8018 | [0.7847, 0.8181] |

Paired difference for the English gate minus serving rows on the same 1,312
sentences (`results/ci/en_gate_vs_serving.json`): F0.5 -0.0090, 95% CI
[-0.0184, 0.0005], bootstrap sign p = 0.0602; precision -0.0439, 95% CI
[-0.0562, -0.0320], p = 0.0 (0 of 10,000 replicates favour the gate); recall
+0.0478, 95% CI [0.0390, 0.0571], p = 0.0. So the gate-to-serving F0.5 move is
not distinguishable from zero at 5% on this slice, while serving trades lower
precision for higher recall.

## Per-release rows and CI

Rows in `results/grammar.json` are one measured artifact/slice protocol each
(artifact sha256, bytes, slice, sentences, rounds, min_confidence, scorer,
P/R/F0.5, timing/RSS). A row carries an optional `ci` block (`f0.5_ci`,
optional `precision_ci` / `recall_ci`, `replicates`, `seed`, optional `alpha` /
`method`), filled by `bootstrap_ci.py` from the row's per-sentence counts; all
four frozen rows carry measured blocks (2027-01-02). The schema is stated in
the `notes` of `results/grammar.json` and the README. `check_grammar.py`
compares a fresh row with the frozen row (protocol/artifact fields exactly,
point estimates within `--tolerance`, and the `ci` block when the frozen row
carries one). A pull request that changes or removes an existing frozen row
must also add a `notes` entry naming that row, or `check_frozen_changes.py` in
the tests workflow fails it. On a grammar model release or artifact change,
record the re-measured row and CI block; `benchmark.yml` runs the German gate
row and checks it this way.

## Error types (official M² categories)

The M² annotation carries CoNLL-14 error types, so this breakdown exists only
for the English rows. The full per-type tables are in `cards/en_gate.md` and
`cards/en_serving.md` (and the JSON in `results/attribution/`); a summary:

| error type | gold (gate) | recall (gate) | miss share (gate) | gold (serving) | recall (serving) | miss share (serving) |
|---|---:|---:|---:|---:|---:|---:|
| ArtOrDet | 399 | 0.659 | 9.0% | 387 | 0.612 | 9.3% |
| Mec | 384 | 0.562 | 11.1% | 379 | 0.509 | 11.6% |
| Wci | 364 | 0.157 | 20.3% | 354 | 0.127 | 19.2% |
| Prep | 321 | 0.642 | 7.6% | 309 | 0.579 | 8.1% |
| Nn | 225 | 0.524 | 7.1% | 218 | 0.486 | 7.0% |
| Rloc- | 143 | 0.322 | 6.4% | 132 | 0.280 | 5.9% |
| Vt | 131 | 0.443 | 4.8% | 132 | 0.341 | 5.4% |
| SVA | 124 | 0.597 | 3.3% | 121 | 0.570 | 3.2% |
| Vform | 117 | 0.402 | 4.6% | 116 | 0.345 | 4.7% |
| Pref | 100 | 0.360 | 4.2% | 101 | 0.297 | 4.4% |
| Wform | 82 | 0.402 | 3.2% | 86 | 0.372 | 3.4% |
| Trans | 77 | 0.286 | 3.6% | 79 | 0.228 | 3.8% |
| other 15 types | 314 | 0.303 | 14.5% | 303 | 0.267 | 13.8% |
| **total** | **2,781** | **0.457** | | **2,717** | **0.409** | |

Word choice and confusion (`Wci`) is the largest miss bucket — one in five
missed gold edits at the gate (recall 0.157) — followed by mechanics (`Mec`,
11.1%), articles/determiners (`ArtOrDet`, 9.0%) and prepositions (`Prep`,
7.6%). Recall is highest on `Pform` (0.731), `ArtOrDet` (0.659) and `Prep`
(0.642). The stricter 0.8 serving floor lowers recall in every large
category while lifting precision. The gold-edit total differs slightly
between rows (2,781 gate / 2,717 serving) because the official scorer
selects an annotator per sentence against the cumulative score. The German
slice carries no M² error-type labels (all 1,430 gold edits are single-token
substitutions; 70 clean sentences), so no type table exists for German.

## Published reference rows (not on-device)

These are published CoNLL-2014 F0.5 numbers for systems of other classes.
They are quoted for context, not measured by this harness, and no latency or
memory is claimed for them here.

| system | F0.5 | class | source |
|---|---|---|---|
| majority-voting ensemble of seven systems | 72.8 | ensemble of large models | Omelianchuk et al., BEA 2024 (NLP-progress CoNLL-2014 leaderboard) |
| GRECO | 71.12 | system combination chosen by quality estimation | Qorib and Ng, EMNLP 2023 (same leaderboard) |
| zero-shot prompt LLM (Claude Sonnet 4.5) | 67.05–67.08 | API LLM, zero-shot | BEA 2026 / EMNLP 2026 Findings (as reported on kotoshu.github.io/grammars) |
| GECToR | 65.3–66.5 | sequence tagger (large encoder, GPU-trained) | Omelianchuk et al., 2019 (same leaderboard) |
| LanguageTool 6.6 free | 0.168 | rule-based server | as reported on the kotoshu `grammar-en-cc` model card |

## On-device systems reported on other suites

These are on-device systems measured on their own suites, not on this
protocol. They are not comparable rows of the table above and are listed so
the invitation is explicit:

- Mindscend MindType — a 26.2M-parameter tagger, Apache-2.0; reported at
  F0.5 0.803 with 1.9% false positives on its own held-out suite (not
  CoNLL-14; as reported in the #516 context). The suite, scorer and decode
  differ from this protocol, so the number cannot be placed beside the rows
  above.
- Small on-device taggers and small local LLMs are the same class. Any of
  them can submit a row with the harness commands below; a row on CoNLL-14
  through the official M² scorer and the serving path is what makes it
  comparable.

## Boundary of the claim

The kotoshu rows are single-file ONNX taggers that run on a CPU without a
Python runtime and without network access. On the one public benchmark they
report, they score F0.5 0.6082 (95% CI [0.5899, 0.6264]) at the gate and
0.6172 ([0.5975, 0.6366]) at the calibrated serving point. They sit about
3.6 to 4.8 points below the 2019 GECToR baselines and well below the
ensemble leaders, and that gap is several times the 95% confidence-interval
half-width (about 1.8–2.0 points): the gap is larger than sampling noise and
is stated, not explained away. The difference between the gate and serving
rows themselves is smaller than the interval and is not claimed as a quality
gain. The other languages' held-out corruption benchmarks are constructed
by the project and are not comparable to a public leaderboard; a system
measured on a different suite is not comparable with these rows (see
kotoshu.github.io/grammars).

## CJK spelling candidate lane (issue #531)

Candidate coverage of the Chinese pinyin/homophone layer, measured
2027-01-02 on macOS arm64 (Ruby 4.1.0, kotoshu 1.0.24) and frozen in
`results/cjk-homophone.json`. These are **candidate-coverage rows, not
correction-accuracy rows**: the layer generates same-length dictionary
words over one variant-pure frequency list (zh-Hans-CN, 90,380 words)
by replacing one or two characters with pinyin homophones, ranked by
(substitutions, frequency rank). No context scorer ships, so the rows
measure whether the right word is reachable and how highly it ranks,
not whether a single candidate would be chosen.

Data: CSCD-NS test split (5,000 rows) and a deterministic stride-100
sample across the four LCSTS-IME-2M parts (20,300 rows read), from the
private `kotoshu/cscd-ns` mirror; only aggregate counts are published.
"Changed pairs" are aligned minimal edit spans; strict = same pinyin
syllable including tone, toneless = tone ignored, fuzzy = toneless plus
the Mandarin confusable pairs (z/zh, c/ch, s/sh, n/l, en/eng, in/ing,
an/ang, ian/iang, uan/uang).

| dataset | edited rows | changed char pairs | strict | toneless | fuzzy | char hit@1 / @10 (toneless) | word hit@1 / @10 (toneless) | word hit@10 (fuzzy) | mean ms |
|---|---:|---:|---:|---:|---:|---|---|---|---:|
| CSCD-NS test | 2,303 | 2,528 | 0.5850 | 0.8394 | 0.8964 | 0.2869 / 0.7140 | 0.3516 / 0.7253 | 0.8462 | 0.066 |
| LCSTS-IME-2M stride-100 sample | 17,649 | 29,229 | 0.3865 | 0.8607 | 0.9082 | 0.3516 / 0.7703 | 0.4568 / 0.7810 | 0.8505 | 0.212 |

"strict / toneless / fuzzy" are the share of changed character pairs
that are homophones at each level. Character candidates cover
single-change rows whose right character is a one-character lexicon
entry (n = 2,091 and 9,071); word candidates cover aligned spans of two
or more characters whose right form is in the lexicon and needs one or
two substitutions (n = 91 and 3,297). IME-injected errors are mostly
toneless homophones (86.1% of pairs) while native-speaker errors also
include ~10% non-homophone (visual or grammatical) edits. Full
per-level hit rates, span counts and method are in the kotoshu
repository (`eval/cjk/README.md`, `eval/cjk/results.json`).

Related lane results recorded elsewhere: the Korean spacing rule tier
(original rules, `Kotoshu::Grammar::KoreanSpacing`) emits 2 findings on
a 122,073-character Korean Wikipedia excerpt, both genuine spacing
errors in the source text, 0 false positives by inspection; no cleared
Japanese real-error dataset ships (JWTD remains research-licensed, the
grammar-cjk v11 JWTD row is unchanged at 0.319).

## Submitting a row

1. Run the harness on your artifact with the pinned protocol. Keep decoded
   output and per-sentence counts in your own artifact store: the official
   CoNLL-14 test data is not redistributed here, so do not commit decoded
   English output or per-sentence English counts.

   ```bash
   # German: strict span scorer over data/grammar/de.heldout.tsv
   python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0 \
     --counts my-counts.json --json my-row.json
   python3 bootstrap_ci.py --counts-a my-counts.json \
     --row-json my-row.json --row-out my-row-row.json \
     --label-a my-system --out my-row-ci.json

   # English: supply the official CoNLL-14 test data and the official M2
   # scorer (--conll14-dir, --m2scorer); then CI and M2 error types
   python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
     --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
     --rounds 4 --min-confidence 0.0 --decoded-out decoded-en.txt \
     --json my-row.json
   python3 m2_type_attribution.py decoded-en.txt \
     /path/to/conll14/official-2014.combined.m2 \
     --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
     --json my-row.types.json --counts my-counts.json
   python3 bootstrap_ci.py --counts-a my-counts.json \
     --row-json my-row.json --row-out my-row-row.json \
     --label-a my-system --out my-row-ci.json
   ```

   `--min-confidence serving` leaves `MIN_CONFIDENCE` unset so the
   artifact's `serving.json` applies. The row JSON carries the artifact
   SHA-256, size, latency, p50/p95 and peak RSS measured in the same decode
   run; `--ci-json my-row-ci.json` attaches the `ci` block to the row.

2. Copy `submissions/row.template.json`, fill it in, and open a pull request
   adding `submissions/<your-system>.json` and a row to the measured table.
   Include the `ci` block and, for English, the M² error-type table path;
   any change to an existing row in `results/grammar.json` also needs a
   `notes` entry naming the row. The pull request is checked by the same
   harness in CI (`benchmark.yml`, `check_grammar.py`,
   `check_frozen_changes.py`); rows are merged when the numbers reproduce.
   The commands and the review checklist are also in
   [submissions/README.md](submissions/README.md).

3. Review checklist: the artifact is public with a pinned SHA-256 and a
   licence the submitter can redistribute; it runs on CPU with no network on
   the check path; the decode is 4 rounds, whitespace-tokenised, through the
   serving path or an implementation that reproduces it token-for-token; the
   gate row is `MIN_CONFIDENCE 0.0`, and the serving row states its operating
   point and how it was selected (if threshold-tuned on CoNLL-14, say so);
   the CI is a paired sentence-level bootstrap with the seed and replicate
   count stated; for English the M² type table is present; latency and
   memory are reported from the same run with the runner named.

## No outside submissions yet

No outside row has been submitted as of 2027-01-02. The on-device class —
Mindscend MindType-style taggers and small local LLMs — is invited; see
"On-device systems reported on other suites" above for why a row on a
different suite is not comparable until it runs this harness.
