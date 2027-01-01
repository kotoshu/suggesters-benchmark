# On-device grammar-correction leaderboard

One table for grammatical-error correction by systems that run on the device
— a single model file, CPU only, no network — measured on the public
protocol in this repository (`grammar_bench.py`, `lanes.yaml`). Published
reference rows that are *not* on-device are listed separately, attributed,
and are not comparable rows of the same class.

The benchmark is CoNLL-2014 for English (official M² scorer,
`--max_unchanged_words 2`, 1,312 sentences) and the held-out corruption
slice `data/grammar/de.heldout.tsv` for German (strict span scorer,
1,500 pairs; all 1,430 gold edits are single-token substitutions and 70
sentences are clean). Both decode through the kotoshu gem's serving path at
4 rounds; `MIN_CONFIDENCE 0.0` is the gate row, the artifact's
`serving.json` value is the calibrated serving row.

## Measured rows

Measured 2026-12-31 on an x86-64 CPU runner (HF Jobs `cpu-performance`,
`ruby:3.4`, kotoshu 1.0.24 x86_64-linux, onnxruntime 0.11.9). The latency
distribution was re-measured on the same runner on 2027-01-02 and the point
estimates reproduced the frozen table. Frozen numbers, intervals and the
exact per-row JSON are in `results/grammar.json`; the bootstrap outputs are
`results/ci-en.json` and `results/ci-de.json`.

| system | lang | benchmark | P [95% CI] | R [95% CI] | F0.5 [95% CI] | rounds | MIN_CONF | scorer | artifact sha256 | model size | ms/sentence incl load (p50 / p95) | peak RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kotoshu `grammar-en` v0.6.0 (gate) | en | CoNLL-14 (1,312) | 0.6630 [0.6434, 0.6828] | 0.4570 [0.4360, 0.4778] | **0.6082** [0.5899, 0.6264] | 4 | 0.0 | official M² | `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701` | 844,761,900 B | 169.2 (148.3 / 354.1) | 3255.9 MB |
| kotoshu `grammar-en` v0.6.0 (serving) | en | CoNLL-14 (1,312) | 0.7069 [0.6859, 0.7282] | 0.4093 [0.3885, 0.4293] | **0.6172** [0.5975, 0.6366] | 4 | 0.8 | official M² | `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701` | 844,761,900 B | 157.6 (142.9 / 314.3) | 3296.1 MB |
| kotoshu `grammar-de` (gate = serving) | de | `de.heldout.tsv` (1,500) | 0.9686 [0.9554, 0.9810] | 0.4748 [0.4493, 0.5004] | **0.8018** [0.7847, 0.8181] | 4 | 0.0 | strict span | `8427c45f84d34505e7e69b6f127fb473fe553b474d69c86c643c3fdac004699b` | 281,995,931 B | 61.8 (54.0 / 122.9) | 1150.9 MB |

Notes:

- `ms/sentence` includes model load (one decode pass over the whole slice).
  `p50 / p95` are per-sentence decode wall times excluding model load, from
  the same decode run (`grammar_decode.rb` `TIMINGS_OUT`, summarised by
  `grammar_bench.py` as `ms_per_sentence_p50` / `ms_per_sentence_p95`).
- The intervals are percentile 95% confidence intervals from a paired
  sentence-level bootstrap over 10,000 resamples (seed 20260102, alpha
  0.05; `bootstrap_ci.py`). The English per-sentence (tp, fp, fn) counts come
  from the official M² scorer's edit extraction and annotator selection
  (`m2_type_attribution.py --counts`); its corpus totals reproduce the
  official scorer to four decimals. The official M² scorer itself prints
  corpus totals only, and its annotator choice is cumulative, so the
  per-sentence values are the scorer's sequential decomposition. The German
  counts come from `gold_score.py --counts`.
- Paired comparison, English gate − serving on the same 1,312 sentences:
  F0.5 −0.0090 [−0.0184, 0.0005], p = 0.060; precision −0.0439
  [−0.0562, −0.0320], p < 0.001; recall +0.0478 [0.0390, 0.0571],
  p < 0.001. The 0.8 calibration floor moves the operating point toward
  precision; the F0.5 gain (0.6082 → 0.6172) is not resolved at 95% on
  1,312 sentences and is reported as an operating-point change.
