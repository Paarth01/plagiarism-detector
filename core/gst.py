"""
Greedy String Tiling (Wise, 1996) — the algorithm JPlag, YAP3, and Sherlock
use for token-level comparison. More resistant to statement reordering
than pure fingerprinting, since it explicitly searches for maximal
matching substrings ("tiles") between two token strings.

Algorithm sketch:
    1. Find the longest common substring between A and B that hasn't
       already been covered by a previous tile.
    2. Mark those positions in both strings as "tiled" (covered).
    3. Repeat until no match >= min_match_length remains.
    4. Similarity = (2 * total tiled tokens) / (len(A) + len(B))
       — this is effectively a Dice coefficient over matched regions,
       matching what JPlag reports.

This is O(n^2) per pair in the naive form below, which is fine once
Winnowing (fingerprint.py) has already filtered your pair list down to
plausible candidates — exactly how a real pipeline should chain these.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class Tile:
    start_a: int
    start_b: int
    length: int


def _longest_match(a: str, b: str, covered_a: List[bool], covered_b: List[bool],
                    min_length: int) -> Tile | None:
    """Find the longest substring common to a and b, ignoring already-covered
    positions. Naive O(n*m) scan — fine for the candidate-pair scale this
    runs at after fingerprint pre-filtering."""
    best = Tile(0, 0, 0)

    for i in range(len(a)):
        if covered_a[i]:
            continue
        for j in range(len(b)):
            if covered_b[j]:
                continue
            length = 0
            while (
                i + length < len(a)
                and j + length < len(b)
                and not covered_a[i + length]
                and not covered_b[j + length]
                and a[i + length] == b[j + length]
            ):
                length += 1
            if length > best.length:
                best = Tile(i, j, length)

    return best if best.length >= min_length else None


def greedy_string_tiling(a: str, b: str, min_match_length: int = 3) -> Tuple[List[Tile], float]:
    """
    Returns (tiles, similarity_score) where similarity_score is a Dice
    coefficient in [0, 1], matching JPlag's convention.
    """
    if not a or not b:
        return [], 0.0

    covered_a = [False] * len(a)
    covered_b = [False] * len(b)
    tiles: List[Tile] = []

    while True:
        tile = _longest_match(a, b, covered_a, covered_b, min_match_length)
        if tile is None:
            break
        for k in range(tile.length):
            covered_a[tile.start_a + k] = True
            covered_b[tile.start_b + k] = True
        tiles.append(tile)

    matched_tokens = sum(t.length for t in tiles)
    dice = (2 * matched_tokens) / (len(a) + len(b)) if (len(a) + len(b)) else 0.0
    return tiles, dice


if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from tokenizer import tokenize_source, token_string

    src_a = "def add(a, b):\n    total = a + b\n    return total\n"
    src_b = "def add(x, y):\n    return x + y\n"

    ts_a = token_string(tokenize_source(src_a))
    ts_b = token_string(tokenize_source(src_b))

    tiles, score = greedy_string_tiling(ts_a, ts_b, min_match_length=2)
    print(f"Tiles found: {len(tiles)}")
    print(f"Dice similarity: {score:.2%}")
