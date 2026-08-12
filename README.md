# Code Similarity / Plagiarism Detector

A source-code plagiarism detection pipeline built on the same core algorithms
as production tools like MOSS and JPlag — Winnowing document fingerprinting
and Greedy String Tiling.

## Why this exists

Existing detectors (MOSS, JPlag) top out around F1 ~0.5 on obfuscated
plagiarism benchmarks. This project implements the classical baseline
correctly, benchmarks it honestly against the real tools, and builds
toward layers that catch what the baseline misses.

## Status: Phase 2 complete, benchmarked against real JPlag

- [x] Tokenizer with identifier/literal abstraction (`core/tokenizer.py`)
- [x] Winnowing fingerprinting (`core/fingerprint.py`)
- [x] Greedy String Tiling (`core/gst.py`)
- [x] Union-Find clustering (`core/union_find.py`)
- [x] Two-stage scoring pipeline (`scoring/similarity_score.py`)
- [x] AST extraction + structural normalization (`core/ast_utils.py`)
- [x] Function-level AST comparison: exact structural hashing + GST fallback
      for partial matches, greedy bipartite matching, size-weighted file
      score (`scoring/ast_score.py`)
- [x] Unit tests — 12/12 passing (`tests/test_core.py`, `tests/test_ast.py`)
- [x] **Benchmarked against real JPlag v5.1.0** (downloaded jar, run as a
      subprocess, real JSON output parsed) — see results below
      (`benchmarks/run_jplag_benchmark.py`)
- [ ] Phase 3: HTML report with line-level match highlighting
- [ ] Phase 4: FastAPI service + Docker
- [ ] Phase 5 (stretch): PDG comparison + CodeBERT semantic re-rank

### Benchmark results (real JPlag v5.1.0, run locally)

| Test case | Ours (flat GST) | Ours (AST) | Real JPlag (AVG) |
|---|---|---|---|
| Reordered + renamed functions | 100.0% | 100.0% | 100.0% |
| 3 stolen functions + 4 unrelated decoys | 74.1% | 59.2% | 66.7% |

Our from-scratch Phase 1 implementation lands within ~7 points of JPlag on
the harder case, and matches exactly on the clean reorder case.

**Why Phase 1 and Phase 2 disagree on the harder case (74.1% vs 59.2%):**
they're answering different questions. Flat GST measures raw token overlap,
which lets a few strong matches inflate the score. AST-level scoring is
function-weighted and penalizes every unmatched function's size in the
denominator. Neither number is "wrong" — a real report should show both.

## Architecture

```
core/
  tokenizer.py     # source -> normalized token stream
  fingerprint.py    # Winnowing: k-gram hash + sliding-window min-select
  gst.py             # Greedy String Tiling: precise reordering-resistant match
  union_find.py      # DSU for clustering flagged pairs
  ast_utils.py        # AST extraction + structural normalization/hashing
scoring/
  similarity_score.py  # Phase 1: fingerprint pre-filter -> GST refine -> verdict
  ast_score.py           # Phase 2: per-function AST matching + weighted file score
benchmarks/
  run_jplag_benchmark.py  # runs real JPlag as a subprocess, compares to ours
tests/
  test_core.py       # tokenizer/fingerprint/GST/union-find tests
  test_ast.py          # AST extraction + comparison tests
data/sample_submissions/
                     # example files including the reordered/renamed and
                     # decoy-function benchmark cases
```

## Usage

```bash
python3 scoring/similarity_score.py path/to/a.py path/to/b.py
python3 scoring/ast_score.py path/to/a.py path/to/b.py
python3 -m pytest tests/ -v
```

## What makes this more than a tutorial clone

- **Correctness-tested**: every algorithm has unit tests.
- **Benchmarked, not just built**: real JPlag run as a subprocess and
  compared, not just claimed to work.
- **Explicit about limitations**: token/GST-level matching is the *weakest*
  layer real research shows — later phases exist specifically to address that.
