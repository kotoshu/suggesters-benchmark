# Known failures — `en_serving` (`kotoshu/grammar-en`)

Measured row `en_serving` in [`results/grammar.json`](../results/grammar.json), measured 2026-12-31.

- Model: `kotoshu/grammar-en`
- Artifact: sha256 `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701`, 844,761,900 bytes
- Benchmark: `conll14_sources.txt` (1,312)
- Protocol: 4 rounds, MIN_CONFIDENCE 0.8, slice `conll14_sources.txt`
- Scorer: official M2 scorer (m2scorer.py, --max_unchanged_words 2)
- Accept head: enabled at threshold 0.5, sha256 `7520003004dbb5993c9ea6cd61a93754d5652c0f641cdebd6da867255d22f645`
- Environment: HF Jobs cpu-performance (x86-64), ruby:3.4 image, kotoshu 1.0.24 (x86_64-linux platform gem), onnxruntime 0.11.9

## Measured score

| metric | value | 95% CI |
|---|---|---|
| precision | 0.7382 | [0.7168, 0.7597] |
| recall | 0.3852 | [0.3627, 0.4070] |
| F0.5 | 0.6238 | [0.6040, 0.6431] |

CI: 10,000 replicates; seed 20260102; alpha 0.05; paired sentence-level bootstrap, percentile interval (from `bootstrap_ci.py`).

## Per-error-type attribution

Source: `results/attribution/en_serving.json` (method `official-m2scorer`, max_unchanged_words 2, exact official matching: yes).

Corpus totals: precision 0.7382, recall 0.3852, F0.5 0.6238 (correct 1015 / proposed 1375 / gold 2635).

| type | gold | matched | missed | proposed | P | R | F0.5 | miss share |
|---|---|---|---|---|---|---|---|---|
| `ArtOrDet` | 376 | 216 | 160 | 228 | 0.9474 | 0.5745 | 0.8385 | 0.0988 |
| `Mec` | 364 | 175 | 189 | 189 | 0.9259 | 0.4808 | 0.7813 | 0.1167 |
| `Wci` | 340 | 43 | 297 | 75 | 0.5733 | 0.1265 | 0.3359 | 0.1833 |
| `Prep` | 288 | 155 | 133 | 168 | 0.9226 | 0.5382 | 0.8073 | 0.0821 |
| `Nn` | 215 | 99 | 116 | 113 | 0.8761 | 0.4605 | 0.7421 | 0.0716 |
| `Vt` | 132 | 43 | 89 | 54 | 0.7963 | 0.3258 | 0.6178 | 0.0549 |
| `Rloc-` | 122 | 30 | 92 | 41 | 0.7317 | 0.2459 | 0.5245 | 0.0568 |
| `SVA` | 119 | 67 | 52 | 70 | 0.9571 | 0.5630 | 0.8396 | 0.0321 |
| `Vform` | 115 | 38 | 77 | 55 | 0.6909 | 0.3304 | 0.5672 | 0.0475 |
| `Pref` | 99 | 29 | 70 | 35 | 0.8286 | 0.2929 | 0.6067 | 0.0432 |
| `Wform` | 88 | 31 | 57 | 39 | 0.7949 | 0.3523 | 0.6352 | 0.0352 |
| `Trans` | 80 | 17 | 63 | 19 | 0.8947 | 0.2125 | 0.5449 | 0.0389 |
| `Ssub` | 36 | 9 | 27 | 12 | 0.7500 | 0.2500 | 0.5357 | 0.0167 |
| `Others` | 34 | 1 | 33 | 1 | 1.0000 | 0.0294 | 0.1316 | 0.0204 |
| `Vm` | 33 | 11 | 22 | 11 | 1.0000 | 0.3333 | 0.7143 | 0.0136 |
| `Pform` | 30 | 16 | 14 | 17 | 0.9412 | 0.5333 | 0.8163 | 0.0086 |
| `V0` | 30 | 9 | 21 | 9 | 1.0000 | 0.3000 | 0.6818 | 0.0130 |
| `WOinc` | 29 | 3 | 26 | 12 | 0.2500 | 0.1034 | 0.1948 | 0.0160 |
| `Um` | 24 | 0 | 24 | 4 | 0.0000 | 0.0000 | 0.0000 | 0.0148 |
| `Npos` | 20 | 4 | 16 | 4 | 1.0000 | 0.2000 | 0.5556 | 0.0099 |
| `WOadv` | 18 | 6 | 12 | 9 | 0.6667 | 0.3333 | 0.5556 | 0.0074 |
| `Srun` | 17 | 7 | 10 | 8 | 0.8750 | 0.4118 | 0.7143 | 0.0062 |
| `Spar` | 10 | 3 | 7 | 4 | 0.7500 | 0.3000 | 0.5769 | 0.0043 |
| `Wtone` | 8 | 2 | 6 | 3 | 0.6667 | 0.2500 | 0.5000 | 0.0037 |
| `Sfrag` | 4 | 1 | 3 | 2 | 0.5000 | 0.2500 | 0.4167 | 0.0019 |
| `Smod` | 3 | 0 | 3 | 0 | 1.0000 | 0.0000 | 0.0000 | 0.0019 |
| `Wa` | 1 | 0 | 1 | 0 | 1.0000 | 0.0000 | 0.0000 | 0.0006 |

Untagged false positives: 193. Per-type precision attributes an unmatched system edit to the gold edit type with the same span, else an overlapping span. A type with no proposed edits reports precision 1.0 (m2scorer `comp_p` convention).

Largest shares of missed gold edits: `Wci` 18.3%, `Mec` 11.7%, `ArtOrDet` 9.9%, `Prep` 8.2%, `Nn` 7.2%.

### Examples of missed gold edits

No redistributable missed-edit examples are committed for this row (expected optional input `cards/examples/en_serving.jsonl`). Run `m2_type_attribution.py --unmatched missed.jsonl` locally to inspect them; do not commit CoNLL-14 sentence text.

[Leaderboard](../LEADERBOARD.md) | [Benchmark README](../README.md) | [All cards](README.md)
