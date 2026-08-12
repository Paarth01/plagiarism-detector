# NEXT_STEPS.md

Actionable checklist, in order. Check items off as you go. This is a
todo list, not documentation — see README.md and CLAUDE.md for the "why."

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

## 3. Optional: LLM-style-detection classifier

Not required for the project to be "done" — this adds a different,
complementary capability (flagging AI-generated *style*), not a fix to
the core similarity-matching gap. Only build if you want it.

- [ ] Features: identifier naming entropy, comment density, cyclomatic
      complexity, formatting regularity (see the conversation history /
      README's "What this tool does NOT attempt to solve" section for
      the original design discussion)
- [ ] No network dependency — pure Python + scikit-learn, buildable
      immediately
- [ ] Needs a small labeled dataset (a few dozen human vs. LLM-generated
      solutions to the same problems) to calibrate against — build this
      yourself or synthesize it by prompting an LLM for solutions to
      problems you already have human solutions for
- [ ] Keep the framing honest in any README section you add: this
      detects "does this code's style look AI-generated," not "did this
      code come from the same source as another submission" — a
      genuinely different signal from everything else in this repo

## 4. Nice-to-haves (not required)

- [ ] Add a LICENSE file (MIT is a reasonable default for a portfolio repo)
- [ ] Add a GitHub Actions workflow to run `pytest` on every push (see
      `.github/workflows/tests.yml` if it's already in the repo — check
      before adding a duplicate)
- [ ] Link the live Render URL from your portfolio site
