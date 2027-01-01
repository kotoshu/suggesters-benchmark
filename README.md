# suggesters-benchmark

Open, reproducible benchmark for spelling **suggestion quality**: given a
human typo and its human correction, which engine puts the correction in
the top-k? Every claim kotoshu makes about beating Hunspell / SymSpell /
LanguageTool comes from this pipeline — and anyone can re-run it.

It also carries the **grammar correction lane**: decode a pinned input
slice with a published kotoshu grammar model through the gem's serving
path and score it with the protocol's scorer (official M² for English,
the strict span scorer elsewhere).

## What it measures

Top-1 / top-3 / top-5 exact-match (case-insensitive) of the human
correction, over two error classes:

- **nonword** — "helo" → "hello" (classic misspelling)
- **realword** — "there" → "their" (valid word, wrong word; the class
  context-free engines are bad at)

## Quickstart

```bash
pip install symspellpy
# 1. build eval splits locally (corpus is fetched, never committed here)
python3 extract_pairs.py --corpus typoCorpus.v1.0.0.jsonl --lang en --out data/
# 2. point lanes.yaml datasets at your splits, then
python3 benchmark.py --lanes lanes.yaml --lang en --max 2000
```

## Lanes

`lanes.yaml` is the entire configuration: add an engine lane to
benchmark a new contender, add a dataset lane for a new language.
The harness discovers lanes from the file so runs stay comparable.

Current lanes: **kotoshu** (Ruby ranking pipeline), **hunspell**
(ispell -a over LibreOffice dictionaries), **symspell** (symspellpy TOP
mode over the same frequency table kotoshu indexes), **languagetool**
(public API, bounded subsample), **quill** (pure-Python noisy-channel
suggester, English only; answers valid words too, see the lane note).

## Results (2026-09-21)

Environment: macOS arm64, Ruby 3.4, kotoshu 1.0.x (PR #226 ranking),
frequency lists from kotoshu/frequency-list-kelly (en = Kelly core +
wiki tail, 42,585 words; de = Wikimedia unigrams, 21,781 words).
Corpus: GitHub Typo Corpus v1.0.0 (Hagiwara & Mita, LREC 2020),
frozen splits, max 2000 nonword + 2000 realword pairs (en), 79/72 (de).

**English (2000 nonword / 2000 realword pairs)**

| engine | nonword top-1 | top-3 | top-5 | realword top-1 |
|---|---|---|---|---|
| **kotoshu** | **86.4%** | **94.4%** | **95.7%** | **9.4%** |
| SymSpell (TOP) | 85.4% | 85.4% | 85.4% | 4.4% |
| Hunspell | 78.5% | 93.6% | 95.1% | 7.4% |
| quill ¹ | 95.2% | 98.2% | 98.45% | 47.2% ² |

¹ quill-spell 0.6.0, run on Linux x86_64 (Python 3.11) with this repo's
`score()` on the same frozen splits (2000 + 2000 pairs).

² Not comparable with the rows above: quill also suggests alternatives
for valid words, while the other lanes return nothing for a word their
dictionary accepts, and the realword class consists only of valid
words. Hunspell forced to suggest for accepted words scores 15.3% /
41.5% / 50.7% realword top-1 / 3 / 5 on the same pairs.

**Re-run 2026-12-31, kotoshu lane, kotoshu 1.0.24** (HF Jobs
`cpu-performance`, x86-64, `ruby:3.4`, the same frozen splits, through the
`bench_kotoshu.rb` helper carried in this repo): nonword top-1 / top-3 /
top-5 **88.2 / 95.0 / 95.8%**, realword top-1 / top-3 / top-5
**9.45 / 11.2 / 11.85%** (2,000 + 2,000 pairs). These are the numbers
frozen in `results/suggest-en.json` for the CI drift check
(`.github/workflows/benchmark.yml`); the 2026-09-21 row above was measured
on an earlier 1.0.x release on macOS arm64.

**German (79 nonword / 72 realword pairs — thin, labelled)**

| engine | nonword top-1 | top-3 | top-5 | realword top-1 |
|---|---|---|---|---|
| SymSpell (TOP) | **73.4%** | 73.4% | 73.4% | 1.4% |
| kotoshu | 70.9% | **91.1%** | **92.4%** | **11.1%** |
| Hunspell | 54.4% | 74.7% | 77.2% | 5.6% |

Reproduce with `--max 2000` and the same frequency lists; numbers will
match to within corpus-build ordering noise.

## Fleet results (first wave, 2026-09-22)

Six languages. Field lanes: LibreOffice/wooorm Hunspell dictionaries +
the SAME published frequency lists the gem indexes. Small splits for
es/fr/pt/ru (labelled; corpus is thin there) — within-noise gaps are
notated rather than claimed as wins.

| lang | n(nonword) | kotoshu top1/top3/top5 | SymSpell top1 | Hunspell top1 |
|------|-----------|------------------------|---------------|---------------|
| en | 2000 | **86.4 / 94.4 / 95.7** | 85.4 | 78.5 |
| es | 71 | **76.1 / 87.3 / 87.3** | 74.7 | 59.2 |
| fr | 119 | **68.1 / 84.0 / 84.9** | 65.6 | 61.3 |
| ru | 304 | 74.0 / **86.8 / 88.2** | 75.0 | 70.7 |
| pt | 124 | 66.1 / 79.0 / **82.3** | 67.7 | 62.9 |
| de | 79 | 70.9 / **91.1 / 92.4** → **72.2 / 89.9 / 91.1** (C9 fold) | 73.4 | 54.4 |

kotoshu is #1 on nonword top-1 outright in en/es/fr; ru/pt sit within
split-size noise at top-1 while #1 at top-3/top-5. Real-word:
kotoshu leads en/de/pt/ru; Hunspell's morphology leads es/fr — the
context-bound frontier, quantified per language in
kotoshu/models-fasttext-onnx TODO.compare/8.

## Grammar correction lane

`grammar_bench.py` decodes a pinned input slice with a published grammar
model from `https://huggingface.co/kotoshu/grammar-<lang>`, through the
gem's serving path (`grammar_decode.rb`: `Kotoshu::Grammar::Tagger.from_dir`
+ `GectorDecoder`), and scores the output. Protocol per language is
declared under `grammar:` in `lanes.yaml`. `bootstrap_ci.py` puts paired
sentence-level confidence intervals on a row; `m2_type_attribution.py`
gives the official M² error-type breakdown for English decoded output
using the official scorer's own edit extraction.

