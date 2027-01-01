# Per-sentence counts

`<row>.json` files here are the per-sentence `[tp, fp, fn]` counts used by
`bootstrap_ci.py` for the measured rows in `results/grammar.json`:

- `en_gate.json`, `en_serving.json`: `m2_type_attribution.py --counts` output
  over the official M2 matching (`--m2scorer`, `--max_unchanged_words 2`).
- `de_gate.json`, `de_serving.json`: `gold_score.py --counts` output from the
  strict span scorer; the two files are identical because the German artifact,
  threshold and decode are identical for the gate and serving rows.

Counts only (integers per sentence); no sentence text is stored here. Replay a
row's point estimates and 95% CI:

    python3 bootstrap_ci.py --counts-a results/counts/en_gate.json \
        --replicates 10000 --seed 20260102
