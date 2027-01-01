# Kotoshu: on-device grammatical error correction and spelling under a public measurement law

**Technical report draft — Kotoshu project, Ribose Inc.**

*Target venue: BEA 2027 (system track) / arXiv. Draft prepared 2027-01-01,
updated 2027-01-02.*

**Venue status (2027-01-02).** No BEA 2027 call for papers has been
published (BEA 2026's submission deadline was 5 March 2026; the venue page
is <https://sig-edu.org/bea/current>). The paper has not been submitted:
submission is an owner action and is gated on the call appearing.

---

## Abstract

Kotoshu is an open-source, local-first spelling and grammar-correction
engine. Correction runs on a single ONNX file per language through a
Ruby gem (with a Rust twin held to the same conformance contract), a
command-line tool, a language server, and a self-hostable HTTP server;
the checking path reads only the local cache and makes no network request.
The project publishes every grammatical-error-correction (GEC) score from
the shipped artifact, decoded through the serving path, and scored with
either the official M² scorer on CoNLL-2014 (English) or a strict span
scorer on held-out corruption benchmarks (other languages). On CoNLL-2014
the English model, `grammar-en` v0.6.0 (`deberta-v3-large`, 845 MB), reaches
F0.5 0.6082 at the fixed gate (precision 0.6630, recall 0.4570; 95% CI
0.5899–0.6264) and 0.6238 at the calibrated serving point (MIN_CONFIDENCE
0.8 with the shipped sentence-level accept head at threshold 0.5;
precision 0.7382, recall 0.3852; 95% CI 0.6040–0.6431), 3.7 times the
LanguageTool 6.6 free baseline (0.168) on the same test set. The gate sits
4.5 to 5.7 points below the 2019 GECToR baselines of the same
sequence-tagging family and the serving point 2.9 to 4.1 points below them
— gaps of 1.5 to 3 times the confidence-interval half-width — and both are
well below the majority-voting ensemble leaders on the public leaderboard
(72.8). The report also gives the official M² error-type breakdown for
English (word choice and confusion is the largest miss bucket, 20.3% of
gate misses) and per-sentence latency distributions (p50 148.3 ms, p95
354.1 ms at the gate). This report describes the system, the measurement
protocol and its failure-mode guards, the progression that produced the
current English model, the provenance chain that records every training
source, and the boundary of the "sovereign state of the art" claim: single
file, CPU only, no network, per-language ONNX. It also reports the negative
results the same protocol produced — the real-word detection ladder, the
FCE learner-corpus candidate, and the dynamic/static-int8 quantization
lanes — and an on-device grammar-correction leaderboard with confidence
intervals, error types, known-failures cards and a submission route for
outside systems. The BEA 2027 call for papers was not published as of
2027-01-02; the paper is not submitted.

## 1. Introduction

Grammatical error correction has two very different deployment settings.
The published state of the art is measured on large models and ensembles:
the NLP-progress leaderboard for CoNLL-2014 is led by a majority-voting
ensemble of seven systems at F0.5 72.8 (Omelianchuk et al., BEA 2024), with
a system combination chosen by quality estimation at 71.12 (Qorib and Ng,
EMNLP 2023), the sequence-tagging GECToR baselines at 65.3 and 66.5
(Omelianchuk et al., 2019), and zero-shot prompt-only large language models
reported at 67.05–67.08 (BEA 2026; EMNLP 2026 Findings). On the other side,
a proofreading tool that runs where the text is — in an editor, on a
workstation, inside an air-gapped network — cannot send text to a cloud
service and cannot require a GPU or a Python runtime.

The on-device class has had no common public benchmark: the small distilled
taggers that exist are reported anecdotally, with different slices,
decoders, and scorers. This report is the system and methodology record
behind one on-device engine and its public benchmark (`kotoshu/suggesters-benchmark`).

The contribution is fourfold:

1. **A serving-path measurement law.** Every published score is decoded
   from the exact artifact users download, through the same Ruby decode
   path, with the same scorer and a stated calibration sweep; the artifact's
   SHA-256 is printed with the row. The strict span scorer rejects output
   inflation and span-size artifacts that inflate grammar-correction
   numbers.
2. **A reproducible harness and CI.** The grammar lane, its protocol
   (`lanes.yaml`), the frozen results (`results/grammar.json`), the German
   held-out slice (`data/grammar/de.heldout.tsv`) and a CI workflow that
   re-runs the German row and the English suggestion benchmark against the
   latest published gem on a schedule, on tags and on demand are all in the
   public repository.
3. **An on-device leaderboard** (`LEADERBOARD.md`) that lists the measured
   rows with artifact hashes, size, latency and peak memory beside the
   attributed published reference rows, states the boundary of the claim,
   and accepts outside submissions through the same harness.
4. **A provenance chain**: a source registry with pins and run records, a
   CycloneDX 1.6 ML bill of materials regenerated from it, and model cards
   that state the measurement protocol of every number.

The rest of the report: Section 2 describes the system; Section 3 the
measurement protocol and scorers; Section 4 the English ladder and the
current result with the negative results alongside; Section 5 the
multilingual shelf and the real-error board; Section 6 provenance and
licences; Section 7 deployment and compliance; Section 8 limitations;
Section 9 availability.

## 2. System

### 2.1 Engine and conformance

The engine is a Hunspell-format spell checker with a suggestion-ranking
pipeline (frequency, edit distance, keyboard proximity, phonetic channels),
176-language detection, and a rule-based grammar layer. It is implemented
twice — in Ruby and in Rust — and both implementations are held to the same
frozen conformance contract of 2,630 vectors (frozen with the 1.0 surface on
2026-09-10). The Ruby gem resolves a precompiled Rust extension per
platform; the same engine is packaged for JavaScript/wasm, Python, Go and
Rust.

### 2.2 Neural grammar layer

The neural grammar layer is a GECToR-style sequence tagger: at each token it
predicts a label (`$KEEP`, `$REPLACE_x`, `$APPEND_x`, `$MERGE_x`,
`$DELETE`), applied iteratively for up to four rounds; confident edits are
applied and the sentence re-tagged. The model is a single int8 ONNX file per
language (`gec-tagger.int8.onnx`, 0.2–0.85 GB) with its label map and
tokenizer files. Tokenization is either a slow SentencePiece BPE with a
character map (`pieces.json`, `charsmap.json`; deberta-family artifacts) or
a byte-level BPE (`vocab.json`, `merges.txt`; roberta-family artifacts).

Three serving features sit on top of decoding:

- **Serving calibration.** Each artifact may ship `serving.json`:
  a global `min_confidence` floor, per-label `label_thresholds`, and an
  optional sentence-level acceptance head (`accept_head.json`). The head,
  when present and enabled, computes a probability for the applied edit set
  and reverts the sentence to its source tokens when the set scores below
  its threshold. `grammar-en` v0.6.0 ships the linear accept head from
  #459 (unchanged, sha256 `75200030…f645`) enabled at threshold 0.5 beside
  `min_confidence` 0.8; the gate row decodes the tagger alone with the head
  disabled.
- **Calibration sweep.** For each shipped artifact a 10-point sweep of
  `min_confidence` (0.0 to 0.9) is run through the serving path, scored with
  the protocol's scorer, and the operating point is chosen as the maximum
  F0.5 with higher precision as the tie-break. The chosen value is written
  to `serving.json`; the sweep table to `calibration.json`.
- **Decode performance.** The 1.0.21 decoder fix removed a per-step
  quadratic allocation; on the x86-64 runner the full CoNLL-2014 four-round
  decode went from 11,636 s to 153 s (≈76×) with token-identical output and
  unchanged F0.5, and across the shelf 13 x86-64 rows became 47–73× faster
  per sentence (median 52.4×) at unchanged decode output and peak RSS.

### 2.3 Surfaces

The same engine and models answer on the CLI (`kotoshu grammar fetch`,
`kotoshu grammar correct`), the Ruby API (`Kotoshu.grammar_correct`), the
HTTP server (`kotoshu-server`: `/v1/check` with `grammar_model`,
LanguageTool-compatible `/v2/check` and `/v2/languages`), and the language
server (`kotoshu-lsp`, publishing grammar edits as diagnostics). The HTTP
server image is bit-identical in content to the gem: it pre-warms
dictionaries and grammar models at build time, runs with `KOTOSHU_OFFLINE=1`,
and carries a CycloneDX 1.6 SBOM of its installed gems at
`/app/sbom.cdx.json`.

## 3. Measurement protocol

### 3.1 Artifact and decode

Every score is decoded from the published artifact through the serving
path: `Kotoshu::Grammar::Tagger.from_dir` and `GectorDecoder` at four
rounds, whitespace-tokenized sentences. The gate row decodes the tagger
alone at MIN_CONFIDENCE 0.0 (every confident label fires, with any
sentence-level accept head disabled); the serving row leaves MIN_CONFIDENCE
unset so the artifact's `serving.json` `min_confidence` and `accept_head`
apply. The harness prints the artifact SHA-256 alongside every row so a
different artifact can never be mistaken for the pinned one.

### 3.2 English: official M² on CoNLL-2014

English is scored on the full official CoNLL-2014 test set (1,312
sentences) with the official M² scorer (Dahlmeier and Ng, 2012) at
`--max_unchanged_words 2`, using the official gold file. The test data and
gold are not redistributed; the harness takes their paths as arguments.

### 3.3 Other languages: strict span scorer

Other languages are scored by a token-level strict span scorer
(`gold_score.py`) against held-out corruption gold: each gold line is a
`corrupted<TAB>clean` pair. Edits are token spans between source and
target. A system edit matches a gold edit when the spans overlap and the
system span length is at most three times the gold span length plus three —
a mass-deletion span that overlaps a one-character gold edit does not
count. A sentence whose output is longer than 1.5× the input plus two
tokens scores every system edit as a false positive (inflation guard).
Precision, recall and F0.5 are computed over the matches; F0.5 weights
precision five times over recall because a proofreading tool must not
invent errors.

### 3.4 What the scorer rejects

The protocol states the failure modes it rejects: output inflation
(append spam), CJK tokenization artifacts (character-level comparison for
majority-CJK lines), and span-size artifacts (a giant deletion overlapping
a small gold edit). A number that cannot survive the pipeline is not
published.

### 3.5 Latency and memory

Latency and peak memory are measured in the same decode run: decode wall
time over the whole slice per sentence (including model load), the
per-sentence decode wall time distribution (p50/p95, excluding model load,
recorded by `grammar_decode.rb` via `TIMINGS_OUT` and summarised by
`grammar_bench.py`), and the decoder process's maximum resident set on the
x86-64 CPU runner (HF Jobs `cpu-performance`, `ruby:3.4`, kotoshu 1.0.24
x86_64-linux, onnxruntime 0.11.9). The 2027-01-02 re-decode of the frozen
artifacts reproduced the frozen point estimates within tolerance and gave:

| row | ms/sentence incl load | p50 | p95 | peak RSS |
|---|---:|---:|---:|---:|
| `grammar-en` gate | 171.5 | 148.3 | 354.1 | 3261.9 MB |
| `grammar-en` serving (accept head T 0.5) | 155.7 | 142.9 | 318.2 | 3256.0 MB |
| `grammar-de` | 62.8 | 54.0 | 122.9 | 1159.9 MB |

The `grammar-en` serving row is from the 2027-01-02 accept-head ship run;
the other rows are from the 2027-01-02 re-decode. The per-sentence
distribution is right-skewed (long sentences dominate the tail); the mean
including model load is the headline `ms/sentence`, and p50 is the typical
single-sentence cost. The frozen rows carry the p50/p95 values as
`ms_per_sentence_p50` / `ms_per_sentence_p95`.

### 3.6 Confidence intervals and paired comparisons

Every measured row carries a 95% percentile confidence interval from a
paired sentence-level bootstrap (`bootstrap_ci.py`, 10,000 resamples, seed
20260102, alpha 0.05) over per-sentence (tp, fp, fn) counts; the counts are
committed in `results/counts/` and the `ci` blocks in
`results/grammar.json`. German counts come from the strict span scorer
(`gold_score.py --counts`). For English, `m2_type_attribution.py --m2scorer`
imports the official M² scorer's `levenshtein.py`, mirrors its edit graph,
annotator selection and edit matching, and records the per-sentence
increments of that pass; its corpus P/R/F0.5 reproduce the official scorer
to four decimals (gate 0.6630 / 0.4570 / 0.6082; serving 0.7382 / 0.3852 /
0.6238). The official M² scorer prints corpus totals only, and its annotator
choice is cumulative, so the increments are the scorer's sequential
decomposition; the interval should be read with that caveat.

| row | precision [95% CI] | recall [95% CI] | F0.5 [95% CI] |
|---|---|---|---|
| `grammar-en` gate | 0.6630 [0.6434, 0.6828] | 0.4570 [0.4360, 0.4778] | 0.6082 [0.5899, 0.6264] |
| `grammar-en` serving (accept head T 0.5) | 0.7382 [0.7168, 0.7597] | 0.3852 [0.3627, 0.4070] | 0.6238 [0.6040, 0.6431] |
| `grammar-de` | 0.9686 [0.9554, 0.9810] | 0.4748 [0.4493, 0.5004] | 0.8018 [0.7847, 0.8181] |

Paired bootstrap on the same 1,312 sentences (gate − serving;
`results/ci/en_gate_vs_serving.json`): F0.5 −0.0157 [−0.0269, −0.0043],
p = 0.005; precision −0.0752 [−0.0909, −0.0600], p < 0.001; recall +0.0718
[0.0608, 0.0831], p < 0.001. With the accept head shipped, the serving row
is 1.57 points above the tagger-only gate and the paired interval excludes
zero; the head-on serving row also improves on the head-off serving row
(0.6172 → 0.6238, paired +0.0067 [0.0002, 0.0130], p = 0.043). Head-off,
the gate-to-serving difference was −0.0090 [−0.0184, 0.0005], p = 0.060 and
not resolved; shipping the accept head turns that operating-point move into
a measured gain. The half-width of the English F0.5 interval is about two
points, so statements about differences smaller than that are not
supported.

### 3.7 M² error-type attribution

`m2_type_attribution.py` scores the decoded output with the M² scorer's own
edit extraction while keeping each gold edit's CoNLL-14 error type, so
matched and missed edits can be tallied per category (27 types; full tables
in `cards/en_gate.md`, `cards/en_serving.md` and
`results/attribution/en_gate.json`, `results/attribution/en_serving.json`,
summarised in §4.4 and `LEADERBOARD.md`). The attribution's corpus totals
reproduce the official scorer exactly; unmatched system edits with no gold
span are reported as untagged false positives. The German slice carries no
M² error-type labels and all its 1,430 gold edits are single-token
substitutions, so no type table exists for German.

## 4. English grammar: the ladder and the current result

### 4.1 The ladder

Every rung is measured from the shipped artifact on the official scorer.
Adoption requires a gain over the incumbent on the fixed gate.

| rung | encoder / corpus | gate F0.5 (mc 0.0) | calibrated serving |
|---|---|---:|---:|
| v0.4.0-deberta-real | deberta-v3, 2,354,934 rows (cLang-8) | 0.5808 | 0.5866 |
| v0.5.0-deberta-real-mix | deberta-v3, 2,754,934 rows (cLang-8 + 400k MEGA slice) | 0.5835 | 0.5884 at mc 0.3 |
| v0.6.0-deberta-large-merged — **current** | deberta-v3-large, 2,795,005 rows (real-mix + 34,067 W&I+LOCNESS + 6,004 strict real-error mined) | **0.6082** (P 0.6630, R 0.4570; 95% CI 0.5899–0.6264) | **0.6238** at mc 0.8 + accept head T 0.5 (P 0.7382, R 0.3852; 95% CI 0.6040–0.6431; head-off 0.6172) |
| deberta-en-fce-mix candidate | v0.6.0 corpus + 28,196 FCE v2.1 learner rows (2,823,201) | 0.6096 (P 0.6641, R 0.4590) | 0.6161 at mc 0.9 — **not adopted** |

The calibrated sweep for v0.6.0 at MIN_CONFIDENCE 0.0–0.9 is 0.6082,
0.6091, 0.6091, 0.6095, 0.6105, 0.6126, 0.6147, 0.6167, 0.6172, 0.6144:
the argmax is interior at 0.8, which is shipped in `serving.json`. With
the #459 linear accept head applied unchanged to that decode (threshold
sweep 2027-01-02), mc 0.8 with T = 0.5 gives 0.6238 (P 0.7382, R 0.3852),
above the head-off 0.6172 with the paired 95% CI excluding zero; 0.6239 at
mc 0.7 / T = 0.50 is the raw sweep maximum, and the shipped point keeps the
higher precision. `accept_head.json` and the enabled block in
`serving.json` are published with the artifact. The interval on the current
rung is in §3.6; the earlier rungs were measured before the bootstrap was
in place and carry no interval.

