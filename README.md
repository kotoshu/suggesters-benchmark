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

## Ranking experiments (#532, 2027-01-02)

Three suggestion-ranking changes from `kotoshu/kotoshu#532` were measured
on the public English splits before the adoption decision; full JSON in
`results/ranking-532.json`. Environment: HF Jobs `cpu-performance`
(x86-64), `ruby:3.4`. Phonetics and personalization arms ran the
`feat/ranking-personal` branch; typo-retrieval arms ran the published
kotoshu 1.0.24 x86_64-linux gem + onnxruntime 0.11.9 (identical ranking
code), plus a branch-default arm on our branch with the installed native
extension. Splits are the first N pairs of
`en.suggest-{nonword,realword}.json` from kotoshu/models-fasttext-onnx
main.

### Phonetic key: Soundex vs Metaphone (`--max 1000`, n=1000/class)

| phonetic key | nonword top-1/3/5 | realword top-1/3/5 |
|---|---|---|
| Soundex (default) | 0.9010 / 0.9530 / 0.9600 | 0.1430 / 0.1610 / 0.1660 |
| Metaphone (`KOTOSHU_PHONETIC_ALGORITHM=metaphone`) | 0.9010 / 0.9530 / 0.9600 | 0.1430 / 0.1610 / 0.1660 |

Verdict: **null** — the phonetic tail does not change the final top-k
slate on this benchmark. Soundex stays the default; the original
Metaphone-class encoder (English + German rules, unit-tested against
reference pairs) ships behind the opt-in switch.

### Typo retrieval: off vs on (`--max 300`, n=300/class)

| arm | nonword top-1/3/5 | realword top-1/3/5 |
|---|---|---|
| off (shipped default, before and after this evaluation) | 0.9467 / 0.9767 / 0.9800 | 0.2267 / 0.2467 / 0.2467 |
| on (`KOTOSHU_TYPO_RETRIEVAL=1`) | 0.9467 / 0.9767 / 0.9800 | 0.3467 / 0.5267 / 0.6467 |
| promotion candidate (branch default with en promoted; reverted) | 0.9467 / 0.9767 / 0.9800 | 0.3467 / 0.5267 / 0.6467 |

Verdict: **measured gain, not promoted** — with the layer on, realword
top-1/3/5 improves by +12.0 / +28.0 / +40.0 points with nonword unchanged
on this prefix, and the promotion candidate reproduces the on-arm numbers
exactly. Promoting it to the English default was reverted: with the typo
artifacts cached, the native-suite gate showed `suggest` answering
correctly spelled words and emitting out-of-dictionary tier candidates
(e.g. `definately` -> `definatly`), breaking the dictionary-grounding and
empty-slate contract checks. No default changed; the layer stays opt-in
(`KOTOSHU_TYPO_RETRIEVAL`) in every language.

### Local personalization (synthetic user-edit log, n=200/class)

For each pair the base slate is queried, the correction is accepted once
for that exact typo (or recorded as a personal word) and the query is
repeated. Synthetic by construction: it models a user repeating a typo
they already accepted; no real user data is involved.

| class | n | baseline top-1/3/5 | after accept-once top-1/3/5 | after personal word top-1/3/5 | rerankable top-1 misses fixed |
|---|---|---|---|---|---|
| nonword | 200 | 0.9550 / 0.9850 / 0.9900 | 1.0000 / 1.0000 / 1.0000 | 0.9950 / 0.9950 / 0.9950 | 9 / 9 |
| realword | 200 | 0.2650 / 0.2850 / 0.2850 | 0.2950 / 0.2950 / 0.2950 | 0.2850 / 0.2850 / 0.2850 | 6 / 6 |

Verdict: **opt-in learner** — no pair worsened; the learner is off by
default and never sends data off the machine. The 141/200 real-word
pairs whose typo is a correctly spelled word have an empty base slate
and remain untouched.

## Grammar correction lane

