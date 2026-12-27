# Code Similarity / Plagiarism Detector

A source-code plagiarism detection pipeline built on the same core algorithms
as production tools like MOSS and JPlag — Winnowing document fingerprinting
and Greedy String Tiling — with a roadmap toward AST, program-dependence-graph,
and semantic-embedding layers used by state-of-the-art research tools (Dolos,
CodeBERT-based detectors).

## Why this exists

Existing detectors (MOSS, JPlag) top out around F1 ~0.5 on obfuscated
plagiarism benchmarks, and are increasingly challenged by both structural
obfuscation (reordering, bloating) and LLM-paraphrased code. This project
implements the classical baseline correctly, benchmarks it honestly, and
builds toward the layers that catch what the baseline misses.

## Status: Phase 3 complete + obfuscation-resistance hardening pass

- [x] Tokenizer with identifier/literal abstraction (`core/tokenizer.py`)
- [x] Winnowing fingerprinting (`core/fingerprint.py`)
- [x] Greedy String Tiling (`core/gst.py`)
- [x] Union-Find clustering (`core/union_find.py`)
- [x] Two-stage scoring pipeline: fingerprint pre-filter -> GST refinement
      (`scoring/similarity_score.py`)
- [x] AST extraction + structural normalization (`core/ast_utils.py`)
- [x] Function-level AST comparison (`scoring/ast_score.py`)
- [x] Batch analysis + Union-Find clustering (`scoring/batch_analysis.py`)
- [x] Self-contained HTML report with line-level highlighting (`reports/html_report.py`)
- [x] **Compiler-style normalization passes** — dead code elimination, copy
      propagation, dependency-aware canonical statement reordering, and
      loop-idiom canonicalization (`for` &harr; `while`)
      (`core/normalize.py`) — see obfuscation benchmark below
- [x] **FastAPI web service + upload UI**, deployable via Docker
      (`api/main.py`, `Dockerfile`, `render.yaml`)
- [x] **PDG (Program Dependence Graph) comparison** — data + control
      dependence edges, Weisfeiler-Lehman graph hashing for
      renaming/reordering-resistant structural fingerprinting
      (`core/pdg.py`, `scoring/pdg_score.py`) — see results below
- [x] Unit tests — 90 passing (`tests/`), run in CI
- [x] Benchmarked against real JPlag v5.1.0 (`benchmarks/run_jplag_benchmark.py`)
- [ ] CodeBERT semantic embeddings — **blocked in this environment**
      (needs Hugging Face model weights, unreachable from this sandbox's
      network allowlist). Documented as future work below with exact
      steps to build it locally via Claude Code.
- [x] **Stylometric feature extraction** — identifier naming stats,
      comment/docstring density, cyclomatic complexity, formatting
      regularity (`core/style_features.py`) — an ADJACENT capability to
      similarity detection, not a fix for the LLM-plagiarism gap; see
      honest scope note below and in the module itself.

## Stylometric layer: what's tested vs. what's illustrative-only

This exists because of the earlier documented gap: LLM-generated code
plagiarism can't be caught by source-matching (there's no source to
match). A stylometric layer detects a *different* signal — whether code's
*style* looks AI-typical — which is adjacent, not equivalent.

**What's real and tested** (`tests/test_style.py`): the feature extraction
itself. Cyclomatic complexity, docstring ratio, snake_case ratio, and
identifier-length entropy are computed deterministically and verified
against known inputs — e.g. an `if/elif/else` correctly measures
complexity 3, straight-line code measures 1.

**What's explicitly NOT validated** (`scoring/style_score.py`'s
`ai_likelihood_score()`): the feature *weights*. Building a real
classifier needs a labeled paired dataset (real human code + real
LLM-paraphrased versions of the same code) — the 2025 research cited
above builds exactly such a dataset at ~100k-snippet scale. This project
has no such dataset. The weights here were hand-picked to separate 4
illustrative samples this project's own author wrote *deliberately
differently* (`data/style_samples/` — 2 terse/undocumented, 2
verbose/docstring-heavy) to prove the pipeline mechanics work end-to-end.
That's a mechanics test, not an accuracy benchmark, and the code and
tests say so explicitly rather than letting the passing tests imply more
than they prove. Presenting `ai_likelihood_score()`'s output as a
calibrated probability anywhere (a report, an interview) would be
overclaiming — the honest claim is "the pipeline runs and the signal
points the right direction on illustrative examples," not "this detects
AI-generated code."