The candidate line was built to test learner-corpus recall (FCE v2.1,
BEA-2019; train split of 28,350 sentences converted to 28,196 GECToR rows
with CoNLL-14 leak and frozen real-word exclusion). It gained 0.14 points
on the gate but lost 0.11 points on the calibrated serving surface and
0.30 points at the default floor 0.5, so the incumbent was kept. The NUCLE
corpus was not built because its licence requires a signed NUS form.

### 4.2 Position against the published state of the art

| system | CoNLL-2014 F0.5 | class |
|---|---:|---|
| majority-voting ensemble of seven systems | 72.8 | ensemble of large models (Omelianchuk et al., BEA 2024) |
| GRECO | 71.12 | system combination by quality estimation (Qorib and Ng, EMNLP 2023) |
| zero-shot prompt LLM | 67.05–67.08 | API LLM (BEA 2026; EMNLP 2026 Findings) |
| GECToR | 65.3–66.5 | sequence tagger, large encoder (Omelianchuk et al., 2019) |
| convolutional seq2seq | 54.79 | (Chollampatt and Ng, 2018) |
| **kotoshu `grammar-en` v0.6.0** | **0.6082 gate / 0.6238 serving** (95% CI 0.5899–0.6264 / 0.6040–0.6431) | single-file CPU ONNX (this report) |
| LanguageTool 6.6 free | 0.168 | rule-based server, same set |

