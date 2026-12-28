# NEXT_STEPS.md

What's left, in order. Last checked against the repo on 28 Dec 2026. This is a
todo list, not documentation; see README.md and .claude/CLAUDE.md for the "why".

## Done

- [x] On GitHub with an MIT `LICENSE`.
- [x] CI (`.github/workflows/tests.yml`) runs `pytest` on pushes to `main` and
      on pull requests into it, builds the Docker image, and runs one analysis
      inside the container.
- [x] Stylometric layer: `core/style_features.py`, `scoring/style_score.py`.
      The README's "Stylometric layer" section says what's tested and what's
      illustrative only. Real calibration needs a labelled dataset; the module
      docstring of `scoring/style_score.py` says what's missing.

## 1. Deploy to Render (not done)

There is no live URL yet: none in the README, and the repo's website field is
empty.

- [ ] In Render: New -> Blueprint -> connect the repo. It reads `render.yaml`;
      the README's "Deploying to Render" section has the steps.
- [ ] Smoke-test: `curl https://<your-app>.onrender.com/health`, then upload
      the five files in `data/class_submissions/` through the UI. The CLI
      (`python scoring/batch_analysis.py data/class_submissions`) puts alice,
      bob, carol and eve in one ring and leaves dave out; the UI should match.
- [ ] Add the live URL to the README and the repo's website field, and link it
      from the portfolio site.

## 2. Build the CodeBERT semantic layer (the one unbuilt layer)

Downloading `microsoft/codebert-base` needs access to huggingface.co.

- [ ] `pip install transformers torch`
- [ ] Create `core/semantic.py` with the `embed()` function sketched in the
      README's "Future work: CodeBERT semantic embeddings" section (the
      mean-pooled last hidden state of `microsoft/codebert-base`), and compare
      embeddings with cosine similarity as the sketch does.
- [ ] Create `scoring/semantic_score.py` with the same per-function matching
      and greedy bipartite pairing as `scoring/pdg_score.py`. Choose the file
      score on purpose: `pdg_score.py` divides the summed match similarities by
      the larger function count, so every function counts equally, while
      `ast_score.py` weights functions by size.
- [ ] **Before claiming it works**, add 2-3 adversarial cases to
      `data/semantic_tests/`: pairs of functions that are logically equivalent
      but share almost no syntax (e.g. an iterative and a recursive version of
      the same algorithm), the way `data/pdg_tests/branch_swap.py` was built to
      stress the PDG layer.
- [ ] Benchmark honestly: does it beat PDG/AST/GST on those cases? Record the
      real numbers in a new `tests/test_semantic.py`, following
      `tests/test_pdg.py`. If it doesn't help, document that too; don't force a
      good-looking number.
- [ ] Check false positives the way every other layer was checked: run it on
      genuinely different functions and confirm it doesn't over-match.
- [ ] Add a results section to the README in the same table format as
      "Phase 5: PDG layer results", and update the "Future work" section.
