"""
Style-based "AI-typical code" heuristic scorer.

============================= HONEST SCOPE NOTE =============================
This module is DELIBERATELY NOT a validated classifier. Building one
properly requires a labeled paired dataset (real human code + real
LLM-paraphrased versions of the same code, at meaningful scale) -- e.g.
LPcode (Park et al., 2025; see README.md's References), 4,271 human-written
snippets each paired with paraphrases from four LLMs. This project has no
such dataset.

What IS tested: the feature extraction in core/style_features.py.
Cyclomatic complexity, docstring ratio and snake_case ratio are checked
against known inputs; the other features only for running without error.

What is ILLUSTRATIVE ONLY, not validated: the weights (_WEIGHTS) that
score_file() uses for the ai_likelihood_score field. They were picked by hand to separate 4
samples this project's own author wrote deliberately differently (see
data/style_samples/ -- 2 "human-style" terse samples, 2 "LLM-style"
verbose-docstring samples, written by the same person to illustrate the
DIRECTION of the signal). This proves the pipeline mechanics work
end-to-end. It does NOT prove the weights generalize to real, adversarial,
or borderline cases. Do not present ai_likelihood_score as a calibrated
probability -- it isn't one.
===============================================================================
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
from style_features import extract_style_features, StyleFeatures  # noqa: E402
from ast_utils import read_source  # noqa: E402


# Hand-picked, NOT empirically calibrated -- see module docstring.
# Direction of each weight reflects a real, defensible intuition
# (verbose descriptive naming and universal docstrings are more common in
# LLM output than in typical hand-written student code), but the specific
# magnitudes are illustrative, not fit to real data.
_WEIGHTS = {
    "avg_identifier_length": (0.10, 1.0),   # (weight, "typical human" reference value)
    "docstring_ratio": (0.35, 0.1),
    "identifier_length_entropy": (0.05, 1.0),
}


@dataclass
class StyleReport:
    features: StyleFeatures
    ai_likelihood_score: float   # 0-1, ILLUSTRATIVE ONLY -- see module docstring
    signals: dict                 # per-feature contribution, for transparency


def score_file(path: str) -> StyleReport:
    source = read_source(path)
    features = extract_style_features(source)

    signals = {}
    raw_score = 0.0
    for feature_name, (weight, reference) in _WEIGHTS.items():
        value = getattr(features, feature_name)
        # normalized distance above the "typical human" reference,
        # clipped to [0, 1] per-signal before weighting
        signal = min(1.0, max(0.0, (value - reference) / max(reference, 1e-6)))
        signals[feature_name] = signal
        raw_score += weight * signal

    total_weight = sum(w for w, _ in _WEIGHTS.values())
    normalized_score = raw_score / total_weight if total_weight else 0.0

    return StyleReport(features=features, ai_likelihood_score=normalized_score, signals=signals)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Illustrative style-heuristic scorer. NOT a validated AI-detection tool -- see module docstring."
    )
    parser.add_argument("file")
    args = parser.parse_args()

    report = score_file(args.file)
    print(f"Illustrative AI-likelihood score: {report.ai_likelihood_score:.2f} (uncalibrated, see docstring)")
    print("\nPer-signal contribution:")
    for name, value in report.signals.items():
        print(f"  {name}: {value:.2f}")