The English model sits above the 2018 leaderboard entry and about 4.5 to
5.7 points below the 2019 GECToR baselines at the gate, or 2.9 to 4.1
points below them at the shipped serving point. Those gaps are 1.5 to 3
times the 95% confidence-interval half-width (about 1.9 points), so they
are not a sampling artifact. The leaders are ensembles
and combined systems built on large pretrained models; Kotoshu constrains
every model to a single ONNX file that runs on a CPU without a Python
runtime. The constraint explains neither the whole gap nor any part of it by
itself, and the gap to the same-architecture baselines is the project's own
to close.

### 4.3 The boundary of the claim

The "sovereign state of the art" claim is bounded: one single-file ONNX
tagger per language, CPU-only, no network on the check path, no Python
runtime. Within the on-device class it is the only published row measured
with the official scorer from the shipped artifact on a pinned protocol; it
is not claimed to be the state of the art overall. The uncertainty bounds
the claim further: with a 95% interval of about ±1.9 points on CoNLL-14
F0.5, the shipped serving row's 1.57-point gain over the gate (p = 0.005)
is resolved, while differences smaller than about two points remain
unresolved, and a system measured on a different suite is not comparable
until it is run through this harness.

### 4.4 Where the errors are (official M² types)

Per-error-type attribution on the exact decoded outputs (`m2_type_attribution.py`;
full 27-type tables and JSON in `kotoshu/suggesters-benchmark`
`cards/en_gate.md`, `cards/en_serving.md` and `results/attribution/`):