## Phase 5: PDG layer results

Built to catch structural equivalence the AST/GST layer under-scores.
Found and fixed a real bug in the process (see below), then benchmarked
against the specific case that justifies this layer's existence:

| Test case | AST/GST layer | PDG layer |
|---|---|---|
| Renamed identical logic | 100% | 100% |
| **Branch swap + negated condition** (`if x: A else: B` &rarr; `if not x: B else: A`) | **83.3%** | **100%** |
| Dead code injection (after normalization) | 100% | 100% |
| Genuinely different logic (false-positive guard) | 34.9% | **0%** |

The branch-swap case is the real differentiator: swapping which literal
branch each assignment lives in, combined with negating the condition,
changes the AST's linear token order enough to degrade GST's score to
83.3% — but the *dependency structure* (which values depend on which
condition) is completely unchanged, and PDG correctly recognizes that as
100% equivalent. This is exactly the class of restructuring a graph
representation is supposed to catch that a sequence representation
structurally cannot, regardless of how much normalization you throw at
the sequence.

**Bug caught during development, worth keeping visible:** the first PDG
implementation ran on *raw* (non-normalized) ASTs and scored the
dead-code-injection attack at 0% — a regression versus the AST layer's
100%, because unmatched dummy statements added extra unmatched graph
nodes. Fixed by feeding PDG construction through the same
`core/normalize.py` passes the AST layer already uses
(`test_pdg_benefits_from_normalization_pass` locks this in). Worth
noting in an interview: layering a new comparison method on top of
existing work doesn't automatically inherit that work's robustness —
it has to be wired through deliberately, and testing is what catches it
when it isn't.

## Future work: CodeBERT semantic embeddings (not built — documented path)

This is the one piece of the original roadmap genuinely not built, and
not built for an infrastructure reason rather than a difficulty reason:
it needs pretrained model weights from Hugging Face, and the sandboxed
environment this project was developed in has no network path to
`huggingface.co`. To add this layer on a machine with normal internet
access (e.g. via Claude Code locally):

```bash
pip install transformers torch
```

```python
from transformers import AutoTokenizer, AutoModel
import torch

tokenizer = AutoTokenizer.from_pretrained("microsoft/codebert-base")
model = AutoModel.from_pretrained("microsoft/codebert-base")

def embed(code: str):
    tokens = tokenizer(code, return_tensors="pt", truncation=True, max_length=512)
    with torch.no_grad():
        output = model(**tokens)
    return output.last_hidden_state.mean(dim=1)  # mean-pooled embedding

similarity = torch.nn.functional.cosine_similarity(embed(code_a), embed(code_b))
```

This would slot in as a fourth comparison layer alongside GST/AST/PDG,
specifically targeting the case none of the other three can address:
code that's genuinely semantically equivalent but shares no syntactic
lineage at all (e.g. two different LLM completions of the same prompt,
or a from-scratch reimplementation). Calibrating a similarity threshold
for this layer would need a small labeled dataset of known-equivalent
vs. known-different function pairs — a natural next step, not attempted
here since it can't be validated without the model actually running.

## Running locally

```bash
pip install -r requirements.txt
python3 -m uvicorn api.main:app
# open http://localhost:8000, upload 2+ .py files, view the report in-browser
# (python3 api/main.py works too, but each analysis then re-imports the web stack)
```

## Deploying to Render

1. Push this repo to your own GitHub (e.g. `Paarth01/plagiarism-detector`).
2. In the Render dashboard: **New +** -> **Blueprint** -> connect the repo.
   Render will detect `render.yaml` automatically and configure everything
   (Docker runtime, health check, free plan).
   - Alternatively, without the blueprint: **New +** -> **Web Service** ->
     connect the repo -> set **Runtime: Docker** -> leave the Dockerfile
     path as `./Dockerfile` -> deploy.