`grammar_bench.py` decodes a pinned input slice with a published grammar
model from `https://huggingface.co/kotoshu/grammar-<lang>`, through the
gem's serving path (`grammar_decode.rb`: `Kotoshu::Grammar::Tagger.from_dir`
+ `GectorDecoder`), and scores the output. Protocol per language is
declared under `grammar:` in `lanes.yaml`. The gate row decodes the tagger
alone (`MIN_CONFIDENCE 0.0`, accept head disabled); the serving row leaves
the floor and the accept head to the artifact's `serving.json`.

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
# serving.json min_confidence and accept_head apply
python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py --rounds 4 --min-confidence serving
```

`--min-confidence 0.0` also disables any sentence-level accept head
(`ACCEPT_HEAD=0` in `grammar_decode.rb`), which is the gate protocol; a
sentence-level accept head enabled in `serving.json` applies only when the
row leaves the operating point to the artifact or passes a non-zero floor.

`--conll14-dir` carries `conll14_sources.txt` (1,312 sentences) and
`official-2014.combined.m2`, the official CoNLL-2014 shared-task test
data; `m2scorer.py` is the official scorer from
[nusnlp/m2scorer](https://github.com/nusnlp/m2scorer) (`--max_unchanged_words 2`).
`data/grammar/de.heldout.tsv` is the held-out German slice: 1,500
sentence pairs (`corrupted<TAB>clean`), one edit per sentence, from the
project's German corruption pack over German Wikipedia text
(CC BY-SA 4.0; the corruption labels are the project's own).

### Results (2026-12-31; English serving row re-measured 2027-01-02)

Decoded from the shipped artifacts on an x86-64 CPU runner (HF Jobs
`cpu-performance`, `ruby:3.4`, kotoshu 1.0.24 x86_64-linux platform gem,
onnxruntime 0.11.9). Frozen numbers in `results/grammar.json`;
`decode_seconds` and `peak_rss_mb` include model load.

**English — official CoNLL-14, official M² scorer, 1,312 sentences, 4 rounds**

| model | MIN_CONFIDENCE | P | R | F0.5 | ms/sentence incl load (p50 / p95) | peak RSS | artifact sha256 |
|---|---|---|---|---|---|---|---|
| `kotoshu/grammar-en` (gate, accept head disabled) | 0.0 | 0.6630 | 0.4570 | **0.6082** | 169.2 (148.3 / 354.1) | 3255.9 MB | `45c1b050…149c701` |
| `kotoshu/grammar-en` (serving, mc 0.8 + accept head T 0.5, 844,761,900 bytes) | 0.8 | 0.7382 | 0.3852 | **0.6238** | 155.7 (142.9 / 318.2) | 3256.0 MB | `45c1b050…149c701` |

**German — strict span scorer, `data/grammar/de.heldout.tsv`, 1,500 pairs, 4 rounds**

| model | MIN_CONFIDENCE | P | R | F0.5 | ms/sentence incl load (p50 / p95) | peak RSS | artifact sha256 |
|---|---|---|---|---|---|---|---|
| `kotoshu/grammar-de` (gate = serving, 281,995,931 bytes) | 0.0 | 0.9686 | 0.4748 | **0.8018** | 61.8 (54.0 / 122.9) | 1150.9 MB | `8427c45f…04699b` |

The same numbers are stated on the grammar models page
(`kotoshu.github.io/grammars`). `kotoshu/grammar-de` ships
`min_confidence: 0.0` in `serving.json`, so its gate and serving rows
coincide; the slice carries one edit per sentence, so the 4-round decode
equals the 1-round decode the page states. `kotoshu/grammar-en` ships
`min_confidence: 0.8` with the sentence-level accept head enabled at
threshold 0.5 (`accept_head.json`, the #459 linear gate, sha256
`75200030…f645`); the serving row is re-measured from that shipped
configuration (2027-01-02), and the gate row decodes the tagger alone with
the head disabled (`ACCEPT_HEAD=0`, reproducing the frozen gate counts
byte-for-byte). Every run prints the artifact SHA-256 it measured, so a
different artifact can never be mistaken for the pinned one. `p50 / p95`
are per-sentence decode wall times in milliseconds, excluding model load,
recorded by `grammar_decode.rb` (`TIMINGS_OUT`) and summarised by
`grammar_bench.py` as `ms_per_sentence_p50` / `ms_per_sentence_p95`; the
serving values come from the 2027-01-02 accept-head ship re-measurement and
the others from the 2027-01-02 re-decode on the same runner, and the
distribution is right-skewed (long sentences dominate the tail).

Known-failures cards for each measured row: [en_gate](cards/en_gate.md),
[en_serving](cards/en_serving.md), [de_gate](cards/de_gate.md),
[de_serving](cards/de_serving.md); index in
[cards/README.md](cards/README.md). The English cards carry the measured
per-error-type table from `results/attribution/` (official M2 matching); the
German cards record that the slice has no error-type labels and show short
gold pairs from the committed slice. They are generated by `known_failures.py`
from `results/grammar.json` and `results/attribution/<row>.json`, and
`known_failures.py --check` (run by the tests workflow) fails when a card is
stale.

### Measured confidence intervals (2027-01-02)

All four rows carry `ci` blocks computed with `bootstrap_ci.py` (10,000
replicates, seed 20260102) from the per-sentence counts of a fresh decode on
the same HF Jobs runner; the fresh rows reproduce the frozen artifact sha256
and point estimates to the digit. The counts are committed in
`results/counts/` and the `ci` blocks in `results/grammar.json`; the
English serving block and counts were refreshed from the shipped
accept-head decode (job `k27-q2-ship`, 2027-01-02).

| row | P 95% CI | R 95% CI | F0.5 95% CI |
|---|---|---|---|
| en_gate | [0.6434, 0.6828] | [0.4360, 0.4778] | [0.5899, 0.6264] |
| en_serving (accept head T 0.5) | [0.7168, 0.7597] | [0.3627, 0.4070] | [0.6040, 0.6431] |
| de_gate (= de_serving) | [0.9554, 0.9810] | [0.4493, 0.5004] | [0.7847, 0.8181] |

Paired difference for the English gate minus serving rows on the same 1,312
sentences (`results/ci/en_gate_vs_serving.json`): F0.5 -0.0157, 95% CI
[-0.0269, -0.0043], bootstrap sign p = 0.0046; precision -0.0752, 95% CI
[-0.0909, -0.0600], p = 0.0 (0 of 10,000 replicates favour the gate); recall
+0.0718, 95% CI [0.0608, 0.0831], p = 0.0. With the accept head shipped,
the serving row is 1.57 points above the tagger-only gate and the paired
interval excludes zero; the head-on serving row is also above the head-off
serving row (0.6172) by +0.0067, paired 95% CI [0.0002, 0.0130], p = 0.043
(from the 2027-01-02 threshold sweep). Head-off, the earlier gate-to-serving
difference was -0.0090 [-0.0184, 0.0005], p = 0.060, not distinguishable
from zero at 5%.

The English per-error-type attribution from the same decode is in
`results/attribution/en_gate.json` and `en_serving.json` (official M²
matching): the largest shares of missed gold edits on the gate row are Wci
(20.3%), Mec (11.1%), ArtOrDet (9.0%), Prep (7.6%) and Nn (7.1%); on the
serving row they are Wci (18.3%), Mec (11.7%), ArtOrDet (9.9%), Prep
(8.2%) and Nn (7.2%). The full tables are in the cards.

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

The point estimates reproduce `gold_score.py` to the digit (a test pins
it). `gold_score.py --counts` writes the per-sentence counts
`bootstrap_ci.py` reads; for English, `m2_type_attribution.py --counts`
writes counts over the official M2 matching (see below). The four frozen rows
carry measured `ci` blocks (10,000 replicates, seed 20260102); the
per-sentence counts they were computed from are committed in
`results/counts/`, so `bootstrap_ci.py --counts-a results/counts/<row>.json`
replays the point estimates and interval. The paired English gate-minus-serving
difference is in `results/ci/en_gate_vs_serving.json`.

### Per-error-type attribution (M2)

`m2_type_attribution.py` scores a decoded English system against an official
M2 gold file and reports per-error-type counts: gold edits, matched, missed,
proposed, precision, recall, F0.5 and share of misses (types such as
ArtOrDet, Wci, Mec, Prep, Nn, Vt, Vform, SVA, ...).

```bash
# official matching: pass the m2scorer path (m2scorer.py, its scripts dir,
# or the m2scorer root) so corpus P/R/F0.5 reproduce m2scorer.py
python3 m2_type_attribution.py decoded.txt /path/to/official-2014.combined.m2 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
    --max-unchanged-words 2 \
    --json results/attribution/en_gate.json \
    --counts counts-en_gate.json --unmatched missed.jsonl