| error type | gold (gate) | recall (gate) | miss share (gate) | recall (serving) | miss share (serving) |
|---|---:|---:|---:|---:|---:|
| ArtOrDet | 399 | 0.659 | 9.0% | 0.575 | 9.9% |
| Mec | 384 | 0.562 | 11.1% | 0.481 | 11.7% |
| Wci | 364 | 0.157 | 20.3% | 0.127 | 18.3% |
| Prep | 321 | 0.642 | 7.6% | 0.538 | 8.2% |
| Nn | 225 | 0.524 | 7.1% | 0.461 | 7.2% |
| Rloc- | 143 | 0.322 | 6.4% | 0.246 | 5.7% |
| Vt | 131 | 0.443 | 4.8% | 0.326 | 5.5% |
| SVA | 124 | 0.597 | 3.3% | 0.563 | 3.2% |
| Vform | 117 | 0.402 | 4.6% | 0.330 | 4.8% |
| Pref | 100 | 0.360 | 4.2% | 0.293 | 4.3% |
| Wform | 82 | 0.402 | 3.2% | 0.352 | 3.5% |
| Trans | 77 | 0.286 | 3.6% | 0.212 | 3.9% |
| other 15 types | 314 | 0.303 | 14.5% | 0.242 | 13.9% |
| **total** | **2,781** | **0.457** | | **0.385** | |

