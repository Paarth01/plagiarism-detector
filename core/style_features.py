"""
Stylometric feature extraction.

Purpose: extract measurable, deterministic signals about HOW code is
written (naming, formatting, commenting patterns) as opposed to WHAT it
does (which is what core/ast_utils.py, core/pdg.py etc. already compare).

Honest scope: this module extracts real, testable features. It does NOT
ship a validated "this code was written by an LLM" classifier -- doing
that properly needs a labeled paired dataset (human code + LLM-paraphrased
versions of the same code), which this project doesn't have. See
scoring/style_score.py's module docstring for exactly where the line is
between "tested" and "illustrative, uncalibrated" in this feature.
"""

from __future__ import annotations

import ast
import math
import re
from collections import Counter
from dataclasses import dataclass


@dataclass
class StyleFeatures:
    avg_identifier_length: float
    identifier_length_entropy: float   # Shannon entropy of identifier-length distribution
    snake_case_ratio: float            # fraction of identifiers following snake_case
    comment_density: float             # comment lines / total lines
    docstring_ratio: float             # functions with a docstring / total functions
    blank_line_ratio: float
    avg_line_length: float
    line_length_stddev: float
    cyclomatic_complexity: int
    avg_cyclomatic_per_function: float


def extract_style_features(source: str) -> StyleFeatures:
    lines = source.splitlines()
    total_lines = len(lines) or 1

    tree = ast.parse(source)

    identifiers = _collect_identifiers(tree)
    avg_id_len, id_len_entropy = _identifier_length_stats(identifiers)
    snake_ratio = _snake_case_ratio(identifiers)

    comment_lines = sum(1 for l in lines if l.strip().startswith("#"))
    blank_lines = sum(1 for l in lines if not l.strip())
    non_blank_lengths = [len(l) for l in lines if l.strip()]
    avg_len = sum(non_blank_lengths) / len(non_blank_lengths) if non_blank_lengths else 0.0
    len_stddev = _stddev(non_blank_lengths)

    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    docstring_count = sum(1 for f in functions if ast.get_docstring(f))
    docstring_ratio = docstring_count / len(functions) if functions else 0.0

    total_complexity = sum(_cyclomatic_complexity(f) for f in functions)
    avg_complexity = total_complexity / len(functions) if functions else 0.0

    return StyleFeatures(
        avg_identifier_length=avg_id_len,
        identifier_length_entropy=id_len_entropy,
        snake_case_ratio=snake_ratio,
        comment_density=comment_lines / total_lines,
        docstring_ratio=docstring_ratio,
        blank_line_ratio=blank_lines / total_lines,
        avg_line_length=avg_len,
        line_length_stddev=len_stddev,
        cyclomatic_complexity=total_complexity,
        avg_cyclomatic_per_function=avg_complexity,
    )


def _collect_identifiers(tree: ast.AST) -> list:
    names = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Name):
            names.append(n.id)
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            names.append(n.name)
        elif isinstance(n, ast.arg):
            names.append(n.arg)
    return names


def _identifier_length_stats(identifiers: list) -> tuple:
    if not identifiers:
        return 0.0, 0.0
    lengths = [len(i) for i in identifiers]
    avg = sum(lengths) / len(lengths)

    counts = Counter(lengths)
    total = len(lengths)
    entropy = -sum((c / total) * math.log2(c / total) for c in counts.values())
    return avg, entropy


def _snake_case_ratio(identifiers: list) -> float:
    if not identifiers:
        return 0.0
    snake_pattern = re.compile(r"^[a-z_][a-z0-9_]*$")
    matches = sum(1 for i in identifiers if snake_pattern.match(i))
    return matches / len(identifiers)


def _stddev(values: list) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((v - mean) ** 2 for v in values) / len(values)
    return math.sqrt(variance)


def _cyclomatic_complexity(func_node: ast.AST) -> int:
    """Standard McCabe cyclomatic complexity: 1 + number of decision points."""
    complexity = 1
    for n in ast.walk(func_node):
        if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.ExceptHandler)):
            complexity += 1
        elif isinstance(n, ast.BoolOp):
            complexity += len(n.values) - 1
    return complexity


if __name__ == "__main__":
    import sys
    import tokenize
    src = tokenize.open(sys.argv[1]).read() if len(sys.argv) > 1 else '''
def add(a, b):
    """Add two numbers."""
    return a + b
'''
    features = extract_style_features(src)
    for field, value in features.__dict__.items():
        print(f"{field}: {value:.3f}" if isinstance(value, float) else f"{field}: {value}")
