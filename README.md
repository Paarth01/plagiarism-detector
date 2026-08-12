# Code Similarity / Plagiarism Detector

A source-code plagiarism detection pipeline built on the same core algorithms
as production tools like MOSS and JPlag, hardened against real documented
obfuscation attacks.

## Why this exists

Existing detectors (MOSS, JPlag) top out around F1 ~0.5 on obfuscated
plagiarism benchmarks. This project implements the classical baseline
correctly, benchmarks it honestly against the real tools, and then goes
further: reproducing the exact obfuscation attacks the research documents,
measuring our own failure rate honestly, and fixing what's fixable with
real compiler techniques.

## Status: Phase 3 complete + obfuscation-resistance hardening pass

- [x] Tokenizer, Winnowing, Greedy String Tiling, Union-Find (`core/`)
- [x] AST extraction + function-level comparison (`core/ast_utils.py`, `scoring/ast_score.py`)
- [x] Batch analysis + Union-Find clustering (`scoring/batch_analysis.py`)
- [x] Self-contained HTML report with line-level highlighting (`reports/html_report.py`)
- [x] **Compiler-style normalization passes** — dead code elimination, copy
      propagation, dependency-aware canonical statement reordering, and
      loop-idiom canonicalization (`for` <-> `while`) (`core/normalize.py`)
      — see obfuscation benchmark below
- [x] Unit tests — 22/22 passing (`tests/`)
- [x] Benchmarked against real JPlag v5.1.0 (`benchmarks/run_jplag_benchmark.py`)
- [ ] Phase 4: FastAPI service + Docker
- [ ] Phase 5 (stretch): PDG comparison + CodeBERT semantic re-rank

## Obfuscation resistance: what's actually solved vs. still open

Research on production plagiarism detectors (Moss, JPlag, SIM, Sherlock)
consistently finds low similarity scores between original code and its
deliberately obfuscated copies. We built adversarial test cases matching
the documented attack categories and measured our own tool honestly,
before and after adding real compiler-style normalization passes:

| Obfuscation technique | Before normalization | After normalization | Status |
|---|---|---|---|
| Statement splitting | 84.2% (flat GST) | **100%** | Solved (copy propagation) |
| Injected dead code | 0% (flat GST) | **100%** | Solved (dead code elimination) |
| Reordered independent statements | 0% (flat GST) | **91.8%** | Solved (dependency-aware canonical reordering) |
| Loop-type conversion (`for` <-> `while`) | 0% (flat GST) | **100%** | Solved for the counting-loop idiom (loop canonicalization) |

All four fixes use standard, provably-correct compiler techniques: dead
code elimination, copy propagation, a dependency DAG + topological sort
for canonical statement ordering, and AST idiom-pattern rewriting for the
counting-while-loop-to-for-loop case. Verified not to introduce false
positives: two genuinely different functions still score 34.9% after
normalization, well below the review threshold
(`tests/test_obfuscation_resistance.py`).

**The loop-conversion fix is intentionally scoped, not a general
solution.** It only recognizes one specific idiom (`i = 0; while i <
len(seq): ... seq[i] ...; i += 1`) and correctly *abstains* on
while-loops that don't fit this exact shape -- e.g. one that returns the
counter itself rather than just indexing with it is left untouched,
since rewriting it would silently change what's being compared. A
while-loop with an early `break` or non-trivial stopping condition still
isn't caught; closing those fully requires dataflow/PDG-level semantic
equivalence checking, which the cited 2024/2025 research treats as an
open problem more broadly.

## What this tool does NOT attempt to solve (by design)

**LLM-generated code plagiarism** is out of scope for this architecture.
This pipeline works by finding a matching *source* between two
submissions. LLM-generated code has no such source. Detecting that is a
different problem (AI-content attribution, not code-similarity) needing
different techniques entirely.

## Architecture

```
core/
  tokenizer.py, fingerprint.py, gst.py, union_find.py, ast_utils.py
  normalize.py  # compiler-style passes: dead code elim, copy propagation,
                # dependency-aware canonical statement reordering,
                # loop-idiom canonicalization
scoring/
  similarity_score.py, ast_score.py, batch_analysis.py
reports/
  html_report.py
benchmarks/
  run_jplag_benchmark.py
tests/
  test_core.py, test_ast.py, test_batch_and_report.py
  test_obfuscation_resistance.py  # locks in before/after fixes for all
                                    # 4 attacks, including scope-guard
                                    # tests for the loop-idiom pass
data/sample_submissions/, data/class_submissions/, data/obfuscation_tests/
```

## Usage

```bash
python3 scoring/batch_analysis.py path/to/submissions_dir
python3 reports/html_report.py path/to/submissions_dir -o report.html
python3 -m pytest tests/ -v
```