- The German slice carries one edit per sentence, so the 4-round decode
  equals the 1-round decode stated on the kotoshu grammar models page.

## Error types (official M² categories)

The M² annotation carries CoNLL-14 error types, so this breakdown exists
only for the English rows. Counts are from `m2_type_attribution.py` over the
exact decoded outputs scored above; full tables are in
`results/m2-types-en-gate.json` and `results/m2-types-en-serving.json`.
The gold-edit total differs slightly between rows (2,781 gate / 2,717
serving) because the official scorer selects an annotator per sentence
against the cumulative score, and the cumulative state can select a
different annotator for a sentence under a different system output.

| error type | gold (gate) | hit (gate) | recall (gate) | miss share (gate) | gold (serving) | hit (serving) | recall (serving) | miss share (serving) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ArtOrDet | 399 | 263 | 0.659 | 9.0% | 387 | 237 | 0.612 | 9.3% |
| Mec | 384 | 216 | 0.562 | 11.1% | 379 | 193 | 0.509 | 11.6% |
| Wci | 364 | 57 | 0.157 | 20.3% | 354 | 45 | 0.127 | 19.2% |
| Prep | 321 | 206 | 0.642 | 7.6% | 309 | 179 | 0.579 | 8.1% |
| Nn | 225 | 118 | 0.524 | 7.1% | 218 | 106 | 0.486 | 7.0% |
| Rloc- | 143 | 46 | 0.322 | 6.4% | 132 | 37 | 0.280 | 5.9% |
| Vt | 131 | 58 | 0.443 | 4.8% | 132 | 45 | 0.341 | 5.4% |
| SVA | 124 | 74 | 0.597 | 3.3% | 121 | 69 | 0.570 | 3.2% |
| Vform | 117 | 47 | 0.402 | 4.6% | 116 | 40 | 0.345 | 4.7% |
| Pref | 100 | 36 | 0.360 | 4.2% | 101 | 30 | 0.297 | 4.4% |
| Wform | 82 | 33 | 0.402 | 3.2% | 86 | 32 | 0.372 | 3.4% |
| Trans | 77 | 22 | 0.286 | 3.6% | 79 | 18 | 0.228 | 3.8% |
| Ssub | 36 | 14 | 0.389 | 1.5% | 36 | 11 | 0.306 | 1.6% |
| V0 | 35 | 14 | 0.400 | 1.4% | 32 | 11 | 0.344 | 1.3% |
| Vm | 34 | 12 | 0.353 | 1.5% | 33 | 11 | 0.333 | 1.4% |
| Others | 33 | 2 | 0.061 | 2.1% | 32 | 1 | 0.031 | 1.9% |
| WOinc | 31 | 4 | 0.129 | 1.8% | 33 | 4 | 0.121 | 1.8% |
| Um | 29 | 1 | 0.035 | 1.8% | 25 | 0 | 0.000 | 1.6% |
| Pform | 26 | 19 | 0.731 | 0.5% | 27 | 16 | 0.593 | 0.7% |
| Npos | 23 | 8 | 0.348 | 1.0% | 22 | 6 | 0.273 | 1.0% |
| WOadv | 20 | 7 | 0.350 | 0.9% | 19 | 7 | 0.368 | 0.8% |
| Srun | 20 | 8 | 0.400 | 0.8% | 17 | 8 | 0.471 | 0.6% |
| Spar | 11 | 3 | 0.273 | 0.5% | 11 | 3 | 0.273 | 0.5% |
| Wtone | 8 | 2 | 0.250 | 0.4% | 8 | 2 | 0.250 | 0.4% |
| Sfrag | 4 | 1 | 0.250 | 0.2% | 4 | 1 | 0.250 | 0.2% |
| Smod | 3 | 0 | 0.000 | 0.2% | 3 | 0 | 0.000 | 0.2% |
| Wa | 1 | 0 | 0.000 | 0.1% | 1 | 0 | 0.000 | 0.1% |
| **total** | **2,781** | **1,271** | **0.457** | | **2,717** | **1,112** | **0.409** | |

