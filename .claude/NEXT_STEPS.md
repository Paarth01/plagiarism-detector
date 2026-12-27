# NEXT_STEPS.md

Actionable checklist, in order. Check items off as you go. This is a
todo list, not documentation — see the repo's README.md and .claude/CLAUDE.md for the "why."

## 1. Ship what's already built

- [ ] `git init`, `git add .`, `git commit -m "Phases 1-5 complete"`
- [ ] Create a GitHub repo (`gh repo create plagiarism-detector --public`
      or via github.com) and push
- [ ] In Render: New + -> Blueprint -> connect the repo. It reads
      `render.yaml` automatically.
- [ ] **This is the first time the Dockerfile will actually be built** —
      Docker wasn't available in the sandbox this was developed in, so
      the app logic was tested by running the equivalent pip-install +
      python3 commands directly, not via `docker build`. Watch the
      build logs; fix anything Docker-specific that comes up.
- [ ] Once live, smoke-test: `curl https://<your-app>.onrender.com/health`
      and do one real upload through the UI using files from
      `data/class_submissions/` — confirm the cluster result matches
      what's documented in the README (alice/bob/carol/eve as one ring,
      dave excluded).

## 2. Build the CodeBERT semantic layer (the one undone piece)

This needs real internet access to huggingface.co, which you likely have
now (the sandbox this project was built in didn't).

- [ ] `pip install transformers torch`
- [ ] Create `core/semantic.py` — implement the `embed()` function
      already drafted in README.md's "Future work" section
      (`microsoft/codebert-base`, mean-pooled hidden states)
- [ ] Create `scoring/semantic_score.py` — mirror the exact shape of
      `scoring/pdg_score.py` (per-function matching, greedy bipartite
      pairing, size-weighted file score) so it's consistent with the
      rest of the codebase
- [ ] **Before claiming this works**, build 2-3 adversarial test cases
      where two functions are logically equivalent but share almost no
      syntactic structure (e.g. an iterative vs. recursive implementation
      of the same algorithm) — the same way `data/pdg_tests/branch_swap.py`
      was built to specifically stress-test the PDG layer. Put these in
      `data/semantic_tests/`.
- [ ] Benchmark honestly: does it actually beat PDG/AST/GST on those
      cases? Write the real before/after numbers into a new
      `tests/test_semantic.py`, following the pattern in
      `tests/test_pdg.py`. If it doesn't help, that's worth documenting
      too — don't force a good-looking number.
- [ ] Check for false positives the same way every other layer was
      checked: run it against genuinely different functions and confirm
      it doesn't over-match.
- [ ] Update `README.md`'s Phase 5 section with real results, following
      the exact table format already used for the PDG results.

## 3. ~~Optional: LLM-style-detection classifier~~ DONE

Built. See `core/style_features.py`, `scoring/style_score.py`, and the
"Stylometric layer" section in README.md for what's tested vs.
illustrative-only. If you want to take this further (real calibration),
that needs a real labeled dataset — see the honest scope note in
`scoring/style_score.py`'s module docstring for exactly what's missing.

## 4. Nice-to-haves (not required)

- [ ] Add a LICENSE file (MIT is a reasonable default for a portfolio repo)
- [ ] Add a GitHub Actions workflow to run `pytest` on every push (see
      `.github/workflows/tests.yml` if it's already in the repo — check
      before adding a duplicate)
- [ ] Link the live Render URL from your portfolio site
