"""
Fragment extraction for public-source checking (single-file mode).

GOAL: given one uploaded file, pick a handful of lines/snippets worth
searching against GitHub's public code index -- distinctive enough that
an exact match is actually meaningful, not so generic that every Python
file on Earth would match.

Why this matters: GitHub's code search rate limit is 10 requests/minute
even with authentication (confirmed empirically -- see
core/github_search.py's module docstring). We get maybe 3-5 real queries
per file check. Every fragment has to earn its query.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import List

# Lines matching these patterns are too common to be a meaningful signal
# -- searching them would return thousands of unrelated hits.
_BOILERPLATE_PATTERNS = [
    re.compile(r"^\s*(import|from)\s"),
    re.compile(r"^\s*(if __name__|return|pass|break|continue)\s*$"),
    re.compile(r"^\s*#"),
    re.compile(r'^\s*"""'),
    re.compile(r"^\s*$"),
]


@dataclass
class Fragment:
    text: str          # the exact line/snippet to search for
    line_number: int   # 1-indexed source position, for report linking
    reason: str         # why this fragment was picked (for transparency)


def extract_search_fragments(source: str, max_fragments: int = 5) -> List[Fragment]:
    """
    Pick up to `max_fragments` distinctive lines from `source`, ranked by
    a simple, explainable distinctiveness heuristic:
      1. Function signatures with descriptive multi-word names -- often
         unique enough to be a strong search anchor.
      2. Long lines (60+ chars) with real identifiers, not boilerplate.
      3. Lines with unusual string literals (error messages, format
         strings) -- often copy-pasted verbatim if code was copied.

    This is a heuristic, not a guarantee -- a short, common line can
    still coincidentally match unrelated code, and a genuinely unique
    line might get skipped if it's short. It optimizes for "worth one of
    our 3-5 precious queries," not perfect fragment selection.
    """
    # split only where Python does, so lines[lineno - 1] is that line (splitlines() also splits on
    # \f, \x85, U+2028...); \r\n and a bare \r are line breaks too, for callers passing raw text
    lines = source.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    tree = ast.parse(source)

    candidates: List[Fragment] = []

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if len(node.name) >= 8 and "_" in node.name:
                sig_line = lines[node.lineno - 1].strip()
                candidates.append(Fragment(sig_line, node.lineno, "descriptive function signature"))

    for i, line in enumerate(lines, start=1):
        stripped = line.strip()
        if any(p.match(line) for p in _BOILERPLATE_PATTERNS):
            continue
        if len(stripped) >= 60 and re.search(r"[a-zA-Z_]{4,}", stripped):
            candidates.append(Fragment(stripped, i, "long distinctive line"))

    for i, line in enumerate(lines, start=1):
        strings = re.findall(r'["\']([^"\']{15,})["\']', line)
        for s in strings:
            candidates.append(Fragment(line.strip(), i, "unusual string literal"))

    # De-duplicate by exact text, keep first occurrence, cap at max_fragments
    seen = set()
    unique: List[Fragment] = []
    for c in candidates:
        if c.text not in seen:
            seen.add(c.text)
            unique.append(c)
        if len(unique) >= max_fragments:
            break

    return unique


if __name__ == "__main__":
    import sys
    import tokenize
    src = tokenize.open(sys.argv[1]).read() if len(sys.argv) > 1 else '''
def calculate_shipping_cost(weight, distance):
    if weight > 50:
        raise ValueError("Package exceeds maximum weight limit of 50kg")
    base_rate = weight * 0.5 + distance * 0.1
    return round(base_rate, 2)
'''
    for f in extract_search_fragments(src):
        print(f"L{f.line_number} [{f.reason}]: {f.text}")
