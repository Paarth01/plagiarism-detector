# Code Similarity / Plagiarism Detector

A source-code plagiarism detection pipeline built on the same core algorithm
as production tools like MOSS — Winnowing document fingerprinting — plus
Greedy String Tiling (JPlag's algorithm) for precise matching.

## Why this exists

Existing detectors (MOSS, JPlag) top out around F1 ~0.5 on obfuscated
plagiarism benchmarks. This project implements the classical baseline
correctly and benchmarks it honestly, as the foundation for later layers
that catch what the baseline misses.

## Status: Phase 1 complete

- [x] Tokenizer with identifier/literal abstraction (`core/tokenizer.py`)
- [x] Winnowing fingerprinting (`core/fingerprint.py`)
- [x] Greedy String Tiling (`core/gst.py`)
- [x] Union-Find clustering, ready for later batch analysis (`core/union_find.py`)
- [x] Two-stage scoring pipeline: fingerprint pre-filter -> GST refinement
      (`scoring/similarity_score.py`)
- [x] Unit tests — 7/7 passing (`tests/test_core.py`)
- [ ] Phase 2: AST-based structural comparison + JPlag benchmark
- [ ] Phase 3: HTML report with line-level match highlighting
- [ ] Phase 4: FastAPI service + Docker
- [ ] Phase 5 (stretch): PDG comparison + CodeBERT semantic re-rank

## Architecture

```
core/
  tokenizer.py     # source -> normalized token stream
  fingerprint.py    # Winnowing: k-gram hash + sliding-window min-select
  gst.py             # Greedy String Tiling: precise reordering-resistant match
  union_find.py      # DSU, for clustering flagged pairs in a later phase
scoring/
  similarity_score.py  # orchestrates: fingerprint pre-filter -> GST refine -> verdict
tests/
  test_core.py       # correctness tests for every module above
data/sample_submissions/
                     # example files for manual testing
```

## Design rationale (why two comparison stages)

Running full Greedy String Tiling on every pair in a class of N submissions
is O(N^2 * n*m) — too slow to scale. Real tools solve this by pre-filtering:

1. **Fingerprint stage** (cheap, ~O(n) per file): Winnowing gives every file
   a small fingerprint set. Jaccard similarity between fingerprint sets is a
   fast, rough estimate — used only to decide whether a pair is worth a
   closer look.
2. **GST stage** (precise, only run on candidates that pass the pre-filter):
   Greedy String Tiling finds the actual matching regions and produces a
   Dice-coefficient similarity score, following JPlag's convention:
   - 0-15%: clean, 15-40%: maybe, 40-80%: needs manual review, 80%+: blatant

## Usage

```bash
python3 scoring/similarity_score.py path/to/a.py path/to/b.py
python3 -m pytest tests/ -v
```

## What makes this more than a tutorial clone

**Correctness-tested**: every algorithm has unit tests, including a
regression test that caught a real bug during development — a naive
per-call token-to-character mapping that silently made unrelated files
look identical to the comparison algorithm, fixed with a stable global
hash-based mapping.
