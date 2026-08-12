"""
Winnowing document fingerprinting (Schleimer, Wilkerson, Aiken 2003) —
the algorithm underlying MOSS.

Pipeline:
    token string -> k-grams -> hash each k-gram -> sliding window of size w
    -> keep the rightmost minimum hash in each window as a fingerprint

This gives every document a small, position-aware fingerprint set that:
  - is robust to small edits (renaming, reformatting — already handled by
    the tokenizer's normalization step)
  - guarantees any shared substring of length >= k + w - 1 produces at
    least one shared fingerprint between two documents
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import List, Set, Tuple


@dataclass(frozen=True)
class Fingerprint:
    hash_value: int
    position: int  # index into the token string where this k-gram starts


def _hash_kgram(kgram: str) -> int:
    """Stable hash for a k-gram. Using SHA-1 truncated to 32 bits, same
    general approach MOSS uses (last N bits of a cryptographic hash)."""
    digest = hashlib.sha1(kgram.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big")


def kgrams(token_str: str, k: int) -> List[Tuple[str, int]]:
    """All overlapping substrings of length k, with their start position."""
    if len(token_str) < k:
        return []
    return [(token_str[i:i + k], i) for i in range(len(token_str) - k + 1)]


def winnow(token_str: str, k: int = 15, w: int = 4) -> Set[Fingerprint]:
    """
    Compute the Winnowing fingerprint set for a token string.

    k: k-gram length. Larger k = fewer false positives but requires longer
       matches to be detected at all. MOSS-style tools typically use k
       roughly in the 15-50 token range depending on language verbosity;
       tune this empirically against your benchmark set.
    w: window size for the sliding-window minimum selection. Larger w means
       fewer fingerprints retained (cheaper storage/comparison) at the cost
       of granularity.
    """
    grams = kgrams(token_str, k)
    if not grams:
        return set()

    hashes = [(_hash_kgram(g), pos) for g, pos in grams]

    fingerprints: Set[Fingerprint] = set()
    if len(hashes) < w:
        # Document shorter than one window — just take the single minimum.
        h, pos = min(hashes, key=lambda x: x[0])
        fingerprints.add(Fingerprint(h, pos))
        return fingerprints

    prev_min_pos = -1
    for i in range(len(hashes) - w + 1):
        window = hashes[i:i + w]
        # Rightmost minimum: on ties, prefer the later position. This is
        # the detail from the original paper that keeps fingerprint
        # density low without losing guarantee coverage.
        min_hash, min_pos = min(window, key=lambda x: (x[0], -x[1]))
        if min_pos != prev_min_pos:
            fingerprints.add(Fingerprint(min_hash, min_pos))
            prev_min_pos = min_pos

    return fingerprints


def jaccard_similarity(fp_a: Set[Fingerprint], fp_b: Set[Fingerprint]) -> float:
    """
    Similarity between two fingerprint sets, by hash value overlap
    (position doesn't need to match — that's what makes this robust to
    reordering at the fingerprint level, though full GST in the AST layer
    handles reordering more rigorously).
    """
    hashes_a = {f.hash_value for f in fp_a}
    hashes_b = {f.hash_value for f in fp_b}
    if not hashes_a or not hashes_b:
        return 0.0
    intersection = len(hashes_a & hashes_b)
    union = len(hashes_a | hashes_b)
    return intersection / union if union else 0.0


if __name__ == "__main__":
    from tokenizer import tokenize_source, token_string

    src_a = "def add(a, b):\n    total = a + b\n    return total\n"
    src_b = "def add(x, y):\n    result = x + y\n    return result\n"

    ts_a = token_string(tokenize_source(src_a))
    ts_b = token_string(tokenize_source(src_b))

    fp_a = winnow(ts_a, k=5, w=3)
    fp_b = winnow(ts_b, k=5, w=3)

    print(f"Fingerprints A: {len(fp_a)}, B: {len(fp_b)}")
    print(f"Jaccard similarity: {jaccard_similarity(fp_a, fp_b):.2%}")
