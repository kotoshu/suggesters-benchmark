# Submissions

Outside submissions to the on-device grammar-correction leaderboard
(`../LEADERBOARD.md`). One JSON file per system and operating point, named
`<system>-<lang>-<operating-point>.json`, following `row.template.json`.

The benchmark slices and scorers are described in `../LEADERBOARD.md` and
`../README.md`. English is CoNLL-2014 (1,312 sentences, official M² scorer
with `--max_unchanged_words 2`); German is the held-out corruption slice
`../data/grammar/de.heldout.tsv` (1,500 pairs, strict span scorer). Both
decode at 4 rounds through the serving path (`../grammar_decode.rb`).

## What a submission carries

1. `system`, `version`, `lang`, `benchmark`, `license`, `artifact_url`,
   `artifact_sha256`, `artifact_bytes`, `runner`.
2. `rounds` (4), `min_confidence` and how it was selected, `scorer`.
3. `precision`, `recall`, `f0.5`.
4. `ci`: the path to (or inline copy of) the `bootstrap_ci.py` output for
   the row — paired sentence-level bootstrap, 10,000 replicates, seed
   20260102, alpha 0.05. English counts come from `m2_type_attribution.py
   --counts` (the official M² scorer's edit extraction); German counts come
   from `gold_score.py --counts`.
5. For English: `error_types` — the `m2_type_attribution.py --json` table
   for the same decoded output.
6. `ms_per_sentence` (including model load), `ms_per_sentence_p50`,
   `ms_per_sentence_p95`, `peak_rss_mb` from the same decode run.

Do not commit decoded CoNLL-14 text, per-sentence English counts, the
CoNLL-14 test data, or the M² scorer: they are not redistributed here.
Keep those in your own artifact store and commit only the row, CI output
and (for English) the per-type table.

## Commands

```bash
# German
python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0 \
  --save-decoded decoded-de.txt --counts counts-de.json --json my-row.json
python3 bootstrap_ci.py --counts-a counts-de.json \
  --label-a my-system --out my-row.ci.json

# English (supply your own CoNLL-14 copy and official M2 scorer)
python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
  --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
  --rounds 4 --min-confidence 0.0 --save-decoded decoded-en.txt \
  --json my-row.json
python3 m2_type_attribution.py decoded-en.txt \
  /path/to/conll14/official-2014.combined.m2 \
  --m2scorer-dir /path/to/m2scorer --json my-row.types.json \
  --counts counts-en.json
python3 bootstrap_ci.py --counts-a counts-en.json \
  --label-a my-system --out my-row.ci.json
```

## Review checklist

- [ ] The artifact is public, its SHA-256 is pinned, and its licence allows
      redistribution; the model is in the on-device class (runs on CPU
      without network on the check path).
- [ ] Decode is 4 rounds, whitespace-tokenised, through
      `grammar_decode.rb` or an implementation that reproduces it
      token-for-token on the slice.
- [ ] The gate row is `MIN_CONFIDENCE 0.0`; the serving row states its
      `min_confidence` and how it was chosen (if tuned on CoNLL-14, say so).
- [ ] `precision`, `recall`, `f0.5` reproduce from the submitted decoded
      output with the stated scorer; `artifact_sha256` matches the file
      measured.
- [ ] The CI output is from `bootstrap_ci.py` with the stated seed and
      replicate count (default 10,000 / 20260102).
- [ ] English rows carry the M² error-type table from the same decoded
      output.
- [ ] `ms_per_sentence` (including load), p50/p95 and `peak_rss_mb` come
      from the same run, and the runner is named.
- [ ] No licensed benchmark data, decoded CoNLL-14 text or per-sentence
      English counts are committed; `python3 -m unittest discover -s tests`
      passes.

## No outside submissions yet

No outside row has been submitted as of 2027-01-02. The on-device class —
Mindscend MindType-style taggers and small local LLMs — is invited; see
the "On-device systems reported on other suites" section of
`../LEADERBOARD.md` for why a row on a different suite is not comparable
until it is run through this harness.