Requirements: Ruby, `gem install kotoshu onnxruntime` (kotoshu 1.0.24 or
newer), Python 3 with `numpy` for the official M² scorer.

```bash
# German — strict span scorer over the 1,500 held-out corruption pairs
# committed in data/grammar/de.heldout.tsv (gate: 4 rounds, MIN_CONFIDENCE 0.0)
python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0

# English — official CoNLL-14 test data and the official M2 scorer
# (supplied by you; not redistributed here)
python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
    --rounds 4 --min-confidence 0.0

# calibrated serving row: leave MIN_CONFIDENCE unset so the artifact's
# serving.json min_confidence applies
python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py --rounds 4 --min-confidence serving
```

`--conll14-dir` carries `conll14_sources.txt` (1,312 sentences) and
`official-2014.combined.m2`, the official CoNLL-2014 shared-task test
data; `m2scorer.py` is the official scorer from
[nusnlp/m2scorer](https://github.com/nusnlp/m2scorer) (`--max_unchanged_words 2`).
`data/grammar/de.heldout.tsv` is the held-out German slice: 1,500
sentence pairs (`corrupted<TAB>clean`), one edit per sentence, from the
project's German corruption pack over German Wikipedia text
(CC BY-SA 4.0; the corruption labels are the project's own).

### Results (2026-12-31; intervals and latency distribution added 2027-01-02)

Decoded from the shipped artifacts on an x86-64 CPU runner (HF Jobs
`cpu-performance`, `ruby:3.4`, kotoshu 1.0.24 x86_64-linux platform gem,
onnxruntime 0.11.9). Frozen numbers, intervals and the exact per-row JSON
are in `results/grammar.json`; `decode_seconds` and `peak_rss_mb` include
model load.

**English — official CoNLL-14, official M² scorer, 1,312 sentences, 4 rounds**

| model | MIN_CONFIDENCE | P [95% CI] | R [95% CI] | F0.5 [95% CI] | ms/sentence incl load (p50 / p95) | peak RSS | artifact sha256 |
|---|---|---|---|---|---|---|---|
| `kotoshu/grammar-en` (gate) | 0.0 | 0.6630 [0.6434, 0.6828] | 0.4570 [0.4360, 0.4778] | **0.6082** [0.5899, 0.6264] | 169.2 (148.3 / 354.1) | 3255.9 MB | `45c1b050…149c701` |
| `kotoshu/grammar-en` (serving, 844,761,900 bytes) | 0.8 | 0.7069 [0.6859, 0.7282] | 0.4093 [0.3885, 0.4293] | **0.6172** [0.5975, 0.6366] | 157.6 (142.9 / 314.3) | 3296.1 MB | `45c1b050…149c701` |

**German — strict span scorer, `data/grammar/de.heldout.tsv`, 1,500 pairs, 4 rounds**

| model | MIN_CONFIDENCE | P [95% CI] | R [95% CI] | F0.5 [95% CI] | ms/sentence incl load (p50 / p95) | peak RSS | artifact sha256 |
|---|---|---|---|---|---|---|---|
| `kotoshu/grammar-de` (gate = serving, 281,995,931 bytes) | 0.0 | 0.9686 [0.9554, 0.9810] | 0.4748 [0.4493, 0.5004] | **0.8018** [0.7847, 0.8181] | 61.8 (54.0 / 122.9) | 1150.9 MB | `8427c45f…04699b` |

The same numbers are stated on the grammar models page
(`kotoshu.github.io/grammars`). `kotoshu/grammar-de` ships
`min_confidence: 0.0` in `serving.json`, so its gate and serving rows
coincide; the slice carries one edit per sentence (1,430 substitution
edits; 70 clean sentences), so the 4-round decode equals the 1-round decode
the page states. Every run prints the artifact SHA-256 it measured, so a
different artifact can never be mistaken for the pinned one. `p50 / p95`
are per-sentence decode wall times excluding model load, from the same
decode run (`grammar_decode.rb` `TIMINGS_OUT` via `grammar_bench.py`); on
the 2027-01-02 re-decode the point estimates reproduced the frozen table
within tolerance.

**English M² error types** (gate / serving; full tables in
`results/m2-types-en-{gate,serving}.json`): `Wci` is the largest miss
bucket (20.3% / 19.2% of misses; recall 0.157 / 0.127), then `Mec` (11.1% /
11.6%), `ArtOrDet` (9.0% / 9.3%) and `Prep` (7.6% / 8.1%). Recall is
highest on `Pform` (0.731), `ArtOrDet` (0.659) and `Prep` (0.642) at the
gate. The German slice has no M² error-type labels. `m2_type_attribution.py`
produces the breakdown with the official M² scorer's own edit extraction
and annotator selection; its corpus totals reproduce the official scorer
exactly.

### Confidence intervals and paired comparisons (#518)

`bootstrap_ci.py` puts an interval on a grammar row and on the difference
between two systems measured on the same sentences. It resamples sentences
with replacement (`--replicates`, default 10000; `--seed`, default
20260102; pure standard library, deterministic), recomputes precision,
recall and F0.5 from the per-sentence `(tp, fp, fn)` counts on each
replicate, and reports the percentile interval for each metric and for the
paired difference (system A - system B), which uses the same resampled
sentence indices for both systems. The two-sided p-value is the bootstrap
sign count with resolution `1 / replicates`.

```bash
# keep one system's per-sentence counts while scoring (strict span path)
python3 gold_score.py data/grammar/de.heldout.tsv decoded-a.txt --counts counts-a.json

# 95% interval for one system, and the paired difference a - b
python3 bootstrap_ci.py --gold data/grammar/de.heldout.tsv \
    --system-a decoded-a.txt --system-b decoded-b.txt \
    --label-a current --label-b candidate --out ci.json

# or from saved counts files
python3 bootstrap_ci.py --counts-a counts-a.json --counts-b counts-b.json
```

English per-sentence counts come from `m2_type_attribution.py --counts`,
which imports the official M² scorer's edit extraction and annotator
selection and records the per-sentence increments of its sequential pass;
the totals reproduce the official scorer to four decimals. The official M²
scorer itself prints corpus-level totals only, and its annotator choice is
cumulative, so these increments are the scorer's sequential decomposition.
`gold_score.py --counts` writes the strict-span counts.

Measured intervals are in `results/ci-en.json` and `results/ci-de.json`.
English gate − serving on the same 1,312 sentences: F0.5 −0.0090
[−0.0184, 0.0005], p = 0.060; precision −0.0439 [−0.0562, −0.0320],
p < 0.001; recall +0.0478 [0.0390, 0.0571], p < 0.001 — the 0.8 floor
changes the operating point toward precision, and the F0.5 difference is
not resolved at 95%. The point estimates reproduce `gold_score.py` to the
digit (a test pins it). `python3 -m unittest discover -s tests` runs the
scorer and bootstrap tests (the `tests` workflow runs the same command on
every push and pull request).

[LEADERBOARD.md](LEADERBOARD.md) carries the on-device grammar-correction
leaderboard built on this lane: the measured rows with 95% intervals,
latency distributions and peak RSS, the full M² error-type tables, the
published reference rows (attributed, not on-device), the boundary of the
claim, and the submission route (`submissions/`, template and review
checklist) for outside systems.

[paper/kotoshu-2027-technical-report.md](paper/kotoshu-2027-technical-report.md)
is the system and methodology technical report: the serving-path
measurement law, confidence intervals and M² error-type attribution, the
English ladder and the published comparison, the multilingual calibration
sweep, the negative results (real-word ladder, FCE candidate,
quantization), provenance, and the boundary of the on-device claim. The
BEA 2027 call for papers was not published as of 2027-01-02; the paper is
not submitted.

## License

MIT. The GitHub Typo Corpus has its own terms — fetch it separately
and do not redistribute splits. `data/grammar/de.heldout.tsv` is derived
from German Wikipedia text and carries CC BY-SA 4.0; the official
CoNLL-2014 test data and the M2 scorer are not redistributed here.

## Reproducing the frozen splits

The frozen split files (`eval/realword/<lang>.suggest-{nonword,realword}.json`)
are NOT in this repository — the canonical copies live in the
[kotoshu/models-fasttext-onnx](https://github.com/kotoshu/models-fasttext-onnx)
checkout at `eval/realword/` (sha256 at `3dc43a6`: nonword
`9179cc3d84721b91f345958b1ac6e0b9135c74c618a89573ff1406b10dcc61f5`,
realword `9272f68c355b4d1f4bb9d73d4c785c13cf4f4eac58e7f7ff05bb8a8a25047c33`).
They were built by that repo's canonical pipeline
(`scripts/fetch_corpus.py` + `scripts/extract_suggest_pairs.py`, which
classify by that repo's fastText model vocabulary).

Two supported setups:

1. **Canonical (byte-exact)** — clone both repos side by side (the
   `benchmark.py` default layout expects `models-fasttext-onnx` as the
   script's parent directory's sibling carrying `eval/` and `models/`),
   or point `BENCH_DATA_DIR` at any directory carrying that layout:

   ```
   git clone https://github.com/kotoshu/models-fasttext-onnx
   BENCH_DATA_DIR=/path/to/models-fasttext-onnx python3 benchmark.py --lang en
   ```

2. **Standalone rebuild (equivalent, not byte-exact)** — fetch the
   GitHub Typo Corpus v1.0.0 (`.jsonl.gz`) plus a word-per-line
   vocabulary for the language, then:

   ```
   python3 extract_pairs.py --corpus typoCorpus.v1.0.0.jsonl.gz \
       --lang en --vocab en_words.txt --out data/
   BENCH_DATA_DIR=$(pwd) python3 benchmark.py --lang en
   ```

`extract_pairs.py` reads the real GTC v1.0.0 schema
(`row["edits"][i]["src"/"tgt"]["text"]`, `.jsonl.gz`) and classifies
nonword/realword by your vocabulary; the frozen files' classification
used the canonical model vocabulary, so expect equivalent-but-not-
identical splits. Dictionary files for the hunspell lane go to
`BENCH_DICTS` (default `/tmp/bench-dicts`).