3. Render builds the image and starts the container. The app reads the
   `$PORT` environment variable Render injects automatically (already
   wired up in `api/main.py`), so no manual port configuration is needed.
4. Once deployed, visit the Render-provided URL — the upload UI is served
   at `/`, and `/health` is wired as the health check endpoint.

**Note on free-tier cold starts:** Render's free plan spins containers
down after inactivity; the first request after idling can take ~30-60s
while it spins back up. This is expected behavior, not a bug in the app.

## Web app limits

`/analyze` compares every pair of files, and every pair of functions across
them, so a request's cost grows with the square of the code uploaded, and
some code is far slower than its size suggests (functions that are slow to
normalise, many near-identical functions). So the analysis runs in a child
process that is stopped after a time limit, and uploads that are clearly
too big are refused before it starts. The limits can be changed with
environment variables:

| Variable | Default | What it limits |
|---|---|---|
| `WINNOW_ANALYSIS_TIMEOUT` | 60 | seconds an analysis may run before it is stopped |
| `WINNOW_MAX_FILES` | 50 | files per request |
| `WINNOW_MAX_SOURCE_KB` | 200 | size of all files together |
| `WINNOW_MAX_FUNCTION_NODES` | 2000 | AST nodes in one function (the sample submissions have about 9 per line, so roughly 220 lines) |
| `WINNOW_MAX_NODES` | 30000 | AST nodes in all functions together; each function counts as at least 30 |

`benchmarks/api_limits.py` sends the worst uploads found by adversarial
reviews of these limits through `/analyze`. At the defaults, on a laptop:

| Upload | Result |
|---|---|
| 2 files, 7 random functions each | 200 in 8.4 s |
| 15 files, one shuffled function each | 200 in 56.7 s, 3.3 MB report |
| 50 files, 20 tiny distinct functions each | 200 in 42.7 s, 11.4 MB report |
| 2 files, 7 slow-to-normalise functions each | stopped at 60 s (413) |
| 50 files with 1,000-character names | 200 in 3.7 s, 5.4 MB report |
| 50 one-line files of quote characters | 200 in 3.2 s, 6.4 MB report |

Times vary between runs: in an earlier run the second and third cases also
hit the time limit. Reports can pass 5 MB because every pair also lists its
matched functions.

So uploads within every limit can still take longer than the time limit;
they get a 413 saying so. If the analysis process crashes instead, the
request gets a 500 at once, and the process exits if the server dies. A
smaller instance is slower: lower the limits or raise the timeout there. The
CLI (`reports/html_report.py`) has no limits.

Other responses:
- **400**: a file can't be decoded or parsed. The message names the file,
  and the line for a syntax error. Files are decoded the way Python does
  (a coding declaration or BOM, else UTF-8).
- **411**: the request has no `Content-Length`, or is chunked.
- **413**: a limit above was exceeded; the message says which.
- **503** (with `Retry-After: 30`): another analysis, or another public
  source check, is running. One of each runs at a time.

A report embeds source code for the most similar pairs first, up to 5 MB of
rendered source; the remaining pairs list their matched functions only.
Submission and function names are shortened to 64 characters, keeping both
ends.

## Feature: single-file public-source check

Separate from the peer-to-peer `/analyze` flow — checks ONE uploaded file
against GitHub's public code search, not "the internet" or academic
papers (no such database exists that this project has access to; see
the "What this tool does NOT attempt to solve" section above for why
that distinction matters).

**To turn this on**, set a `GITHUB_TOKEN` environment variable on your
Render service (Dashboard -> your service -> Environment -> Add
Environment Variable). Generate a token at `github.com/settings/tokens`
with no special scopes needed (public code search only requires
authentication for rate-limit purposes, not permissions). Without this
variable set, the feature stays visibly disabled with a clear message —
it does not silently fail or return fake results.

**Real, tested constraints** (confirmed empirically during development,
not assumed from docs): GitHub's code search API allows 10
requests/minute even when authenticated, so each check covers at most 5
distinctive fragments per file — not exhaustive coverage. Unauthenticated
access is effectively unusable (60/hour shared across all unauthenticated
callers from the same IP).