Word choice and confusion (`Wci`) is the largest miss bucket — 20.3% of
missed gold edits at the gate with recall 0.157, and 18.3% at serving with
recall 0.127 — followed by mechanics (`Mec`, 11.7% serving) and
articles/determiners (`ArtOrDet`, 9.9%). Gate recall is highest on `Pform`
(0.731), `ArtOrDet` (0.659) and `Prep` (0.642); serving recall on `ArtOrDet`
(0.575), `SVA` (0.563) and `Prep` (0.538). The 0.8 serving floor and the
accept head revert low-scoring sentence edit sets, lowering recall in every
large category while lifting precision to 0.7382. The gold-edit total
differs between rows (2,781 vs 2,635) because the official scorer selects
an annotator per sentence against the cumulative score.

## 5. Multilingual shelf, real errors and real-word detection

### 5.1 Multilingual calibration sweep

Every shipped grammar artifact has a calibration sweep through the Ruby
serving path (4 rounds; max F0.5; higher precision tie-break). Slices are
the project's held-out corruption gold sets unless stated; these are
constructed benchmarks and are not comparable to a public leaderboard.

| lang | artifact | F0.5 at default 0.5 | chosen MIN_CONFIDENCE | F0.5 at chosen | P / R at chosen |
|---|---|---:|---:|---:|---|
| de | `deberta-de` | 0.7633 | 0.0 | 0.8018 | 0.9686 / 0.4748 |
| fr | `perf-serving/fr` | 0.9268 | 0.999 | 0.9485 | 0.9777 / 0.8475 |
| es | `perf-serving/es` | 0.8531 | 1.0 | 0.9178 | 0.9641 / 0.7698 |
| ru | `perf-serving/ru` | 0.7335 | 0.9 | 0.7413 | 0.8724 / 0.4631 |
| zh (Hans + Hant) | `cjk-v11-r3` | 0.7585 | 0.95 | 0.8558 | 0.9136 / 0.7022 |
| ko | `deberta-ko` | 0.5632 | 1.0 | 0.6545 | 0.8138 / 0.3670 |
| pt | `deberta-pt` | 0.6218 | 0.0 | 0.7902 | 0.9819 / 0.4438 |
| nl | `deberta-nl` | 0.5756 | 0.0 | 0.7390 | 0.9030 / 0.4280 |
| pl | `deberta-pl` | 0.6336 | 0.0 | 0.7698 | 0.9794 / 0.4148 |
| it | `deberta-it` | 0.7780 | 0.0 | 0.8035 | 0.9633 / 0.4830 |
| uk | `deberta-uk` | 0.6343 | 0.0 | 0.7401 | 0.9551 / 0.3895 |
| tr | `deberta-tr` | 0.6256 | 0.0 | 0.7526 | 0.9614 / 0.4027 |
| sr | `deberta-sr` | 0.6193 | 0.0 | 0.7390 | 0.9630 / 0.3828 |
| el | `deberta-el` | 0.5477 | 0.0 | 0.6471 | 0.9349 / 0.2900 |