Word choice and confusion (`Wci`) is the largest miss bucket — one in five
missed gold edits at the gate (recall 0.157) — followed by mechanics
(`Mec`, 11.1% of misses), articles/determiners (`ArtOrDet`, 9.0%) and
prepositions (`Prep`, 7.6%). Recall is highest on `Pform` (0.731),
`ArtOrDet` (0.659) and `Prep` (0.642). The stricter 0.8 serving floor lowers
recall in every large category while lifting precision. The German slice
has no M² error-type labels and no type breakdown exists for it.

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
  differ from this protocol, so the number cannot be placed beside the
  rows above.
- Small on-device taggers and small local LLMs are the same class. Any of
  them can submit a row with the harness commands below; a row on CoNLL-14
  through the official M² scorer and the serving path is what makes it
  comparable.

## Boundary of the claim

The kotoshu rows are single-file ONNX taggers that run on a CPU without a
Python runtime and without network access; on the one public benchmark they
report, they score F0.5 0.6082 [0.5899, 0.6264] at the gate and 0.6172
[0.5975, 0.6366] at the calibrated serving point. They sit about 3.6 to 4.8
points below the 2019 GECToR baselines and well below the ensemble leaders,
and that gap is several times the 95% confidence-interval half-width
(about 1.8–2.0 points): the gap is larger than sampling noise and is stated,
not explained away. The difference between the gate and serving rows
themselves is smaller than the interval and is not claimed as a quality
gain. The other languages' held-out corruption benchmarks are constructed
by the project and are not comparable to a public leaderboard; a system
measured on a different suite is not comparable with these rows.

## Submitting a row

1. Run the harness on your artifact with the pinned protocol and keep the
   decoded output and per-sentence counts in your own artifact store (the
   official CoNLL-14 test data is not redistributed here, so do not commit
   decoded English output or per-sentence counts derived from it):

   ```bash
   # German: strict span scorer over data/grammar/de.heldout.tsv
   python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0 \
     --save-decoded decoded-de.txt --counts counts-de.json --json my-row.json
   python3 bootstrap_ci.py --counts-a counts-de.json \
     --label-a my-system --out my-row.ci.json

   # English: supply the official CoNLL-14 test data and the official M²
   # scorer (--conll14-dir, --m2scorer); then M² error types and CI
   python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
     --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
     --rounds 4 --min-confidence 0.0 --save-decoded decoded-en.txt \
     --json my-row.json
   python3 m2_type_attribution.py decoded-en.txt \
     /path/to/conll14/official-2014.combined.m2 \
     --m2scorer-dir /path/to/m2scorer --json my-row.types.json \
     --counts counts-en.json
   python3 bootstrap_ci.py --counts-a counts-en.json \
     --label-a my-system --out my-row.ci.json
   ```

   `my-row.json` carries the artifact SHA-256, size, latency, p50/p95 and
   peak RSS measured in the same decode run; `--min-confidence serving`
   leaves `MIN_CONFIDENCE` unset so the artifact's `serving.json` applies.

2. Copy `submissions/row.template.json`, fill it with your row, the ci
   output and (for English) the M² type table paths, and open a pull
   request adding `submissions/<your-system>.json`. Do not commit decoded
   CoNLL-14 text, per-sentence English counts, the CoNLL-14 test data or
   the M² scorer. The pull request is re-run by the same harness in CI
   (`benchmark.yml`); rows are merged when the numbers reproduce.

3. Review checklist (also in `submissions/README.md`): the artifact is
   public with a pinned SHA-256 and a licence the submitter can
   redistribute; it runs on CPU with no network on the check path; the
   decode is 4 rounds, whitespace-tokenised, through the serving path or an
   implementation that reproduces it token-for-token; the gate row is
   `MIN_CONFIDENCE 0.0`, and the serving row states its operating point and
   how it was selected (if the threshold was tuned on CoNLL-14, say so);
   the CI is a paired sentence-level bootstrap with the seed and replicate
   count stated; for English the M² type table is present; latency and
   memory are reported from the same run with the runner named.
