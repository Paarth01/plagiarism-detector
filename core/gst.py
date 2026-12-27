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

Finding each tile is a longest-common-substring search: a binary search on
the length, each probe hashing the substrings of that length (see
_longest_match). The first version scanned every (i, j) start and extended
each run, O(n*m*L) per tile, which took minutes on a few hundred lines; the
tiles are the same. Where pairs are pre-filtered with Winnowing
(scoring/similarity_score.py), that still pays off, since the work per pair
grows with the square of its size.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Tuple


@dataclass
class Tile:
    start_a: int
    start_b: int
    length: int


def _longest_match(a: str, b: str, min_length: int, max_length: int) -> Tile | None:
    """The longest substring common to a and b, at most max_length long. Ties
    go to the smallest i, then the smallest j: the order of the plain
    O(n*m*L) scan this replaces, so the tiles are the same. a and b have their
    covered positions masked (see greedy_string_tiling).

    A binary search on the length; each probe hashes b's substrings of that
    length (O(n+m) slices done in C). Only the hashes are kept, so memory stays
    O(m); a hash hit is confirmed with find(), which also gives the smallest j."""
    def first_match(length: int) -> Tuple[int, int] | None:
        seen = {hash(b[j:j + length]) for j in range(len(b) - length + 1)}
        for i in range(len(a) - length + 1):
            s = a[i:i + length]
            if hash(s) in seen:
                j = b.find(s)
                if j >= 0:
                    return i, j
        return None

    lo, hi = 0, max_length
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if first_match(mid):
            lo = mid
        else:
            hi = mid - 1

    if lo < min_length:
        return None
    i, j = first_match(lo)
    return Tile(i, j, lo)


def greedy_string_tiling(a: str, b: str, min_match_length: int = 3) -> Tuple[List[Tile], float]:
    """
    Returns (tiles, similarity_score) where similarity_score is a Dice
    coefficient in [0, 1], matching JPlag's convention.
    """
    if min_match_length < 1:
        raise ValueError("min_match_length must be at least 1")  # 0 would tile empty matches forever
    if not a or not b:
        return [], 0.0

    # Covered positions are masked with two characters found in neither string,
    # so they match nothing: the next tile is a plain longest common substring.
    used = set(a) | set(b)
    unused = (chr(c) for c in range(0x10FFFF, -1, -1) if chr(c) not in used)
    gap_a, gap_b = next(unused), next(unused)
    masked_a, masked_b = list(a), list(b)
    tiles: List[Tile] = []
    longest = min(len(a), len(b))

    while True:
        # covering positions never lengthens a run, so each tile is at most as long as the last
        tile = _longest_match("".join(masked_a), "".join(masked_b), min_match_length, longest)
        if tile is None:
            break
        masked_a[tile.start_a:tile.start_a + tile.length] = gap_a * tile.length
        masked_b[tile.start_b:tile.start_b + tile.length] = gap_b * tile.length
        tiles.append(tile)
        longest = tile.length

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
