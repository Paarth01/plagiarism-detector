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


def test_a_long_flat_copy_chain_falls_back_to_the_raw_function():
    body = "".join(f"    x{k} = x{k - 1} + 1\n" for k in range(1, 260))
    funcs = extract_functions(f"def f(x0):\n{body}    return x259\n")
    # copy propagation folds the chain into one 260-deep expression: RecursionError, which the
    # API reported as 'too deeply nested' for a function with one level of indentation
    assert len(funcs) == 1 and funcs[0].structural_seq


def test_a_batch_extracts_each_file_once(tmp_path, monkeypatch):
    import ast_score
    from batch_analysis import run_batch_analysis
    calls = []
    real = ast_score.extract_functions
    monkeypatch.setattr(ast_score, "extract_functions", lambda src: calls.append(src) or real(src))
    for name in "abcde":
        (tmp_path / f"{name}.py").write_text(f"def {name}():\n    return 1\n")
    run_batch_analysis({p.stem: str(p) for p in tmp_path.glob("*.py")})
    assert len(calls) == 5  # was twice per pair: 20, and normalising dominates the cost


def test_a_bom_does_not_make_a_file_unparseable(tmp_path):
    src = "def add(a, b):\n    total = a + b\n    return total\n"
    (tmp_path / "a.py").write_text(src, encoding="utf-8")
    (tmp_path / "b.py").write_text(src, encoding="utf-8-sig")  # Notepad's "UTF-8 with BOM"
    assert compare_asts(str(tmp_path / "a.py"), str(tmp_path / "b.py")).file_similarity == 1.0  # was 0.0


SAMPLE = "def add(a, b):\n    total = a + b  # caf\u00e9\n    return total\n"
ENCODED = {  # the same file, saved four ways; coding lines of equal length keep style features equal
    "plain.py": ("# -*- coding: utf-8 -*-\n" + SAMPLE).encode("utf-8"),
    "bom.py": b"\xef\xbb\xbf" + ("# -*- coding: utf-8 -*-\n" + SAMPLE).encode("utf-8"),
    "cookie.py": ("# -*- coding: cp437 -*-\n" + SAMPLE).encode("cp437"),
    "crlf.py": ("# -*- coding: utf-8 -*-\n" + SAMPLE).replace("\n", "\r\n").encode("utf-8"),
}


def test_every_reader_decodes_files_as_python_does(tmp_path):
    from pdg_score import compare_pdgs
    from similarity_score import compare_files
    from style_score import score_file
    for name, data in ENCODED.items():
        (tmp_path / name).write_bytes(data)
    plain = str(tmp_path / "plain.py")
    for name in ENCODED:
        other = str(tmp_path / name)
        # utf-8-sig refused the cp437 file's 0x82, and a locale default misread the BOM
        assert compare_asts(plain, other).file_similarity == 1.0, name
        assert compare_pdgs(plain, other).file_similarity == 1.0, name
        assert compare_files(plain, other).gst_similarity == 1.0, name
        assert score_file(other).features == score_file(plain).features, name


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
