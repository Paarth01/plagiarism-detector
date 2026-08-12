import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))

from ast_utils import extract_functions, serialize_structure
from ast_score import compare_asts


def test_extract_functions_finds_all_defs():
    src = "def a(): pass\ndef b(): pass\nclass C:\n    def method(self): pass\n"
    funcs = extract_functions(src)
    names = {f.name for f in funcs}
    assert names == {"a", "b", "method"}


def test_structural_hash_ignores_identifier_names():
    src_a = "def add(a, b):\n    return a + b\n"
    src_b = "def sum_vals(x, y):\n    return x + y\n"
    fa = extract_functions(src_a)[0]
    fb = extract_functions(src_b)[0]
    assert fa.structural_hash == fb.structural_hash


def test_structural_hash_differs_for_different_logic():
    src_a = "def f(a, b):\n    return a + b\n"
    src_b = "def f(a, b):\n    return a - b\n"
    fa = extract_functions(src_a)[0]
    fb = extract_functions(src_b)[0]
    # BinOp node type is the same (ast.BinOp) but the operator (ast.Add vs
    # ast.Sub) is a child node, so this SHOULD differ. This test guards
    # against a normalization bug that's too aggressive.
    assert fa.structural_hash != fb.structural_hash


def test_compare_asts_matches_functions_regardless_of_order():
    src_a = "def a():\n    return 1\n\ndef b():\n    return 2\n"
    src_b = "def b():\n    return 2\n\ndef a():\n    return 1\n"
    tmp_a = Path("/tmp/_test_ast_a.py")
    tmp_b = Path("/tmp/_test_ast_b.py")
    tmp_a.write_text(src_a)
    tmp_b.write_text(src_b)

    result = compare_asts(str(tmp_a), str(tmp_b))
    assert result.file_similarity == 1.0
    assert len(result.matches) == 2
    assert all(m.match_type == "EXACT_STRUCTURAL" for m in result.matches)


def test_unmatched_functions_reduce_file_score():
    src_a = "def a():\n    return 1\n"
    src_b = "def a():\n    return 1\n\ndef unrelated():\n    x = compute_something_long_and_different()\n    return x\n"
    tmp_a = Path("/tmp/_test_ast_c.py")
    tmp_b = Path("/tmp/_test_ast_d.py")
    tmp_a.write_text(src_a)
    tmp_b.write_text(src_b)

    result = compare_asts(str(tmp_a), str(tmp_b))
    assert 0.0 < result.file_similarity < 1.0
    assert "unrelated" in result.unmatched_b