## Obfuscation resistance: what's actually solved vs. still open

Research on production plagiarism detectors (Moss, JPlag, SIM, Sherlock)
consistently finds low similarity scores between original code and its
deliberately obfuscated copies — obfuscation attacks systematically defeat
token/AST-level tools. We built adversarial test cases matching the
documented attack categories and measured our own tool honestly, before
and after adding real compiler-style normalization passes:

| Obfuscation technique | Before normalization | After normalization | Status |
|---|---|---|---|
| Statement splitting (`x=a*a; y=x+b` vs `y=a*a+b`) | 84.2% (flat GST) | **100%** | Solved (copy propagation) |
| Injected dead code (unused dummy vars) | 0% (flat GST) | **100%** | Solved (dead code elimination) |
| Reordered independent statements | 0% (flat GST) | **91.8%** | Solved (dependency-aware canonical reordering) |
| Loop-type conversion (`for` &harr; `while`) | 0% (flat GST) | **100%** | Solved for the counting-loop idiom (loop canonicalization) — scoped, see below |

The first three are real fixes using standard, provably-correct compiler
techniques (dead code elimination, copy propagation, and a dependency DAG
with topological sort for canonical statement ordering — the same
algorithm family used for build-order and course-prerequisite problems).
They're verified not to introduce false positives: two genuinely
different functions still score 34.9% after normalization, well below
the review threshold (see `tests/test_obfuscation_resistance.py`).

