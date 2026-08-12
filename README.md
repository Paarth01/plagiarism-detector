# Code Similarity / Plagiarism Detector

A source-code plagiarism detection pipeline built on the same core algorithms
as production tools like MOSS and JPlag — Winnowing document fingerprinting
and Greedy String Tiling — plus Union-Find clustering and an explainable
HTML report.

## Why this exists

Existing detectors (MOSS, JPlag) top out around F1 ~0.5 on obfuscated
plagiarism benchmarks. This project implements the classical baseline
correctly, benchmarks it honestly against the real tools, and adds the
clustering/reporting layer that turns a wall of pairwise scores into an
actionable review.

## Status: Phase 3 complete — clustering + explainable HTML report

- [x] Tokenizer, Winnowing, Greedy String Tiling, Union-Find (`core/`)
- [x] Two-stage scoring pipeline (`scoring/similarity_score.py`)
- [x] AST extraction + function-level comparison (`core/ast_utils.py`, `scoring/ast_score.py`)
- [x] **Batch analysis** across a whole submission set: all-pairs AST
      comparison + Union-Find clustering into plagiarism rings
      (`scoring/batch_analysis.py`)
- [x] **Self-contained HTML report**: summary table, cluster view, and
      per-pair source code with matched functions highlighted line-by-line
      (`reports/html_report.py`)
- [x] Unit tests — 16/16 passing (`tests/`)
- [x] Benchmarked against real JPlag v5.1.0 (`benchmarks/run_jplag_benchmark.py`)
- [ ] Phase 4: FastAPI service + Docker
- [ ] Phase 5 (stretch): PDG comparison + CodeBERT semantic re-rank

### Phase 3 demo: 5-submission class set, one 3-hop plagiarism chain

A realistic test: Alice's original work, Bob copies it (renamed vars),
Carol copies Bob but pads it with 4 unrelated decoy functions, Eve copies
Bob independently with her own renaming, and Dave writes something
genuinely original.

```
Pair                Similarity    Verdict
alice vs bob           100.0%     BLATANT
alice vs eve             67.9%    NEEDS_REVIEW
bob vs eve                67.9%    NEEDS_REVIEW
alice vs carol           59.2%    NEEDS_REVIEW
bob vs carol              59.2%   NEEDS_REVIEW
carol vs eve              40.2%   NEEDS_REVIEW
alice vs dave             19.0%   CLEAN
bob vs dave                19.0%  CLEAN
carol vs dave              11.4%  CLEAN
dave vs eve                 9.6%  CLEAN

Clusters (plagiarism rings):
  ['alice', 'bob', 'carol', 'eve']
```

Union-Find correctly collapses six flagged pairwise relationships into a
**single 4-person ring**, while cleanly excluding Dave's independent work.

Run it yourself:
```bash
python3 scoring/batch_analysis.py data/class_submissions
python3 reports/html_report.py data/class_submissions -o report.html
```

### Benchmark results (real JPlag v5.1.0, run locally)

| Test case | Ours (flat GST) | Ours (AST) | Real JPlag (AVG) |
|---|---|---|---|
| Reordered + renamed functions | 100.0% | 100.0% | 100.0% |
| 3 stolen functions + 4 unrelated decoys | 74.1% | 59.2% | 66.7% |

## Architecture

```
core/
  tokenizer.py, fingerprint.py, gst.py, union_find.py, ast_utils.py
scoring/
  similarity_score.py  # Phase 1: fingerprint pre-filter -> GST refine -> verdict
  ast_score.py           # Phase 2: per-function AST matching + weighted file score
  batch_analysis.py       # Phase 3: all-pairs comparison + Union-Find clustering
reports/
  html_report.py    # Phase 3: self-contained HTML report with line-level highlighting
benchmarks/
  run_jplag_benchmark.py  # runs real JPlag as a subprocess, compares to ours
tests/
  test_core.py, test_ast.py, test_batch_and_report.py
data/sample_submissions/, data/class_submissions/
                     # test fixtures for manual + automated testing
```

## Usage

```bash
python3 scoring/batch_analysis.py path/to/submissions_dir
python3 reports/html_report.py path/to/submissions_dir -o report.html
python3 -m pytest tests/ -v
```

## What makes this more than a tutorial clone

- **Correctness-tested**: every algorithm has unit tests.
- **Benchmarked, not just built**: real JPlag run as a subprocess and compared.
- **Explainable, not just a score**: the HTML report shows exactly which
  lines matched and how flagged pairs cluster into rings — the same
  triage problem real instructors report as the actual bottleneck.
