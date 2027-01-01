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
| precision | 0.7069 | not yet computed |
| recall | 0.4093 | not yet computed |
| F0.5 | 0.6172 | not yet computed |

No `ci` block is recorded for this row yet; the interval fields show `not yet computed` until a decode run writes per-sentence counts and the bootstrap fills them (see the README section on CI rows).

## Per-error-type attribution

Not yet computed for this row.

The M2 error-type breakdown needs the decoded output of the pinned artifact on the CoNLL-14 slice. Decoded outputs are not retained in this repository and the CoNLL-14 data is not redistributed here, so no per-type recall is claimed for this row yet.

To compute it and refresh this card:

```bash
# decoded.txt: output of grammar_bench.py --decoded-out decoded.txt
python3 m2_type_attribution.py decoded.txt /path/to/official-2014.combined.m2 \
    --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
    --max-unchanged-words 2 \
    --json results/attribution/en_serving.json \
    --counts counts-en_serving.json
python3 known_failures.py
```


## Prior error analysis (earlier checkpoint, not this row)

Measured 2026-10-03 on the earlier `penta` checkpoint (F0.5 0.419 on official CoNLL-14 gold), not on the artifact measured above. Source: `kotoshu/TODO.grammar/13-error-analysis.md`. It is the only typed error analysis on record and is kept as context until the per-type attribution above is run.

| type | gold edits | hit | share of all misses |
|---|---|---|---|
| Wci | 810 | 9% | 15.6% |
| ArtOrDet | 756 | 19% | 12.9% |
| Mec | 708 | 15% | 12.7% |
| Prep | 589 | 21% | 9.9% |
| Nn | 423 | 23% | 6.9% |
| SVA | 250 | 32% | 3.6% |

[Leaderboard](../LEADERBOARD.md) | [Benchmark README](../README.md) | [All cards](README.md)