**The loop-conversion fix is intentionally scoped, not a general solution.**
It only recognizes one specific idiom: `i = 0; while i < len(seq): ... seq[i]
...; i += 1`, and rewrites it to canonical `for elem in seq:` form via AST
pattern matching (`core/normalize.py`'s `canonicalize_loops`). It correctly
**abstains** on while-loops that don't fit this exact shape — e.g. a loop
that returns the counter itself (`return i`) rather than just indexing with
it is left untouched, since rewriting it would silently change what's being
compared (verified by `test_loop_canonicalization_correctly_abstains_on_non_idiom_while_loops`).
A while-loop with an early `break`, multiple counters, or a non-trivial
stopping condition still isn't caught — closing those fully requires
dataflow/PDG-level semantic equivalence checking, which the cited 2024/2025
research (ICSE 2024 token-sequence-normalization paper, KIT 2025
dissertation on obfuscation-attack mitigation) treats as an open research
problem. **Phase 5 (semantic embeddings)** is scoped to address that
general case; this pass solves the specific, common case a student
obfuscating code by hand is most likely to actually write.

## What this tool does NOT attempt to solve (by design)

**LLM-generated code plagiarism** is out of scope for this architecture,
not an oversight. This entire pipeline works by finding a matching
*source* between two submissions. LLM-generated code has no such source —
it's newly generated per-request, and two students independently
prompting the same model can get genuinely different implementations
even when both "cheated" in the sense the instructor cares about.
Detecting that is a different problem (AI-content attribution, not
code-similarity), needs different techniques entirely (stylistic
fingerprinting trained on paired human/LLM-paraphrased datasets), and
claiming this tool addresses it would be overselling what it can
actually do. Two real paths exist to add an adjacent (not equivalent)
capability here: a stylometric heuristic classifier (buildable without
external model access) or CodeBERT-style semantic embeddings (needs
pretrained model weights this environment can't reach) — neither
actually closes the "find the source" gap this tool is built around;
both just add a different, complementary signal.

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
**single 4-person ring**, while cleanly excluding Dave's independent work
— this is the exact "who's actually in this together" view a plagiarism
review needs, not just a wall of isolated percentages.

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

Our from-scratch Phase 1 implementation lands within ~7 points of JPlag on
the harder case, and matches exactly on the clean reorder case — a solid
result for a project built from published algorithm descriptions rather
than JPlag's source.

**Why Phase 1 and Phase 2 disagree on the harder case (74.1% vs 59.2%):**
they're answering different questions. Flat GST measures "how much of the
raw token stream matches," which lets a few strong matches inflate the
score. AST-level scoring is function-weighted and penalizes *every*
unmatched function's size in the denominator — so it more heavily
penalizes the four decoy functions. Neither number is "wrong"; a real
report should show both, plus the AST layer's per-function breakdown,
which is what actually makes a case actionable instead of just a
suspicious score.

See the full roadmap and design rationale in `docs/roadmap.md` (add as you go).

## Architecture

```
core/
  tokenizer.py     # source -> normalized token stream (strips comments,
                    # abstracts identifiers/literals, keeps keywords/structure)
  fingerprint.py    # Winnowing: k-gram hash + sliding-window min-select
  gst.py             # Greedy String Tiling: precise reordering-resistant match
  union_find.py      # DSU for clustering flagged pairs into plagiarism rings
  ast_utils.py        # AST extraction + structural normalization/hashing
  normalize.py         # compiler-style passes: dead code elim, copy propagation,
                        # dependency-aware canonical statement reordering,
                        # loop-idiom canonicalization
  pdg.py                # Phase 5: Program Dependence Graph + Weisfeiler-Lehman hashing
scoring/
  similarity_score.py  # Phase 1: fingerprint pre-filter -> GST refine -> verdict
  ast_score.py           # Phase 2: per-function AST matching + weighted file score
  batch_analysis.py       # Phase 3: all-pairs comparison + Union-Find clustering
  pdg_score.py             # Phase 5: per-function PDG graph-similarity matching
reports/
  html_report.py    # Phase 3: self-contained HTML report with line-level highlighting
api/
  main.py            # Phase 4: FastAPI service -- upload UI + /analyze endpoint
  isolated.py        # runs an analysis in a child process with a time limit
Dockerfile           # Phase 4: containerized deployment
render.yaml           # Phase 4: Render blueprint config
benchmarks/
  run_jplag_benchmark.py  # runs real JPlag as a subprocess, compares to ours
  api_limits.py           # worst-case uploads against the web app's limits
tests/
  test_core.py       # tokenizer/fingerprint/GST/union-find tests
  test_ast.py          # AST extraction + comparison tests
  test_batch_and_report.py  # clustering + HTML report tests
  test_api.py          # web API: uploads, limits, error responses
  test_obfuscation_resistance.py  # locks in before/after obfuscation fixes,
                                    # documents the loop-conversion gap as
                                    # intentionally open, not a bug
data/sample_submissions/
                     # example files for manual testing, including the
                     # reordered/renamed and decoy-function benchmark cases
data/class_submissions/
                     # 5-submission set demoing a realistic plagiarism ring
data/obfuscation_tests/
                     # adversarial test cases: one per documented obfuscation
                     # technique from the research (dead code, statement
                     # splitting, reordering, loop conversion)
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
   - 0-15%: clean
   - 15-40%: pre-filtered as "maybe" but GST usually confirms clean
   - 40-80%: needs manual review
   - 80%+: blatant

## Usage

```bash
# Compare two files directly
python3 scoring/similarity_score.py path/to/a.py path/to/b.py

# Run the test suite
python3 -m pytest tests/ -v
```

## What makes this more than a tutorial clone

- **Correctness-tested**: every algorithm has unit tests, including a
  regression test that caught a real bug during development (a naive
  per-call token-to-character mapping that silently made unrelated files
  look identical to the comparison algorithm — fixed with a stable global
  hash-based mapping).
- **Benchmarked, not just built**: Phase 2 includes running the same
  submission set through real JPlag and reporting agreement/disagreement,
  not just claiming the implementation "works."
- **Explicit about limitations**: token/GST-level matching is the *weakest*
  layer real research shows (MOSS caps around F1 0.5 on obfuscated code)
  — later phases exist specifically to address that, not just to add
  scope for its own sake.

## Roadmap detail

| Phase | What | Why |
|---|---|---|
| 1 | Token fingerprinting + GST | Matches copy-paste and renaming (baseline, done) |
| 2 | AST structural comparison | Catches statement reordering, if/else swaps |
| 3 | Clustering + HTML report | Groups multi-way rings, shows *where* matches are |
| 4 | FastAPI + Docker + benchmarks | Production packaging, resume-ready deliverable |
| 5 | PDG + CodeBERT embeddings | Catches logic-preserving rewrites and LLM paraphrasing |