# without m2scorer: built-in difflib token alignment (documented approximation)
python3 m2_type_attribution.py decoded.txt /path/to/official-2014.combined.m2
```

With `--m2scorer`, the script imports the user-supplied official scorer's
`levenshtein.py` and mirrors `m2scorer.py`'s edit graph, annotator selection
and edit matching, so the corpus-level P/R/F0.5 match the official scorer
to four decimals; the gold edits keep their M2 type label and the per-type
table is built from the same matches. Without `--m2scorer` the script falls
back to its own difflib alignment: it does not apply `max_unchanged_words`
transitive-arc merging, so its P/R/F0.5 can differ from m2scorer.py
(reported as `method: builtin-difflib-approx`, `exact_official_matching:
false`). Neither m2scorer nor the CoNLL-14 data is redistributed here.

Per-type precision attributes a matched system edit to the type of the gold
edit it matched and an unmatched system edit to the most common type of the
gold edit(s) with the same token span, else an overlapping span, else
`untagged_false_positives`; a type with no proposed edits reports precision
1.0 (the m2scorer `comp_p` convention). `--counts` writes per-sentence
`(tp, fp, fn)` counts in the format `bootstrap_ci.py` reads, so the paired
bootstrap also runs on the official M2 matching. The measured attribution for
the shipped English rows is committed in `results/attribution/en_gate.json`
and `results/attribution/en_serving.json` (official m2scorer matching,
`--max_unchanged_words 2`); the German slice has no error-type labels, so
there is no per-type attribution file for the German rows.

### Known-failures cards

`known_failures.py` writes one card per measured row in `cards/` (`en_gate.md`,
`en_serving.md`, `de_gate.md`, `de_serving.md`) plus `cards/README.md`. A card
shows the measured row and its CI, the per-error-type table when
`results/attribution/<row>.json` exists, and otherwise an honest placeholder
with the command that fills it. Both English cards carry the measured table
from the 2027-01-02 decode; the German slice has no error-type labels, so its
cards state that and show short gold pairs from `data/grammar/de.heldout.tsv`.
Optional redistributable missed-edit examples go in
`cards/examples/<row>.jsonl` (never CoNLL-14 text; none are committed for the
English rows because the CoNLL-14 sentences are not redistributed).
`python3 known_failures.py --check` fails when a card is out of date.

### Per-release benchmark rows and CI

Each row in `results/grammar.json` is one measured artifact/slice protocol
(artifact sha256, bytes, slice, sentences, rounds, min_confidence, scorer,
point estimates, timing/RSS). A row may also carry an optional `ci` block,
documented in the `notes` array of `results/grammar.json`:

```json
"ci": {
  "f0.5_ci": [0.7910, 0.8120],
  "precision_ci": [0.9600, 0.9760],
  "recall_ci": [0.4600, 0.4900],
  "replicates": 10000,
  "seed": 20260102,
  "alpha": 0.05,
  "method": "paired sentence-level bootstrap, percentile interval"
}
```

`f0.5_ci`, `replicates` and `seed` are required in a `ci` block;
`precision_ci`, `recall_ci`, `alpha` and `method` are optional. Bounds are
95% percentile intervals from `bootstrap_ci.py` over the row's per-sentence
counts. The four frozen rows carry measured blocks (filled 2027-01-02) and
their counts are committed in `results/counts/`; `bootstrap_ci.py --counts-a
results/counts/<row>.json` replays the point estimates and interval. To
produce a fresh row with its CI block:

```bash
# German: counts come from the decode/scoring run, then bootstrap attaches ci
python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0 \
    --counts counts-de.json --json row-de.json
