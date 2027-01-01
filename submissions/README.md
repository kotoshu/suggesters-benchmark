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

- `system`, `version`, `lang`, `benchmark`, `license`, `artifact_url`,
  `artifact_sha256`, `artifact_bytes`, `runner`.
- `row`: a `results/grammar.json`-shaped row — `rounds` (4),
  `min_confidence` and how it was selected, `accept_head` when the serving
  row enables a sentence-level accept head (threshold and sha256), `scorer`,
  `precision`, `recall`, `f0.5`, `decode_seconds`, `ms_per_sentence`
  (including model load), `ms_per_sentence_p50`, `ms_per_sentence_p95`,
  `peak_rss_mb`, and the `ci` block from `bootstrap_ci.py` (10,000
  replicates, seed 20260102, alpha 0.05, paired sentence-level bootstrap).
- `error_types`: for English, the `m2_type_attribution.py --json` output
  path or inline table; `null` for German (the slice has no error-type
  labels).

Do not commit decoded CoNLL-14 text, per-sentence English counts, the
CoNLL-14 test data, or the M² scorer: they are not redistributed here.
Keep those in your own artifact store and commit only the row, the CI
output and (for English) the per-type table.

## Commands

```bash
# German
python3 grammar_bench.py --lang de --rounds 4 --min-confidence 0.0 \
  --counts my-counts.json --json my-row.json
python3 bootstrap_ci.py --counts-a my-counts.json \
  --row-json my-row.json --row-out my-row-row.json \
  --label-a my-system --out my-row-ci.json

# English (supply your own CoNLL-14 copy and official M2 scorer)
python3 grammar_bench.py --lang en --conll14-dir /path/to/conll14 \
  --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
  --rounds 4 --min-confidence 0.0 --decoded-out decoded-en.txt \
  --json my-row.json
python3 m2_type_attribution.py decoded-en.txt \
  /path/to/conll14/official-2014.combined.m2 \
  --m2scorer /path/to/m2scorer/scripts/m2scorer.py \
  --json my-row.types.json --counts my-counts.json
python3 bootstrap_ci.py --counts-a my-counts.json \
  --row-json my-row.json --row-out my-row-row.json \
  --label-a my-system --out my-row-ci.json
```

## Review checklist

- [ ] The artifact is public, its SHA-256 is pinned, and its licence allows
      redistribution; the model is in the on-device class (runs on CPU
      without network on the check path).
- [ ] Decode is 4 rounds, whitespace-tokenised, through
      `grammar_decode.rb` or an implementation that reproduces it
      token-for-token on the slice.
- [ ] The gate row is `MIN_CONFIDENCE 0.0` with any sentence-level accept
      head disabled (tagger alone); the serving row states its
      `min_confidence`, any accept head threshold, and how they were chosen
      (if tuned on CoNLL-14, say so).
- [ ] `precision`, `recall`, `f0.5` reproduce from the submitted decoded
      output with the stated scorer; `artifact_sha256` matches the file
      measured.
- [ ] The `ci` block is from `bootstrap_ci.py` with the stated seed and
      replicate count (default 10,000 / 20260102).
- [ ] English rows carry the M² error-type table from the same decoded
      output.
- [ ] `ms_per_sentence` (including load), p50/p95 and `peak_rss_mb` come
      from the same run, and the runner is named.
- [ ] No licensed benchmark data, decoded CoNLL-14 text or per-sentence
      English counts are committed; `python3 -m unittest discover -s tests`
      and `python3 known_failures.py --check` pass.
- [ ] Any change to an existing `results/grammar.json` row has a `notes`
      entry naming the row (`check_frozen_changes.py`).

## No outside submissions yet

No outside row has been submitted as of 2027-01-02. The on-device class —
Mindscend MindType-style taggers and small local LLMs — is invited; see
the "On-device systems reported on other suites" section of
`../LEADERBOARD.md` for why a row on a different suite is not comparable
until it is run through this harness.
