"""
Tests for core/style_features.py and scoring/style_score.py.

Deliberately scoped: these tests check that features are computed
CORRECTLY from known input (deterministic, verifiable) and that the
scoring pipeline runs end-to-end without error. They do NOT test
"classification accuracy" -- there is no validated ground truth to test
against (see scoring/style_score.py's module docstring). A test asserting
"this correctly identifies AI-generated code" would be testing against
this project's own illustrative samples, which is circular and would
create false confidence in an uncalibrated heuristic.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))

from style_features import extract_style_features, _cyclomatic_complexity, _snake_case_ratio
from style_score import score_file
import ast

FIXTURES = Path(__file__).parent.parent / "data" / "style_samples"


def test_cyclomatic_complexity_counts_decision_points_correctly():
    src = """
def f(x):
    if x > 0:
        return 1
    elif x < 0:
        return -1
    else:
        return 0
"""
    func = ast.parse(src).body[0]
    # base 1 + if + elif(as nested if) = 3 decision-relevant nodes -> complexity 3
    assert _cyclomatic_complexity(func) == 3


def test_cyclomatic_complexity_of_straight_line_code_is_one():
    src = "def f(x):\n    y = x + 1\n    return y\n"
    func = ast.parse(src).body[0]
    assert _cyclomatic_complexity(func) == 1


def test_snake_case_ratio_detects_mixed_conventions():
    assert _snake_case_ratio(["snake_case_name", "another_one"]) == 1.0
    assert _snake_case_ratio(["camelCaseName", "PascalCase"]) == 0.0
    assert _snake_case_ratio(["snake_case", "camelCase"]) == 0.5


def test_docstring_ratio_counts_correctly():
    src = '''
def with_doc():
    """Has a docstring."""
    pass

def without_doc():
    pass
'''
    features = extract_style_features(src)
    assert features.docstring_ratio == 0.5


def test_feature_extraction_runs_on_all_illustrative_samples_without_error():
    """Mechanics test: confirms the pipeline doesn't crash on real files,
    not a claim about what the numbers mean."""
    for f in FIXTURES.glob("*.py"):
        features = extract_style_features(f.read_text())
        assert features.avg_identifier_length >= 0
        assert 0.0 <= features.docstring_ratio <= 1.0
        assert 0.0 <= features.snake_case_ratio <= 1.0


def test_scoring_pipeline_runs_end_to_end():
    """Confirms score_file() runs without error and returns a value in
    the expected [0, 1] range -- a mechanics test, not an accuracy claim."""
    for f in FIXTURES.glob("*.py"):
        report = score_file(str(f))
        assert 0.0 <= report.ai_likelihood_score <= 1.0
        assert set(report.signals.keys()) == {"avg_identifier_length", "docstring_ratio", "identifier_length_entropy"}


def test_illustrative_samples_show_the_intended_direction():
    """
    IMPORTANT SCOPE NOTE: this test checks that the 4 samples in
    data/style_samples/ -- which were WRITTEN BY THIS PROJECT'S OWN
    AUTHOR to illustrate a directional intuition (verbose docstring-heavy
    style vs terse undocumented style) -- score in the direction they
    were designed to. This is a test of the PIPELINE MECHANICS
    (does changing these specific features move the score the way the
    weights say it should), NOT a validated claim that the heuristic
    would correctly classify real, unlabeled, adversarial code. Treat
    this the same as a unit test for the arithmetic, not a benchmark.
    """
    human_scores = [score_file(str(FIXTURES / f"human_style_{i}.py")).ai_likelihood_score for i in (1, 2)]
    llm_scores = [score_file(str(FIXTURES / f"llm_style_{i}.py")).ai_likelihood_score for i in (1, 2)]
    assert max(human_scores) < min(llm_scores)
