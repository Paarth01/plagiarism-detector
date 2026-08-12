import sys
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


def test_union_find_clusters_transitively():
    uf = UnionFind(["a", "b", "c", "d"])
    uf.union("a", "b")
    uf.union("b", "c")
    clusters = uf.clusters()
    assert len(clusters) == 1
    (members,) = clusters.values()
    assert set(members) == {"a", "b", "c"}
    assert "d" not in [m for members in clusters.values() for m in members]
