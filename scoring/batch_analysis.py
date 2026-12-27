"""
Batch analysis across a whole submission set — the actual real-world use
case (a class of N students), not just a single pair demo.

Pipeline:
    1. All-pairs AST comparison (Phase 2 scorer, which already gives us
       per-function attribution for free).
    2. Flag pairs above REVIEW_THRESHOLD.
    3. Union-Find clusters flagged pairs into groups — this is what turns
       "A copied from B" and "B copied from C" into a single visible
       3-way ring, exactly like JPlag's clustering view.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from union_find import UnionFind          # noqa: E402
from ast_utils import read_source        # noqa: E402
from ast_score import compare_asts, file_functions, ASTComparisonResult  # noqa: E402

REVIEW_THRESHOLD = 0.40
BLATANT_THRESHOLD = 0.80


@dataclass
class BatchResult:
    submission_ids: List[str]
    paths: Dict[str, str]
    pairwise: List[ASTComparisonResult]   # sorted, highest similarity first
    clusters: Dict[str, List[str]]        # cluster_root -> list of submission ids


def _verdict(score: float) -> str:
    if score >= BLATANT_THRESHOLD:
        return "BLATANT"
    if score >= REVIEW_THRESHOLD:
        return "NEEDS_REVIEW"
    return "CLEAN"


def run_batch_analysis(submission_paths: Dict[str, str]) -> BatchResult:
    """
    submission_paths: {submission_id: file_path}, e.g.
        {"alice": "submissions/alice/solution.py", "bob": "submissions/bob/solution.py"}
    """
    ids = sorted(submission_paths.keys())
    pairwise: List[ASTComparisonResult] = []
    units = {p: file_functions(p) for p in submission_paths.values()}  # once per file, not per pair

    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            id_a, id_b = ids[i], ids[j]
            result = compare_asts(submission_paths[id_a], submission_paths[id_b], units=units)
            pairwise.append(result)

    pairwise.sort(key=lambda r: r.file_similarity, reverse=True)

    uf = UnionFind(ids)
    for result in pairwise:
        if result.file_similarity >= REVIEW_THRESHOLD:
            id_a = _id_from_path(result.file_a, submission_paths)
            id_b = _id_from_path(result.file_b, submission_paths)
            uf.union(id_a, id_b)

    return BatchResult(
        submission_ids=ids,
        paths=submission_paths,
        pairwise=pairwise,
        clusters=uf.clusters(),
    )


def exit_if_unparseable(paths) -> None:
    """For the CLIs: a file that doesn't parse has no functions, so it would
    score 0% (CLEAN) against everything. Stop and name it instead, as the web
    API does with a 400."""
    for path in paths:
        try:
            ast.parse(read_source(path))
        except (SyntaxError, UnicodeDecodeError, LookupError, ValueError) as e:
            sys.exit(f"{path} can't be parsed: {e}")


def _id_from_path(path: str, submission_paths: Dict[str, str]) -> str:
    for sid, p in submission_paths.items():
        if p == path:
            return sid
    raise KeyError(f"No submission id found for path {path}")


if __name__ == "__main__":
    import argparse
    import glob

    parser = argparse.ArgumentParser(
        description="Batch-compare all .py files directly inside a directory "
                    "(one submission per file, filename stem = submission id)."
    )
    parser.add_argument("directory")
    args = parser.parse_args()

    files = sorted(glob.glob(str(Path(args.directory) / "*.py")))
    paths = {Path(f).stem: f for f in files}
    exit_if_unparseable(files)

    result = run_batch_analysis(paths)

    print(f"Submissions: {len(result.submission_ids)}")
    print(f"\n{'Pair':<40} {'Similarity':>10} {'Verdict':>14}")
    print("-" * 66)
    for r in result.pairwise:
        id_a = _id_from_path(r.file_a, paths)
        id_b = _id_from_path(r.file_b, paths)
        print(f"{id_a + ' vs ' + id_b:<40} {r.file_similarity:>9.1%} {_verdict(r.file_similarity):>14}")

    if result.clusters:
        print("\nClusters (plagiarism rings):")
        for root, members in result.clusters.items():
            print(f"  {members}")
    else:
        print("\nNo clusters formed (no pair crossed the review threshold).")
