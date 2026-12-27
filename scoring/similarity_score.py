"""
Combines the fingerprinting pre-filter (cheap, O(n)) with Greedy String
Tiling refinement (precise, O(n*m) but only run on likely candidates) —
this two-stage design is what makes the pipeline scale to a whole class's
worth of submissions instead of just a single pair demo.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from tokenizer import tokenize_source, token_string  # noqa: E402
from fingerprint import winnow, jaccard_similarity   # noqa: E402
from gst import greedy_string_tiling                  # noqa: E402
from ast_utils import read_source                     # noqa: E402


# Thresholds roughly mirroring JPlag's published convention (0-5% = clean,
# ~40%+ = warrants manual review, ~100% = blatant). Tune against your own
# benchmark set once you have real submission data.
PREFILTER_THRESHOLD = 0.15   # below this, don't bother running GST at all
REVIEW_THRESHOLD = 0.40
BLATANT_THRESHOLD = 0.80


@dataclass
class ComparisonResult:
    file_a: str
    file_b: str
    fingerprint_similarity: float   # fast pre-filter score
    gst_similarity: float           # precise score (0.0 if pre-filtered out)
    verdict: str


def compare_files(path_a: str, path_b: str, k: int = 15, w: int = 4) -> ComparisonResult:
    src_a, src_b = read_source(path_a), read_source(path_b)

    ts_a = token_string(tokenize_source(src_a))
    ts_b = token_string(tokenize_source(src_b))

    fp_a, fp_b = winnow(ts_a, k=k, w=w), winnow(ts_b, k=k, w=w)
    fp_sim = jaccard_similarity(fp_a, fp_b)

    gst_sim = 0.0
    if fp_sim >= PREFILTER_THRESHOLD:
        _, gst_sim = greedy_string_tiling(ts_a, ts_b, min_match_length=5)

    verdict = _verdict(gst_sim if fp_sim >= PREFILTER_THRESHOLD else fp_sim)
    return ComparisonResult(path_a, path_b, fp_sim, gst_sim, verdict)


def _verdict(score: float) -> str:
    if score >= BLATANT_THRESHOLD:
        return "BLATANT"
    if score >= REVIEW_THRESHOLD:
        return "NEEDS_REVIEW"
    return "CLEAN"


def compare_batch(paths: List[str]) -> List[ComparisonResult]:
    """All-pairs comparison across a submission set. This is the O(n^2)
    pair count the fingerprint pre-filter exists to make tractable —
    benchmark this against a naive 'GST every pair' approach for your
    README's headline speed comparison."""
    results = []
    for i in range(len(paths)):
        for j in range(i + 1, len(paths)):
            results.append(compare_files(paths[i], paths[j]))
    return sorted(results, key=lambda r: r.gst_similarity, reverse=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Compare two Python source files for similarity.")
    parser.add_argument("file_a")
    parser.add_argument("file_b")
    args = parser.parse_args()

    result = compare_files(args.file_a, args.file_b)
    print(f"Fingerprint similarity: {result.fingerprint_similarity:.1%}")
    print(f"GST similarity:         {result.gst_similarity:.1%}")
    print(f"Verdict:                {result.verdict}")