The Urdu model (`grammar-ur`) is not publicly distributed and ships in a
private repository behind its licence boundary. The German row on the
leaderboard carries a 95% confidence interval on F0.5 of [0.7847, 0.8181]
(§3.6); it has no M² error-type breakdown because the strict span slice
carries no M² labels.

### 5.2 The real-error board

Public real-learner benchmarks were measured on the shipped artifacts and
stated as they came out. The Chinese·Japanese·Korean union model scores
F0.5 0.352 on Kor-Lang8, 0.0727 on KoLLA, 0.1418 on K-NCT, 0.2536 on
Kor-Native and 0.1463 on Kor-Learner; 0.0097 on NaCGEC; 0.319 on Japanese
JWTD; and `grammar-uk` scores 0.0130 on UA-GEC. Those numbers sit far below
the corruption held-out scores, and the record says so: the corruption
benchmarks measure the error classes the packs generate, not learner
behaviour.

### 5.3 Real-word detection: a measured null

A wrong word that is itself a real word is invisible to dictionary
membership, and every model the project ships ranks corrections only for
flagged non-words. The real-word ladder was measured against one frozen
gate (`eval/realword/en.json`: eligible-token false positives ≤ 1% and
covered true-top ≥ 60%):

| rung | true-top @ FP 1% | coverage |
|---|---:|---:|
| cosine margin | 8.1% | 62.2% |
| frequency prior | 16.1% | 62.2% |
| bigram context LM (4 variants) | 4.4–5.8% | — |
| tiny cloze transformer v1–v3 | 0.1–1.6% | — |
| scaled cloze C2 | 1.4% | — |
| confusion-table v2 + pseudo-likelihood blend, fixed tokenizer | **40.79%** | 60.96% |
| confusion-table v3 + blend, fixed tokenizer | 32.38% | 75.19% |

The v3 table reached the coverage target but diluted the false-positive
anchored blend by 8.41 points; 493 precision-filter, two-stage and listwise
variants measured on top of it were a null. The contextual masked-LM
reranker that is the next rung was not built. The feature did not ship.

