"""
PDG-based file comparison — same overall shape as scoring/ast_score.py
(per-function matching, greedy bipartite pairing) but using PDG graph
similarity instead of AST sequence tiling as the underlying per-function
metric. Unlike ast_score.py, the file score is not size-weighted: it is the
sum of matched similarities divided by the larger function count.

This is meant to be used ALONGSIDE ast_score.py, not as a replacement:
- AST/GST layer: precise, cheap, catches the vast majority of real
  plagiarism (copy-paste, renaming, simple restructuring)
- PDG layer: catches structural equivalence AST/GST under-scores (like
  branch-swap-with-negation), at higher computational cost (O(n^2)
  data-edge construction per function)

A real production pipeline would run AST first and only escalate to PDG
for pairs that scored in the "maybe" zone (e.g. 40-80%) — full escalation
logic is a natural next step, not built here to keep this module focused.
"""

from __future__ import annotations

import ast
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from ast_utils import extract_functions, read_source  # noqa: E402
from pdg import build_pdg, pdg_similarity     # noqa: E402
from normalize import normalize                # noqa: E402


@dataclass
class PDGFunctionMatch:
    func_a: str
    func_b: str
    similarity: float


@dataclass
class PDGComparisonResult:
    file_a: str
    file_b: str
    matches: List[PDGFunctionMatch]
    file_similarity: float


def compare_pdgs(path_a: str, path_b: str) -> PDGComparisonResult:
    src_a, src_b = read_source(path_a), read_source(path_b)
    funcs_a = extract_functions(src_a)
    funcs_b = extract_functions(src_b)

    # extract_functions gives us structural_seq/hash for the AST layer;
    # for PDG we need the raw (un-normalized-to-string) AST nodes, so we
    # re-parse here rather than thread PDG construction through ast_utils
    # and risk coupling the two layers' normalization assumptions together.
    tree_a, tree_b = ast.parse(src_a), ast.parse(src_b)
    nodes_a = {n.name: n for n in ast.walk(tree_a) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    nodes_b = {n.name: n for n in ast.walk(tree_b) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}

    candidates: List[PDGFunctionMatch] = []
    for fa in funcs_a:
        for fb in funcs_b:
            pdg_a = build_pdg(normalize(nodes_a[fa.name]))
            pdg_b = build_pdg(normalize(nodes_b[fb.name]))
            score = pdg_similarity(pdg_a, pdg_b)
            if score > 0:
                candidates.append(PDGFunctionMatch(fa.name, fb.name, score))

    candidates.sort(key=lambda m: m.similarity, reverse=True)
    used_a, used_b = set(), set()
    matches: List[PDGFunctionMatch] = []
    for c in candidates:
        if c.func_a in used_a or c.func_b in used_b:
            continue
        matches.append(c)
        used_a.add(c.func_a)
        used_b.add(c.func_b)

    total = max(len(funcs_a), len(funcs_b))
    file_similarity = sum(m.similarity for m in matches) / total if total else 0.0

    return PDGComparisonResult(path_a, path_b, matches, file_similarity)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="PDG-level structural comparison of two Python files.")
    parser.add_argument("file_a")
    parser.add_argument("file_b")
    args = parser.parse_args()

    result = compare_pdgs(args.file_a, args.file_b)
    print(f"File similarity (PDG, graph-based): {result.file_similarity:.1%}\n")
    for m in result.matches:
        print(f"  {m.func_a}()  <->  {m.func_b}()   {m.similarity:.0%}")
