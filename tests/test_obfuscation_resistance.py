"""
Obfuscation-resistance regression tests.

Each test locks in a specific, previously-measured before/after result so
a future change can't silently regress a fix. Numbers in comments are
from the actual benchmark run documented in README.md — re-run
scoring/ast_score.py manually if these ever need updating.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))

from ast_score import compare_asts

FIXTURES = Path(__file__).parent.parent / "data" / "obfuscation_tests"
ORIGINAL = str(FIXTURES / "original.py")


def test_statement_split_now_caught_at_high_confidence():
    # Before normalization: 84.2% (flat GST) / 0% (naive AST diff exact-hash-only)
    # After normalization:  100% -- copy propagation inlines the split temp var
    result = compare_asts(ORIGINAL, str(FIXTURES / "attack_statement_split.py"))
    assert result.file_similarity >= 0.95


def test_dead_code_injection_now_caught_at_high_confidence():
    # Before normalization: 0% from the token pipeline (no shared fingerprints,
    #   so the pre-filter skipped GST; GST alone gives 72.0%)
    # After normalization:  100% -- dead code elimination strips injected no-ops
    result = compare_asts(ORIGINAL, str(FIXTURES / "attack_dead_code.py"))
    assert result.file_similarity >= 0.95


def test_independent_reorder_now_caught_at_high_confidence():
    # Before normalization: 0% from the token pipeline (no shared fingerprints,
    #   so the pre-filter skipped GST; GST alone gives 60.3%)
    # After normalization:  91.8% -- copy propagation (despite its name, the
    #   fixture reorders no statements; it adds an alias and splits n * n)
    result = compare_asts(ORIGINAL, str(FIXTURES / "attack_reorder.py"))
    assert result.file_similarity >= 0.80


def test_loop_conversion_now_solved_for_the_counting_idiom():
    """
    RESOLVED (previously an open gap).

    The counting while-loop idiom (`i = 0; while i < len(seq): ... seq[i]
    ...; i += 1`) is now detected and rewritten to canonical for-loop
    form before comparison, via core/normalize.py's canonicalize_loops
    pass. This closes the gap for exactly this idiom.
    """
    result = compare_asts(ORIGINAL, str(FIXTURES / "attack_loop_conversion.py"))
    assert result.file_similarity >= 0.95


def test_loop_canonicalization_correctly_abstains_on_non_idiom_while_loops():
    """
    Scope guard: a while-loop that uses its counter for more than pure
    indexing (e.g. returning the index itself) is NOT a disguised
    for-loop over values, and must NOT be rewritten -- doing so would
    silently change what's being compared. This locks in that the
    canonicalizer stays conservative rather than over-generalizing.
    """
    import tempfile
    real_while = """
def find_first_negative(nums):
    i = 0
    while i < len(nums):
        if nums[i] < 0:
            return i
        i = i + 1
    return -1
"""
    equivalent_for = """
def find_first_negative(nums):
    for idx, val in enumerate(nums):
        if val < 0:
            return idx
    return -1
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fa, \
         tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fb:
        fa.write(real_while)
        fb.write(equivalent_for)
        fa.flush()
        fb.flush()
        result = compare_asts(fa.name, fb.name)
        # Should NOT hit the near-100% an incorrect rewrite would produce.
        assert result.file_similarity < 0.60


def test_normalization_does_not_create_false_positives():
    """Genuinely different logic must NOT be inflated by normalization."""
    import tempfile
    a = """
def process(items):
    a = 1
    b = 2
    total = a + b
    for x in items:
        total = total + x
    return total
"""
    b = """
def process(items):
    result = []
    for x in items:
        if x % 2 == 0:
            result.append(x * 2)
    return result
"""
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fa, \
         tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as fb:
        fa.write(a)
        fb.write(b)
        fa.flush()
        fb.flush()
        result = compare_asts(fa.name, fb.name)
        assert result.file_similarity < 0.50