python3 bootstrap_ci.py --counts-a counts-de.json \
    --row-json row-de.json --row-out row-de-ci.json \
    --replicates 10000 --seed 20260102

# English: keep the decode and produce counts through the M2 attribution
python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
    --rounds 4 --min-confidence 0.0 \
    --decoded-out decoded-en.txt --json row-en.json
python3 m2_type_attribution.py decoded-en.txt /path/to/conll14/official-2014.combined.m2 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
    --max-unchanged-words 2 --counts counts-en.json \
    --json results/attribution/en_gate.json
python3 bootstrap_ci.py --counts-a counts-en.json \
    --row-json row-en.json --row-out row-en-ci.json \
    --replicates 10000 --seed 20260102
```

`check_grammar.py` compares a fresh row with the frozen row: protocol and
artifact identity fields exactly, P/R/F0.5 within `--tolerance` (default
0.005), and the `ci` block (metadata exactly, bounds within `--ci-tolerance`,
default the same tolerance) whenever the frozen row carries one. On every
grammar model release or artifact change, a new row is recorded in
`results/grammar.json`; `benchmark.yml` runs the German gate row, fills its
CI block and checks it this way. `check_frozen_changes.py` (run on pull
requests by the tests workflow against the base branch) fails when an
existing `results/grammar.json` row changes or is removed without a new
`notes` entry naming the row, and when `results/suggest-en.json` engines
change without updating its `note`.

`python3 -m unittest discover -s tests` runs the scorer, bootstrap,
attribution, card and row-check tests (the `tests` workflow runs the same
command on every push and pull request, plus the frozen-row check on pull
requests).

[LEADERBOARD.md](LEADERBOARD.md) carries the on-device grammar-correction
leaderboard built on this lane: the measured rows with 95% confidence
intervals, per-sentence latency distributions (p50/p95) and peak RSS, the
M² error-type tables, the published reference rows (attributed, not
on-device), the boundary of the claim, the invitation to on-device systems
reported on other suites, and the submission route
([submissions/](submissions/), template and review checklist).

[paper/kotoshu-2027-technical-report.md](paper/kotoshu-2027-technical-report.md)
is the system and methodology technical report: the serving-path
measurement law, confidence intervals and M² error-type attribution,
latency distributions, the English ladder and the published comparison, the
multilingual calibration sweep, the negative results (real-word ladder,
FCE candidate, quantization), provenance, and the boundary of the
on-device claim. The BEA 2027 call for papers was not published as of
2027-01-02; the paper is not submitted.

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
