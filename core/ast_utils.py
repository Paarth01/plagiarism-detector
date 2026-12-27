"""
AST-based structural comparison.

Why this layer exists (beyond Phase 1's token stream):

Phase 1 treats a whole file as ONE flat token string. That has a real
blind spot: if a student reorders entire function definitions, or copies
one function into a different position in the file, the flat string
shifts and Greedy String Tiling has to work much harder to find the
match (it still can, since GST handles reordering within a fixed
string reasonably well, but whole-function moves stress it more than
they should).

The AST layer instead extracts each function/class as its own subtree,
normalizes it (strip names, keep structure), and compares function-to-
function across files. This means:
  - Function order in the file becomes irrelevant entirely.
  - You get PER-FUNCTION similarity scores, not just one file-level
    number — much closer to what JPlag's match highlighting shows.
  - Exact structural clones (copy-pasted function, renamed) hash
    identically and are caught in O(1) via subtree_hash, without
    even needing GST.
"""

from __future__ import annotations

import ast
import hashlib
import sys
import tokenize
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent))
from normalize import normalize  # noqa: E402


def read_source(path) -> str:
    """A Python file's text, decoded as Python decodes it (a PEP 263 coding
    line or a BOM, else UTF-8), with \\r\\n and \\r read as \\n."""
    with tokenize.open(path) as f:
        return f.read()


@dataclass
class FunctionUnit:
    """A single function/method extracted from a file, ready for comparison."""
    name: str            # original name, kept only for reporting to the user
    lineno: int
    end_lineno: int
    node: ast.AST
    structural_seq: str = field(default="", repr=False)  # normalized node-type string
    structural_hash: str = field(default="", repr=False)  # hash of the above


def extract_functions(source: str) -> List[FunctionUnit]:
    """Parse source and return every top-level and nested function/method
    as an independent unit, so plagiarism at the function level is
    detectable regardless of where in the file it ended up, or whether
    it's a free function vs. a method."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []

    units: List[FunctionUnit] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", node.lineno)
            try:
                normalized_node = normalize(node)  # each pass copies, so node is untouched on failure
            except RecursionError:
                # e.g. copy propagation folding a long x1 = x0 + 1 chain into one deep expression
                normalized_node = node
            unit = FunctionUnit(name=node.name, lineno=node.lineno, end_lineno=end_line, node=node)
            unit.structural_seq = serialize_structure(normalized_node)
            unit.structural_hash = _hash_string(unit.structural_seq)
            units.append(unit)
    return units


def serialize_structure(node: ast.AST) -> str:
    """
    Preorder traversal of an AST subtree, emitting one character per node
    based ONLY on its type (ast.If, ast.For, ast.Name, ...) — never its
    value or the identifier it holds. This is what makes two functions
    with completely different variable names but identical control flow
    serialize to the exact same string.

    We deliberately do NOT include ast.Load/Store/Del context nodes or
    docstring Expr/Constant nodes in a way that would leak literal text,
    keeping the alphabet small and meaningful.
    """
    chars: List[str] = []

    def visit(n: ast.AST):
        type_name = type(n).__name__
        chars.append(_char_for_type(type_name))
        for child in ast.iter_child_nodes(n):
            visit(child)

    visit(node)
    return "".join(chars)


def _char_for_type(type_name: str) -> str:
    """Stable hash of an AST node type name into a private-use Unicode
    character — same rationale as the token layer's char mapping.

    DISCLOSED HEURISTIC: ast.For and ast.While are deliberately mapped to
    the SAME character here, under a shared "ITER_STMT" label. This is a
    genuine limitation, not a solved problem — a for-loop and a
    hand-rolled while-loop over an index variable are only sometimes
    equivalent, and this normalization cannot tell the difference between
    "this while-loop is really a for-loop in disguise" and "this
    while-loop is doing something a for-loop fundamentally can't express"
    (e.g. an early-exit search with a non-trivial condition). Unifying
    the node type is a coarse signal that helps GST find a partial match
    across loop-type obfuscation without claiming full semantic
    equivalence — real resolution of this needs dataflow/PDG-level
    analysis (Phase 5), which is exactly the gap the research this
    project cites identifies as still open.
    """
    if type_name in ("For", "While"):
        type_name = "ITER_STMT"

    digest = hashlib.md5(type_name.encode("utf-8")).digest()
    offset = int.from_bytes(digest[:2], "big") % 0xE000
    return chr(0xE000 + offset)


def _hash_string(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


if __name__ == "__main__":
    src_a = """
def add(a, b):
    total = a + b
    return total

def multiply(x, y):
    return x * y
"""
    src_b = """
def multiply(m, n):
    return m * n

def add(p, q):
    result = p + q
    return result
"""
    funcs_a = extract_functions(src_a)
    funcs_b = extract_functions(src_b)

    print("File A functions:", [(f.name, f.structural_hash) for f in funcs_a])
    print("File B functions:", [(f.name, f.structural_hash) for f in funcs_b])

    hashes_a = {f.structural_hash for f in funcs_a}
    hashes_b = {f.structural_hash for f in funcs_b}
    print("Exact structural clones found:", hashes_a & hashes_b)
