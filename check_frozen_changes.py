#!/usr/bin/env python3
"""Fail when a frozen results row changes without a matching protocol note (#518).

Run on a pull request by the tests workflow against the base branch:

  python3 check_frozen_changes.py --base-ref origin/main

Rules:
- results/grammar.json: changing or removing an existing key under "rows"
  requires at least one new or changed entry in "notes" that mentions the row
  key (for example "en_serving: refilled from the 2027-01-15 decode run").
  Adding a new row is a per-release addition and needs no note.
- results/suggest-en.json: changing "engines" requires the top-level "note"
  to be updated.

For local inspection or tests, --base-file (and --suggest-base-file) compare
against saved JSON files instead of a git ref.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_RESULTS = "results/grammar.json"
DEFAULT_SUGGEST = "results/suggest-en.json"


def compare_results(base, head):
    """Return a list of violations for results/grammar.json."""
    errors = []
    base_rows = base.get("rows") or {}
    head_rows = head.get("rows") or {}
    base_notes = base.get("notes") or []
    head_notes = head.get("notes") or []
    base_note_set = set(base_notes)
    new_notes = [note for note in head_notes if note not in base_note_set]
    for key in sorted(base_rows):
        if key not in head_rows:
            if not any(key in note for note in new_notes):
                errors.append(
                    f"row {key!r} was removed without a new 'notes' entry "
                    f"mentioning {key!r}")
            continue
        if head_rows[key] != base_rows[key]:
            if not any(key in note for note in new_notes):
                errors.append(
                    f"row {key!r} changed without a new 'notes' entry "
                    f"mentioning {key!r}")
    return errors


def compare_suggest(base, head):
    """Return a list of violations for results/suggest-en.json."""
    errors = []
    if base.get("engines") is None:
        return errors
    if base.get("engines") != head.get("engines"):
        if head.get("note") == base.get("note"):
            errors.append(
                "engines changed without updating the top-level 'note'")
    return errors


def _resolve(path):
    p = Path(path)
    if not p.is_absolute():
        p = HERE / p
    return p


def _rel_to_repo(path):
    p = _resolve(path)
    try:
        return str(p.resolve().relative_to(HERE))
    except ValueError:
        return str(p)


def read_ref(ref, path):
    proc = subprocess.run(
        ["git", "-C", str(HERE), "show", f"{ref}:{_rel_to_repo(path)}"],
        capture_output=True, text=True)
    if proc.returncode != 0:
        return None
    return json.loads(proc.stdout)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base-ref", default="origin/main",
                    help="git ref holding the base version (default origin/main)")
    ap.add_argument("--base-file", default="",
                    help="base results/grammar.json file instead of a git ref")
    ap.add_argument("--results", default=DEFAULT_RESULTS,
                    help="head results/grammar.json (default results/grammar.json)")
    ap.add_argument("--suggest", default=DEFAULT_SUGGEST,
                    help="head results/suggest-en.json (default results/suggest-en.json)")
    ap.add_argument("--suggest-base-file", default="",
                    help="base results/suggest-en.json file instead of a git ref")
    args = ap.parse_args()

    if args.base_file:
        base_grammar = json.loads(Path(args.base_file).read_text(encoding="utf-8"))
    else:
        base_grammar = read_ref(args.base_ref, args.results)
        if base_grammar is None:
            raise SystemExit(
                f"cannot read {args.base_ref}:{args.results} (fetch the base ref "
                "with full history, or pass --base-file)")
    head_grammar = json.loads(_resolve(args.results).read_text(encoding="utf-8"))
    errors = compare_results(base_grammar, head_grammar)

    if args.suggest_base_file:
        base_suggest = json.loads(
            Path(args.suggest_base_file).read_text(encoding="utf-8"))
    elif args.base_file:
        base_suggest = None  # file mode without a base suggest file: skip
    else:
        base_suggest = read_ref(args.base_ref, args.suggest)
    suggest_path = _resolve(args.suggest)
    if base_suggest is not None and suggest_path.exists():
        head_suggest = json.loads(suggest_path.read_text(encoding="utf-8"))
        errors.extend(compare_suggest(base_suggest, head_suggest))

    if errors:
        print("FROZEN ROW CHECK FAILED:\n  " + "\n  ".join(errors),
              file=sys.stderr)
        raise SystemExit(1)
    print("OK: no frozen row changed without a matching protocol note")


if __name__ == "__main__":
    main()
