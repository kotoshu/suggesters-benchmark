# Grammar attribution files

`<row>.json` files here are `m2_type_attribution.py --json` outputs for a
measured row in `results/grammar.json` (for example `en_gate.json`,
`en_serving.json`). `known_failures.py` renders the per-error-type table from
them into `cards/<row>.md`; the tests workflow runs
`known_failures.py --check`, so a committed card must match its inputs.

The JSON carries `method` (`official-m2scorer` when `--m2scorer` was passed,
otherwise the documented `builtin-difflib-approx` fallback),
`exact_official_matching`, corpus `precision` / `recall` / `f0.5` /
`correct` / `proposed` / `gold`, `untagged_false_positives`, and `by_type`
rows with `type`, `gold`, `matched`, `missed`, `proposed`, `precision`,
`recall`, `f0.5` and `share_of_misses`.

Committed files: `en_gate.json` and `en_serving.json`, measured 2027-01-02 on
HF Jobs `cpu-performance` from a fresh decode of `kotoshu/grammar-en`
(official m2scorer matching, `--max_unchanged_words 2`; the corpus P/R/F0.5
reproduce the frozen rows to the digit). The German slice has no error-type
labels, so there is no attribution file for the German rows.

Do not commit text from the CoNLL-14 test set or m2scorer here: the official
gold data is not redistributed in this repository. Redistributable missed
examples for the cards go in `cards/examples/<row>.jsonl`; keep
`--unmatched` exports of CoNLL-14 sentences local.
