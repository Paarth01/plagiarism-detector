# CLAUDE.md

Context for Claude Code working on this repo. Read this before making changes.

## What this project is

A source-code plagiarism detection pipeline (`plagiarism-detector`), built
across 5 phases as a portfolio project. Full narrative and architecture
are in `README.md` — read that first for the "why," this file is the
"how to work on it."

## The standard this codebase holds itself to (do not lower it)

Every claim in this repo is backed by a passing test or a real benchmark
run — nothing is asserted without evidence. Specifically:

1. **No feature is "done" without a test.** Every module in `core/` and
   `scoring/` has a corresponding file in `tests/`. If you add a
   capability, add a test that would fail without it.
2. **Claimed fixes are benchmarked, not assumed.** When a change is
   supposed to close a gap (e.g. "this now catches X obfuscation
   technique"), write the before/after numbers into the relevant test's
   docstring or the README, the same way `tests/test_obfuscation_resistance.py`
   and `tests/test_pdg.py` do. Don't just say it works — show the number.
3. **Limitations are documented, not hidden.** Search `README.md` for
   "Known limitation" / "not resolved" / "out of scope" sections before
   assuming something isn't handled — it may be a deliberate, disclosed
   scope boundary (e.g. the loop-canonicalization pass only handles one
   specific idiom on purpose). Don't silently "fix" a documented
   limitation by making the score look better without actually solving
   the underlying case — that breaks the trust the README is built on.
4. **False positives matter as much as false negatives.** Every
   obfuscation-resistance fix in this repo was checked against a
   genuinely-different-code case to confirm it didn't start over-matching.
   Do the same for any new comparison logic.
5. **Benchmark against the real tool when possible**, not just internal
   consistency. `benchmarks/run_jplag_benchmark.py` downloads and runs
   actual JPlag as a subprocess — that pattern (test against the real
   external thing, not a mock) is the standard for this repo.

## Current status

See the checklist near the top of `README.md` for the authoritative,
up-to-date status. As of this file being written: Phases 1–5 are
complete and tested (90 tests passing), except CodeBERT semantic
embeddings, which were designed but never implemented because the
sandboxed environment this project was built in has no network path to
huggingface.co. That's the main thing left — see NEXT_STEPS.md.

## Running things

```bash
# Install deps
pip install -r requirements.txt

# Run the full test suite (do this before AND after any change)
python3 -m pytest tests/ -v

# Run the web service locally (as a module: see the Dockerfile for why)
python3 -m uvicorn api.main:app
# then open http://localhost:8000

# Re-run the real-JPlag benchmark (needs benchmarks/jplag.jar --
# download command is in benchmarks/run_jplag_benchmark.py's docstring)
python3 benchmarks/run_jplag_benchmark.py
```

## Repo layout

See the "Architecture" / file-structure section in `README.md` — it's
kept current and is more detailed than repeating it here.

## Things NOT to do

- Don't add dependencies that require downloading large model weights
  without checking network access first (this bit the CodeBERT work —
  see NEXT_STEPS.md for the right way to add it now that you likely have
  real network access).
- Don't remove or "simplify away" the disclosed-limitation comments in
  `core/normalize.py` and `core/pdg.py` — they're load-bearing
  documentation, not dead comments.
- Don't claim a gap is closed in the README without the benchmark numbers
  to back it up in a test file.
