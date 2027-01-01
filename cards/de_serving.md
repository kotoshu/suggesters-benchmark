# Known failures — `de_serving` (`kotoshu/grammar-de`)

Measured row `de_serving` in [`results/grammar.json`](../results/grammar.json), measured 2026-12-31.

- Model: `kotoshu/grammar-de`
- Artifact: sha256 `8427c45f84d34505e7e69b6f127fb473fe553b474d69c86c643c3fdac004699b`, 281,995,931 bytes
- Benchmark: `data/grammar/de.heldout.tsv` (1,500)
- Protocol: 4 rounds, MIN_CONFIDENCE 0.0, slice `data/grammar/de.heldout.tsv`
- Scorer: strict span scorer (gold_score.py)
- Environment: HF Jobs cpu-performance (x86-64), ruby:3.4 image, kotoshu 1.0.24 (x86_64-linux platform gem), onnxruntime 0.11.9

## Measured score

| metric | value | 95% CI |
|---|---|---|
| precision | 0.9686 | not yet computed |
| recall | 0.4748 | not yet computed |
| F0.5 | 0.8018 | not yet computed |

No `ci` block is recorded for this row yet; the interval fields show `not yet computed` until a decode run writes per-sentence counts and the bootstrap fills them (see the README section on CI rows).

## Per-error-type attribution

Not yet computed for this row.

The German slice `data/grammar/de.heldout.tsv` carries no error-type labels and is scored by the strict span scorer (`gold_score.py`), so a per-type table does not exist for this row. The measured score above and the slice examples below are the available measured content; an attribution file `results/attribution/de_gate.json` (or `de_serving.json`) would be rendered here if a typed gold is adopted.


### Benchmark slice examples (gold pairs, not identified misses)

`de.heldout.tsv` carries 1,500 held-out (corrupted, clean) pairs. First 3 short differing pairs, for shape:

| corrupted | clean |
|---|---|
| Befreiung, Kontakte zur kommunistischen Führung und erset Ehe Als am 21. | Befreiung, Kontakte zur kommunistischen Führung und erste Ehe Als am 21. |
| Juli: Adnan mashoggi, saudi-arabischer Geschäftsmann (Waffenhändler) († 2017) 25. | Juli: Adnan Kashoggi, saudi-arabischer Geschäftsmann (Waffenhändler) († 2017) 25. |
| Heute ist die südliche Altstadtdurch moderne Gebäude überbaut. | Heute ist die südliche Altstadt durch moderne Gebäude überbaut. |

[Leaderboard](../LEADERBOARD.md) | [Benchmark README](../README.md) | [All cards](README.md)
