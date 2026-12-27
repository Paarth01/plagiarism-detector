"""
AST-based file comparison.

Strategy, cheapest to most expensive:
  1. Exact structural hash match -> instant 100% match for that function
     pair, regardless of where it sits in either file.
  2. For functions that don't hash-match exactly, fall back to Greedy
     String Tiling over their normalized node-type sequences -> catches
     NEAR matches (e.g. one extra statement added, a condition tweaked).
  3. Greedily pair up the highest-scoring (func_a, func_b) matches
     (each function can only be "used" once) to avoid one heavily-copied
     function inflating the score by matching against everything.
  4. File-level score = weighted average of matched-pair scores, weighted
     by function size, so a 3-line helper matching doesn't count as much
     as a 40-line core algorithm matching.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from ast_utils import extract_functions, FunctionUnit  # noqa: E402
from gst import greedy_string_tiling                     # noqa: E402


@dataclass
class FunctionMatch:
    func_a: str
    func_b: str
    similarity: float
    match_type: str  # "EXACT_STRUCTURAL" or "PARTIAL_GST"
    lines_a: tuple = (0, 0)   # (start, end) 1-indexed, inclusive — for report highlighting
    lines_b: tuple = (0, 0)


@dataclass
class ASTComparisonResult:
    file_a: str
    file_b: str
    matches: List[FunctionMatch]
    unmatched_a: List[str]
    unmatched_b: List[str]
    file_similarity: float


def file_functions(path: str) -> List[FunctionUnit]:
    return extract_functions(Path(path).read_text(encoding="utf-8-sig"))


def compare_asts(path_a: str, path_b: str, gst_min_match: int = 5,
                 units: Optional[Dict[str, List[FunctionUnit]]] = None) -> ASTComparisonResult:
    """units maps a path to its file_functions(), so a batch that compares each
    file with every other one extracts and normalises it once, not once per pair."""
    funcs_a = units[path_a] if units else file_functions(path_a)
    funcs_b = units[path_b] if units else file_functions(path_b)

    candidates: List[FunctionMatch] = []
    for fa in funcs_a:
        for fb in funcs_b:
            lines_a, lines_b = (fa.lineno, fa.end_lineno), (fb.lineno, fb.end_lineno)
            if fa.structural_hash == fb.structural_hash:
                candidates.append(FunctionMatch(fa.name, fb.name, 1.0, "EXACT_STRUCTURAL", lines_a, lines_b))
            else:
                _, score = greedy_string_tiling(
                    fa.structural_seq, fb.structural_seq, min_match_length=gst_min_match
                )
                if score > 0:
                    candidates.append(FunctionMatch(fa.name, fb.name, score, "PARTIAL_GST", lines_a, lines_b))

    # Greedy bipartite matching: highest-scoring pairs first, each function
    # used at most once. Not globally optimal (that's the Hungarian
    # algorithm) but simple, fast, and good enough for flagging purposes —
    # note this tradeoff explicitly if you write it up.
    candidates.sort(key=lambda m: m.similarity, reverse=True)
    used_a, used_b = set(), set()
    matches: List[FunctionMatch] = []
    for c in candidates:
        if c.func_a in used_a or c.func_b in used_b:
            continue
        matches.append(c)
        used_a.add(c.func_a)
        used_b.add(c.func_b)

    unmatched_a = [f.name for f in funcs_a if f.name not in used_a]
    unmatched_b = [f.name for f in funcs_b if f.name not in used_b]

    file_similarity = _weighted_file_score(funcs_a, funcs_b, matches)

    return ASTComparisonResult(path_a, path_b, matches, unmatched_a, unmatched_b, file_similarity)


def _weighted_file_score(
    funcs_a: List[FunctionUnit], funcs_b: List[FunctionUnit], matches: List[FunctionMatch]
) -> float:
    if not funcs_a or not funcs_b:
        return 0.0

    size_by_name_a = {f.name: len(f.structural_seq) for f in funcs_a}
    size_by_name_b = {f.name: len(f.structural_seq) for f in funcs_b}

    total_weight = 0.0
    weighted_sum = 0.0
    for m in matches:
        weight = (size_by_name_a[m.func_a] + size_by_name_b[m.func_b]) / 2
        weighted_sum += weight * m.similarity
        total_weight += weight

    # Unmatched functions count as 0% similarity but still contribute their
    # size to the denominator, so a file with lots of unmatched code can't
    # hide behind one strong match.
    for f in funcs_a:
        if f.name not in {m.func_a for m in matches}:
            total_weight += len(f.structural_seq)
    for f in funcs_b:
        if f.name not in {m.func_b for m in matches}:
            total_weight += len(f.structural_seq)

    return weighted_sum / total_weight if total_weight else 0.0


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="AST-level structural comparison of two Python files.")
    parser.add_argument("file_a")
    parser.add_argument("file_b")
    args = parser.parse_args()

    result = compare_asts(args.file_a, args.file_b)
    print(f"File similarity (AST, function-weighted): {result.file_similarity:.1%}\n")
    for m in result.matches:
        print(f"  {m.func_a}()  <->  {m.func_b}()   {m.similarity:.0%}  [{m.match_type}]")
    if result.unmatched_a:
        print(f"  Unmatched in A: {result.unmatched_a}")
    if result.unmatched_b:
        print(f"  Unmatched in B: {result.unmatched_b}")
