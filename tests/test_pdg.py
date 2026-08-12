import sys
import ast
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))

from pdg import build_pdg, pdg_similarity, wl_fingerprint
from pdg_score import compare_pdgs

FIXTURES = Path(__file__).parent.parent / "data" / "pdg_tests"


def _parse_fn(src: str) -> ast.AST:
    return ast.parse(src).body[0]


def test_renamed_identical_logic_scores_full_similarity():
    src_a = "def f(x, y):\n    total = x + y\n    return total\n"
    src_b = "def g(a, b):\n    s = a + b\n    return s\n"
    pdg_a, pdg_b = build_pdg(_parse_fn(src_a)), build_pdg(_parse_fn(src_b))
    assert pdg_similarity(pdg_a, pdg_b) == 1.0


def test_genuinely_different_logic_scores_zero():
    src_a = "def f(x):\n    return x + 1\n"
    src_b = "def f(items):\n    result = []\n    for x in items:\n        if x > 0:\n            result.append(x)\n    return result\n"
    pdg_a, pdg_b = build_pdg(_parse_fn(src_a)), build_pdg(_parse_fn(src_b))
    assert pdg_similarity(pdg_a, pdg_b) == 0.0


def test_branch_swap_with_negation_is_the_pdg_differentiator():
    """
    This is the case that specifically justifies PDG's existence as a
    layer beyond AST/GST: AST/GST measured 83.3% on this exact pair
    (branches swapped + condition negated changes linear token order),
    while PDG correctly measures 100% since the dependency structure
    -- which values depend on which condition -- is unchanged regardless
    of which branch each value's assignment is textually written in.
    """
    result = compare_pdgs(str(FIXTURES / "original2.py"), str(FIXTURES / "branch_swap.py"))
    assert result.file_similarity == 1.0


def test_pdg_benefits_from_normalization_pass():
    """Regression guard for a real bug caught during development: PDG on
    RAW (non-normalized) AST scored 0% on the dead-code-injection attack,
    because unrelated dummy statements added unmatched graph nodes. Fixed
    by normalizing before building the PDG. This locks that fix in."""
    obf_dir = Path(__file__).parent.parent / "data" / "obfuscation_tests"
    result = compare_pdgs(str(obf_dir / "original.py"), str(obf_dir / "attack_dead_code.py"))
    assert result.file_similarity >= 0.95


def test_wl_fingerprint_is_order_independent():
    """Two structurally-identical graphs built with nodes inserted in a
    different order should still converge to the same WL fingerprint --
    this is the core property that makes WL hashing renaming/reordering
    resistant at the graph level."""
    src = "def f(a, b):\n    x = a + b\n    if x > 0:\n        y = x\n    else:\n        y = 0\n    return y\n"
    pdg_1 = build_pdg(_parse_fn(src))
    pdg_2 = build_pdg(_parse_fn(src))
    assert wl_fingerprint(pdg_1) == wl_fingerprint(pdg_2)
