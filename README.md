# Code Similarity / Plagiarism Detector

A source-code plagiarism detection pipeline built on the same core algorithms
as production tools like MOSS and JPlag, hardened against documented
obfuscation attacks, and deployable as a real web service.

## Status: Phase 4 complete — deployable web service

- [x] Tokenizer, Winnowing, Greedy String Tiling, Union-Find (`core/`)
- [x] AST extraction + function-level comparison, batch analysis + clustering
- [x] Self-contained HTML report with line-level highlighting
- [x] Compiler-style normalization passes, all 4 documented obfuscation
      attacks solved (`core/normalize.py`)
- [x] **FastAPI web service + upload UI**, deployable via Docker
      (`api/main.py`, `Dockerfile`, `render.yaml`)
- [x] Unit tests — 22/22 passing (`tests/`)
- [x] Benchmarked against real JPlag v5.1.0
- [ ] Phase 5 (stretch): PDG comparison + CodeBERT semantic re-rank

## Running locally

```bash
pip install -r requirements.txt
python3 api/main.py
# open http://localhost:8000, upload 2+ .py files, view the report in-browser
```

## Deploying to Render

1. Push this repo to your own GitHub.
2. In the Render dashboard: **New +** -> **Blueprint** -> connect the repo.
   Render detects `render.yaml` automatically (Docker runtime, health
   check, free plan).
3. Render builds the image and starts the container. The app reads the
   `$PORT` environment variable Render injects automatically.
4. Visit the Render-provided URL — the upload UI is served at `/`, and
   `/health` is wired as the health check endpoint.

**Note on free-tier cold starts:** Render's free plan spins containers
down after inactivity; the first request after idling can take ~30-60s.

## Architecture

```
core/
  tokenizer.py, fingerprint.py, gst.py, union_find.py, ast_utils.py, normalize.py
scoring/
  similarity_score.py, ast_score.py, batch_analysis.py
reports/
  html_report.py
api/
  main.py            # Phase 4: FastAPI service -- upload UI + /analyze endpoint
Dockerfile           # Phase 4: containerized deployment
render.yaml           # Phase 4: Render blueprint config
benchmarks/
  run_jplag_benchmark.py
tests/
  test_core.py, test_ast.py, test_batch_and_report.py, test_obfuscation_resistance.py
data/sample_submissions/, data/class_submissions/, data/obfuscation_tests/
```

## Obfuscation resistance: what's actually solved vs. still open

All 4 documented obfuscation techniques solved with real compiler passes
(dead code elimination, copy propagation, dependency-aware statement
reordering, and scoped loop-idiom canonicalization). See
`tests/test_obfuscation_resistance.py` for exact before/after numbers.

## What this tool does NOT attempt to solve (by design)

LLM-generated code plagiarism is out of scope: this pipeline works by
finding a matching *source*, and LLM output has none.

## Usage

```bash
python3 scoring/batch_analysis.py path/to/submissions_dir
python3 reports/html_report.py path/to/submissions_dir -o report.html
python3 -m pytest tests/ -v
```
