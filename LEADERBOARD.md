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

| system | lang | benchmark | P | R | F0.5 | rounds | MIN_CONF | scorer | artifact sha256 | model size | ms/sentence | peak RSS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kotoshu `grammar-en` v0.6.0 (gate) | en | CoNLL-14 (1,312) | 0.6630 | 0.4570 | **0.6082** | 4 | 0.0 | official M² | `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701` | 844,761,900 B | 169.2 | 3255.9 MB |
| kotoshu `grammar-en` v0.6.0 (serving) | en | CoNLL-14 (1,312) | 0.7069 | 0.4093 | **0.6172** | 4 | 0.8 | official M² | `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701` | 844,761,900 B | 157.6 | 3296.1 MB |
| kotoshu `grammar-de` (gate = serving) | de | `de.heldout.tsv` (1,500) | 0.9686 | 0.4748 | **0.8018** | 4 | 0.0 | strict span | `8427c45f84d34505e7e69b6f127fb473fe553b474d69c86c643c3fdac004699b` | 281,995,931 B | 61.8 | 1150.9 MB |

`ms/sentence` includes model load (one decode pass over the whole slice).
The German slice carries one edit per sentence, so the 4-round decode equals
the 1-round decode stated on the kotoshu grammar models page.

Known-failures cards for each measured row: [en_gate](cards/en_gate.md),
[en_serving](cards/en_serving.md), [de_gate](cards/de_gate.md),
[de_serving](cards/de_serving.md); index and generation notes in
[cards/README.md](cards/README.md). Each card carries the measured row, the
per-error-type table when attribution is available, and an honest placeholder
where it is not yet computed; `known_failures.py --check` keeps them in sync
with `results/grammar.json`.

## Per-release rows and CI

Rows in `results/grammar.json` are one measured artifact/slice protocol each
(artifact sha256, bytes, slice, sentences, rounds, min_confidence, scorer,
P/R/F0.5, timing/RSS). A row may carry an optional `ci` block
(`f0.5_ci`, optional `precision_ci` / `recall_ci`, `replicates`, `seed`,
optional `alpha` / `method`), filled by `bootstrap_ci.py` from the row's
per-sentence counts; the schema is stated in the `notes` of
`results/grammar.json` and the README. `check_grammar.py` compares a fresh row
with the frozen row (protocol/artifact fields exactly, point estimates within
`--tolerance`, and the `ci` block when the frozen row carries one). A pull
request that changes or removes an existing frozen row must also add a
`notes` entry naming that row, or `check_frozen_changes.py` in the tests
workflow fails it. On a grammar model release or artifact change, record the
re-measured row and CI block; `benchmark.yml` runs the German gate row and
checks it this way.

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

The boundary of the claim: the kotoshu rows are single-file ONNX taggers
that run on a CPU without a Python runtime and without network access. On
the one public benchmark they report, they sit about 3.6 to 4.8 points
below the 2019 GECToR baselines and well below the ensemble leaders; the
gap is stated, not explained away. The other languages' held-out
corruption benchmarks are constructed by the project and are not
comparable to a public leaderboard (see kotoshu.github.io/grammars).

## Submitting a row

1. Run the harness on your artifact with the pinned protocol:

   ```bash
   python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0 --json my-row.json
   ```

   For English, supply the official CoNLL-14 test data and the official M²
   scorer (`--conll14-dir`, `--m2scorer`).

2. Open a pull request that adds `my-row.json` under `submissions/` and a
   row to the measured table. When the row has a `ci` block (see
   [README.md](README.md), "Per-release benchmark rows and CI"), include it;
   any change to an existing row in `results/grammar.json` also needs a
   `notes` entry naming the row. The pull request is checked by the same
   harness in CI (`benchmark.yml`, `check_grammar.py`,
   `check_frozen_changes.py`); rows are merged when the numbers reproduce.
