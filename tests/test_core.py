import random
import threading
import sys
import time
import tracemalloc
from pathlib import Path


sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))

from tokenizer import tokenize_source, token_string
from fingerprint import winnow, jaccard_similarity
from gst import greedy_string_tiling
from union_find import UnionFind


def test_tokenizer_abstracts_identifiers():
    src_a = "total = a + b"
    src_b = "result = x + y"
    ts_a = token_string(tokenize_source(src_a))
    ts_b = token_string(tokenize_source(src_b))
    # Structurally identical lines should produce identical token strings
    assert ts_a == ts_b


def test_tokenizer_keeps_keywords_distinct():
    src_a = "if x: pass"
    src_b = "while x: pass"
    ts_a = token_string(tokenize_source(src_a))
    ts_b = token_string(tokenize_source(src_b))
    assert ts_a != ts_b


def test_identical_files_have_max_similarity():
    src = "def add(a, b):\n    return a + b\n"
    ts = token_string(tokenize_source(src))
    fp = winnow(ts, k=5, w=3)
    assert jaccard_similarity(fp, fp) == 1.0


def test_unrelated_files_have_low_similarity():
    src_a = "def add(a, b):\n    return a + b\n"
    src_b = "class Stack:\n    def __init__(self):\n        self.items = []\n"
    ts_a = token_string(tokenize_source(src_a))
    ts_b = token_string(tokenize_source(src_b))
    fp_a, fp_b = winnow(ts_a, k=5, w=3), winnow(ts_b, k=5, w=3)
    assert jaccard_similarity(fp_a, fp_b) < 0.3


def test_gst_finds_full_match_on_identical_strings():
    s = "abcdefghij"
    tiles, score = greedy_string_tiling(s, s, min_match_length=2)
    assert score == 1.0


def test_gst_detects_reordered_substrings():
    a = "ABCXYZ"
    b = "XYZABC"
    tiles, score = greedy_string_tiling(a, b, min_match_length=2)
    # Both 3-char blocks should be found even though their order differs —
    # this is exactly what fingerprinting alone can under-detect.
    assert score > 0.9


def _naive_gst(a, b, min_length):
    """The original O(n*m*L)-per-tile scan, kept as the reference for the faster search."""
    ca, cb, tiles = [False] * len(a), [False] * len(b), []
    while a and b:
        best = (0, 0, 0)
        for i in range(len(a)):
            for j in range(len(b)):
                n = 0
                while i + n < len(a) and j + n < len(b) and not ca[i + n] and not cb[j + n] and a[i + n] == b[j + n]:
                    n += 1
                if n > best[2]:
                    best = (i, j, n)
        if best[2] < min_length:
            break
        for k in range(best[2]):
            ca[best[0] + k] = cb[best[1] + k] = True
        tiles.append(best)
    return tiles


def test_gst_tiles_match_the_original_scan():
    rng = random.Random(7)
    for trial in range(1500):
        alphabet = ["ab", "abcd", "\x00\x01\U0010ffffx"][trial % 3]  # incl. the masking characters
        a = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 30)))
        b = a[rng.randint(0, len(a)):] + "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 20)))
        m = rng.randint(1, 5)
        tiles, _ = greedy_string_tiling(a, b, min_match_length=m)
        assert [(t.start_a, t.start_b, t.length) for t in tiles] == _naive_gst(a, b, m), (a, b, m)


def test_gst_is_fast_on_long_inputs():
    rng = random.Random(1)
    a = "".join(rng.choice("abcdefgh") for _ in range(5000))
    b = "".join(rng.choice("abcdefgh") for _ in range(5000))
    start = time.monotonic()
    greedy_string_tiling(a, b, min_match_length=5)
    assert time.monotonic() - start < 30  # the O(n*m*L) scan took minutes on inputs this size


def test_gst_memory_stays_linear():
    rng = random.Random(2)
    # 4-byte characters, like the AST strings; no character in common, so this is one search
    # whose first probe is at length 2000, where the dict of substrings peaked
    a = "".join(rng.choice([chr(0xF0000 + k) for k in range(8)]) for _ in range(4000))
    b = "".join(rng.choice([chr(0xF0100 + k) for k in range(8)]) for _ in range(4000))
    tracemalloc.start()
    try:
        greedy_string_tiling(a, b, min_match_length=5)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert peak < 4_000_000  # keeping every length-2000 substring of b took about 16 MB


def test_gst_rejects_a_min_match_length_below_one():
    outcome = []

    def run():  # on a thread, so the old endless loop fails this test instead of hanging the run
        try:
            greedy_string_tiling("abc", "abc", min_match_length=0)
        except ValueError:
            outcome.append("ValueError")
    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(5)
    assert outcome == ["ValueError"]  # it tiled empty matches forever


def test_union_find_clusters_transitively():
    uf = UnionFind(["a", "b", "c", "d"])
    uf.union("a", "b")
    uf.union("b", "c")
    clusters = uf.clusters()
    assert len(clusters) == 1
    (members,) = clusters.values()
    assert set(members) == {"a", "b", "c"}
    assert "d" not in [m for members in clusters.values() for m in members]