### 5.4 Quantization: a measured trade

On `deberta-en-real-mix` a weight-only int8 lane (per-channel symmetric int8
weights, per-row int8 embeddings, fp16 outlier-row protection) held F0.5
parity (0.5830 vs 0.5835, ΔF0.5 −0.0005) at 1.97× smaller size (177.8 MB vs
349.7 MB) and 3.07× lower peak RSS (470.1 MB vs 1444.8 MB), with no latency
gain (the model forward was 5.5× slower). Calibration-based static W8A8 was
a measured negative on DeBERTa-v3 because massive-activation outliers
collapse the edit signal.

## 6. Provenance and licences

- **Source registry** (`kotoshu/sources`): every declared source — corpora,
  dictionaries, models, tool pins — is recorded with its licence, a pin
  hash, and, where applicable, a run record that cites the code revision
  and the input pins. Run records carry the measured parameters (gate F0.5,
  precision, recall, sweep values).
- **CycloneDX 1.6 ML bill of materials** (`sbom/kotoshu-bom.cdx.json`, 340
  components): regenerated from the registry's sanitized export and
  re-submitted by pull request whenever the declared layer changes; the
  export is leak-tested against every private location string.
- **Model cards** state the licence of the weights and the measurement
  protocol of every number they quote.
- **Licences.** The gem and the tooling are BSD-2-Clause / MIT. Dictionaries
  follow their upstream licences (listed in `LICENSES-dictionaries.md`).
  The grammar models are mostly CC-BY-NC-SA-4.0 research models because
  their corpora inherit research-only terms (cLang-8, W&I+LOCNESS, FCE);
  the `grammar-en-cc` line is Apache-2.0 with an official CoNLL-14 gate of
  0.3621 (P 0.4747, R 0.1857) for users who need a permissive chain. The
  Urdu model's weights are not publicly distributed.

## 7. Deployment and compliance

Kotoshu is deployable in three forms: the gem/CLI, the editor language
server, and the self-hosted HTTP server. For air-gapped networks an image
is built with the dictionaries and grammar models baked into the cache
(`KOTOSHU_PREWARM_LANGS`, `KOTOSHU_PREWARM_GRAMMAR_LANGS`), saved,
checksummed and loaded with `image.pullPolicy=Never` through a Helm chart.
The 1.2.4 image was verified on 2027-01-01 by running it with
`--network none`: `/v1/health` reported `ready: {en, de}`, `/v1/check` with
`grammar_model: true` returned `grammar_corrected` and `grammar_edits`,
`/v2/check` answered, and `/app/sbom.cdx.json` listed the 117 installed
gems.

No telemetry is sent; the check path reads only the local cache. Under the
European Commission's guidelines on the transparency obligations of
Article 50, published on 5 November 2026, grammar correction and
spellchecking are treated as an assistive function for standard editing.
This report records that classification; it is not legal advice.

## 8. Limitations

- The English model is a research model (CC-BY-NC-SA-4.0) and grows to
  845 MB because of its large encoder; it is the stated exception class.
- The gap to the same-architecture GECToR baselines remains 4.5–5.7 points
  at the gate and 2.9–4.1 points at the shipped serving point; closing it
  needs either learner corpora the project does not hold (NUCLE), more
  mining (6,004 strict real-error rows today), or a second training window
  for teacher-ensemble distillation (target gate 0.67).
- Real-word errors are not detected; the best measured rung is 40.79%
  true-top at 1% false positives against a 60% gate.
- Public real-learner measurements exist only for the CJK line and
  Ukrainian; the other languages' scores are on project-constructed
  benchmarks and are not comparable to public leaderboards.
- The German slice carries one edit per sentence and all 1,430 gold edits are
  single-token substitutions; multi-edit behaviour is measured only on the
  official English set, and the slice has no M² error-type labels.
- The confidence intervals on the English rows decompose the official M²
  scorer's sequential pass into per-sentence increments; the annotator
  choice is cumulative in the scorer, so the intervals are an approximation
  and the German interval covers only the strict span scorer.
- No outside row has been submitted to the on-device leaderboard as of
  2027-01-02; the invitation and harness commands are published, and the
  on-device systems reported on other suites (Mindscend MindType-style
  taggers, small local LLMs) are not comparable until they run this
  protocol.
