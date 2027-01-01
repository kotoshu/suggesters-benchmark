# Known failures — `en_serving` (`kotoshu/grammar-en`)

Measured row `en_serving` in [`results/grammar.json`](../results/grammar.json), measured 2026-12-31.

- Model: `kotoshu/grammar-en`
- Artifact: sha256 `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701`, 844,761,900 bytes
- Benchmark: `conll14_sources.txt` (1,312)
- Protocol: 4 rounds, MIN_CONFIDENCE 0.8, slice `conll14_sources.txt`
- Scorer: official M2 scorer (m2scorer.py, --max_unchanged_words 2)
- Environment: HF Jobs cpu-performance (x86-64), ruby:3.4 image, kotoshu 1.0.24 (x86_64-linux platform gem), onnxruntime 0.11.9

## Measured score

| metric | value | 95% CI |
|---|---|---|
| precision | 0.7069 | [0.6859, 0.7282] |
| recall | 0.4093 | [0.3885, 0.4293] |
| F0.5 | 0.6172 | [0.5975, 0.6366] |

CI: 10,000 replicates; seed 20260102; alpha 0.05; paired sentence-level bootstrap, percentile interval (from `bootstrap_ci.py`).

## Per-error-type attribution

Source: `results/attribution/en_serving.json` (method `official-m2scorer`, max_unchanged_words 2, exact official matching: yes).

Corpus totals: precision 0.7069, recall 0.4093, F0.5 0.6172 (correct 1112 / proposed 1573 / gold 2717).

| type | gold | matched | missed | proposed | P | R | F0.5 | miss share |
|---|---|---|---|---|---|---|---|---|
| `ArtOrDet` | 387 | 237 | 150 | 252 | 0.9405 | 0.6124 | 0.8495 | 0.0935 |
| `Mec` | 379 | 193 | 186 | 214 | 0.9019 | 0.5092 | 0.7814 | 0.1159 |
| `Wci` | 354 | 45 | 309 | 84 | 0.5357 | 0.1271 | 0.3261 | 0.1925 |
| `Prep` | 309 | 179 | 130 | 197 | 0.9086 | 0.5793 | 0.8159 | 0.0810 |
| `Nn` | 218 | 106 | 112 | 129 | 0.8217 | 0.4862 | 0.7221 | 0.0698 |
| `Rloc-` | 132 | 37 | 95 | 49 | 0.7551 | 0.2803 | 0.5640 | 0.0592 |
| `Vt` | 132 | 45 | 87 | 59 | 0.7627 | 0.3409 | 0.6114 | 0.0542 |
| `SVA` | 121 | 69 | 52 | 72 | 0.9583 | 0.5702 | 0.8435 | 0.0324 |
| `Vform` | 116 | 40 | 76 | 61 | 0.6557 | 0.3448 | 0.5556 | 0.0474 |
| `Pref` | 101 | 30 | 71 | 37 | 0.8108 | 0.2970 | 0.6024 | 0.0442 |
| `Wform` | 86 | 32 | 54 | 41 | 0.7805 | 0.3721 | 0.6400 | 0.0336 |
| `Trans` | 79 | 18 | 61 | 23 | 0.7826 | 0.2278 | 0.5263 | 0.0380 |
| `Ssub` | 36 | 11 | 25 | 14 | 0.7857 | 0.3056 | 0.5978 | 0.0156 |
| `Vm` | 33 | 11 | 22 | 11 | 1.0000 | 0.3333 | 0.7143 | 0.0137 |
| `WOinc` | 33 | 4 | 29 | 19 | 0.2105 | 0.1212 | 0.1835 | 0.0181 |
| `Others` | 32 | 1 | 31 | 1 | 1.0000 | 0.0312 | 0.1389 | 0.0193 |
| `V0` | 32 | 11 | 21 | 12 | 0.9167 | 0.3438 | 0.6875 | 0.0131 |
| `Pform` | 27 | 16 | 11 | 17 | 0.9412 | 0.5926 | 0.8421 | 0.0069 |
| `Um` | 25 | 0 | 25 | 7 | 0.0000 | 0.0000 | 0.0000 | 0.0156 |
| `Npos` | 22 | 6 | 16 | 7 | 0.8571 | 0.2727 | 0.6000 | 0.0100 |
| `WOadv` | 19 | 7 | 12 | 10 | 0.7000 | 0.3684 | 0.5932 | 0.0075 |
| `Srun` | 17 | 8 | 9 | 11 | 0.7273 | 0.4706 | 0.6557 | 0.0056 |
| `Spar` | 11 | 3 | 8 | 5 | 0.6000 | 0.2727 | 0.4839 | 0.0050 |
| `Wtone` | 8 | 2 | 6 | 3 | 0.6667 | 0.2500 | 0.5000 | 0.0037 |
| `Sfrag` | 4 | 1 | 3 | 2 | 0.5000 | 0.2500 | 0.4167 | 0.0019 |
| `Smod` | 3 | 0 | 3 | 0 | 1.0000 | 0.0000 | 0.0000 | 0.0019 |
| `Wa` | 1 | 0 | 1 | 0 | 1.0000 | 0.0000 | 0.0000 | 0.0006 |

Untagged false positives: 236. Per-type precision attributes an unmatched system edit to the gold edit type with the same span, else an overlapping span. A type with no proposed edits reports precision 1.0 (m2scorer `comp_p` convention).

Largest shares of missed gold edits: `Wci` 19.2%, `Mec` 11.6%, `ArtOrDet` 9.3%, `Prep` 8.1%, `Nn` 7.0%.

### Examples of missed gold edits

No redistributable missed-edit examples are committed for this row (expected optional input `cards/examples/en_serving.jsonl`). Run `m2_type_attribution.py --unmatched missed.jsonl` locally to inspect them; do not commit CoNLL-14 sentence text.

[Leaderboard](../LEADERBOARD.md) | [Benchmark README](../README.md) | [All cards](README.md)
