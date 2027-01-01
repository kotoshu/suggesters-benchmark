# Known failures — `en_gate` (`kotoshu/grammar-en`)

Measured row `en_gate` in [`results/grammar.json`](../results/grammar.json), measured 2026-12-31.

- Model: `kotoshu/grammar-en`
- Artifact: sha256 `45c1b0508a6ed6c56216788583b5dd548c2349bdcab172293bb0403ca149c701`, 844,761,900 bytes
- Benchmark: `conll14_sources.txt` (1,312)
- Protocol: 4 rounds, MIN_CONFIDENCE 0.0, slice `conll14_sources.txt`
- Scorer: official M2 scorer (m2scorer.py, --max_unchanged_words 2)
- Environment: HF Jobs cpu-performance (x86-64), ruby:3.4 image, kotoshu 1.0.24 (x86_64-linux platform gem), onnxruntime 0.11.9

## Measured score

| metric | value | 95% CI |
|---|---|---|
| precision | 0.6630 | [0.6434, 0.6828] |
| recall | 0.4570 | [0.4360, 0.4778] |
| F0.5 | 0.6082 | [0.5899, 0.6264] |

CI: 10,000 replicates; seed 20260102; alpha 0.05; paired sentence-level bootstrap, percentile interval (from `bootstrap_ci.py`).

## Per-error-type attribution

Source: `results/attribution/en_gate.json` (method `official-m2scorer`, max_unchanged_words 2, exact official matching: yes).

Corpus totals: precision 0.6630, recall 0.4570, F0.5 0.6082 (correct 1271 / proposed 1917 / gold 2781).

| type | gold | matched | missed | proposed | P | R | F0.5 | miss share |
|---|---|---|---|---|---|---|---|---|
| `ArtOrDet` | 399 | 263 | 136 | 281 | 0.9359 | 0.6591 | 0.8634 | 0.0901 |
| `Mec` | 384 | 216 | 168 | 245 | 0.8816 | 0.5625 | 0.7918 | 0.1113 |
| `Wci` | 364 | 57 | 307 | 111 | 0.5135 | 0.1566 | 0.3527 | 0.2033 |
| `Prep` | 321 | 206 | 115 | 229 | 0.8996 | 0.6417 | 0.8327 | 0.0762 |
| `Nn` | 225 | 118 | 107 | 145 | 0.8138 | 0.5244 | 0.7329 | 0.0709 |
| `Rloc-` | 143 | 46 | 97 | 64 | 0.7188 | 0.3217 | 0.5764 | 0.0642 |
| `Vt` | 131 | 58 | 73 | 72 | 0.8056 | 0.4427 | 0.6921 | 0.0483 |
| `SVA` | 124 | 74 | 50 | 80 | 0.9250 | 0.5968 | 0.8333 | 0.0331 |
| `Vform` | 117 | 47 | 70 | 72 | 0.6528 | 0.4017 | 0.5802 | 0.0464 |
| `Pref` | 100 | 36 | 64 | 39 | 0.9231 | 0.3600 | 0.7031 | 0.0424 |
| `Wform` | 82 | 33 | 49 | 46 | 0.7174 | 0.4024 | 0.6203 | 0.0325 |
| `Trans` | 77 | 22 | 55 | 27 | 0.8148 | 0.2857 | 0.5946 | 0.0364 |
| `Ssub` | 36 | 14 | 22 | 19 | 0.7368 | 0.3889 | 0.6250 | 0.0146 |
| `V0` | 35 | 14 | 21 | 15 | 0.9333 | 0.4000 | 0.7368 | 0.0139 |
| `Vm` | 34 | 12 | 22 | 16 | 0.7500 | 0.3529 | 0.6122 | 0.0146 |
| `Others` | 33 | 2 | 31 | 2 | 1.0000 | 0.0606 | 0.2439 | 0.0205 |
| `WOinc` | 31 | 4 | 27 | 22 | 0.1818 | 0.1290 | 0.1681 | 0.0179 |
| `Um` | 29 | 1 | 28 | 9 | 0.1111 | 0.0345 | 0.0769 | 0.0185 |
| `Pform` | 26 | 19 | 7 | 19 | 1.0000 | 0.7308 | 0.9314 | 0.0046 |
| `Npos` | 23 | 8 | 15 | 9 | 0.8889 | 0.3478 | 0.6780 | 0.0099 |
| `Srun` | 20 | 8 | 12 | 13 | 0.6154 | 0.4000 | 0.5556 | 0.0079 |
| `WOadv` | 20 | 7 | 13 | 11 | 0.6364 | 0.3500 | 0.5469 | 0.0086 |
| `Spar` | 11 | 3 | 8 | 4 | 0.7500 | 0.2727 | 0.5556 | 0.0053 |
| `Wtone` | 8 | 2 | 6 | 3 | 0.6667 | 0.2500 | 0.5000 | 0.0040 |
| `Sfrag` | 4 | 1 | 3 | 2 | 0.5000 | 0.2500 | 0.4167 | 0.0020 |
| `Smod` | 3 | 0 | 3 | 0 | 1.0000 | 0.0000 | 0.0000 | 0.0020 |
| `Wa` | 1 | 0 | 1 | 0 | 1.0000 | 0.0000 | 0.0000 | 0.0007 |

Untagged false positives: 362. Per-type precision attributes an unmatched system edit to the gold edit type with the same span, else an overlapping span. A type with no proposed edits reports precision 1.0 (m2scorer `comp_p` convention).

Largest shares of missed gold edits: `Wci` 20.3%, `Mec` 11.1%, `ArtOrDet` 9.0%, `Prep` 7.6%, `Nn` 7.1%.

### Examples of missed gold edits

No redistributable missed-edit examples are committed for this row (expected optional input `cards/examples/en_gate.jsonl`). Run `m2_type_attribution.py --unmatched missed.jsonl` locally to inspect them; do not commit CoNLL-14 sentence text.

[Leaderboard](../LEADERBOARD.md) | [Benchmark README](../README.md) | [All cards](README.md)