- No licence-clean English learner slice is published yet; CoNLL-14 test
  data is not redistributed and a permissive learner slice needs a licence
  audit before it can join the leaderboard.
- The BEA 2027 call for papers had not been published as of 2027-01-02
  (BEA 2026's deadline was 5 March 2026); the submission is an owner action
  and has not been made.
- A live `helm install` against a Kubernetes cluster was not part of the
  air-gapped verification; the chart is linted and rendered in CI.

## 9. Availability

- Engine and models: <https://github.com/kotoshu/kotoshu>,
  <https://huggingface.co/kotoshu/grammar-en>, `grammar-de`, `grammar-cjk`, …
- Server: <https://github.com/kotoshu/kotoshu-server>
- Language server: <https://github.com/kotoshu/kotoshu-lsp>
- Benchmark, harness, frozen results and the on-device leaderboard:
  <https://github.com/kotoshu/suggesters-benchmark> (`LEADERBOARD.md`,
  `results/grammar.json`, `results/counts/`, `results/attribution/`,
  `results/ci/`, `cards/`, `submissions/` for outside rows)
- Submission route: `submissions/README.md` (commands, template, review
  checklist); the harness commands and the boundary of comparable claims
  are in `LEADERBOARD.md`.
- Venue status: BEA 2027 call for papers not published as of 2027-01-02;
  submission not made (owner action).
- Source registry and provenance: <https://github.com/kotoshu/sources>,
  ML BOM at <https://github.com/kotoshu/kotoshu/tree/main/sbom>

## References

- Chollampatt, S. and Ng, H. T. (2018). A Multilayer Convolutional Encoder-Decoder Neural Network for Grammatical Error Correction. AAAI 2018.
- Dahlmeier, D. and Ng, H. T. (2012). Better Evaluation for Grammatical Error Correction. NAACL-HLT 2012. (M² scorer.)
- Bryant, C., Felice, M., Andersen, Ø. E. and Briscoe, T. (2019). The BEA-2019 Shared Task on Grammatical Error Correction. BEA 2019. (W&I+LOCNESS.)
- Yannakoudakis, H., Briscoe, T. and Medlock, B. (2011). A New Dataset and Method for Automatically Grading ESOL Texts. ACL 2011. (CLC-FCE.)
- Rothe, S., Narang, S. and Rigazio, L. (2021). cLang-8: A Dataset for Grammatical Error Correction. ACL-IJCNLP 2021.
- Dahlmeier, D., Ng, H. T. and Wu, S. M. (2013). Building a Large Annotated Corpus of Learner English: The NUS Corpus of Learner English. BEA 2013. (NUCLE.)
- Omelianchuk, K., Atrasevych, V., Chernodub, A. and Skurzhanskyi, O. (2019). GECToR — Grammatical Error Correction: Tag, Not Rewrite. arXiv:2005.12592; BEA 2020. (Baselines 65.3 / 66.5 as reported on the NLP-progress CoNLL-2014 leaderboard, <http://nlpprogress.com/english/grammatical_error_correction.html>.)
- Omelianchuk, K. et al. (2024). The majority-voting ensemble of seven systems on the CoNLL-2014 leaderboard. BEA 2024. (72.8, as reported on NLP-progress.)
- Qorib, M. and Ng, H. T. (2023). GRECO: A System Combination for Grammatical Error Correction Chosen by Quality Estimation. EMNLP 2023. (71.12, as reported on NLP-progress.)
- Zero-shot prompt LLM reports (Claude Sonnet 4.5), BEA 2026 and EMNLP 2026 Findings. (67.05–67.08, as reported on the kotoshu grammar models page.)
- Hagiwara, M. and Mita, M. (2020). GitHub Typo Corpus: A Large-Scale Multilingual Dataset of Difficult Typo Corrections and the Magnitude of Typos. LREC 2020.
- Kawahara, D. et al. (2020). Japanese Wikipedia Typo Dataset (JWTD).
- Yoon, S. et al. (2023). Kor-Lang8. ACL 2023.
- Li, Y. et al. (2022). Action-guided sequence generation on NLPCC-2018. AAAI 2022. (38.06, as reported on the kotoshu grammar models page.)
- Tian, Y. et al. (2025). A 4-billion-parameter Chinese corrector on NaCGEC. (48.74, as reported on the kotoshu grammar models page.)
- European Commission (2026). Guidelines on Transparency Obligations under Article 50 of the EU AI Act, 5 November 2026.
