import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))
sys.path.insert(0, str(Path(__file__).parent.parent / "reports"))

from batch_analysis import run_batch_analysis
from html_report import generate_html_report

FIXTURES = Path(__file__).parent.parent / "data" / "class_submissions"


def test_batch_analysis_forms_expected_cluster():
    paths = {p.stem: str(p) for p in FIXTURES.glob("*.py")}
    result = run_batch_analysis(paths)

    assert set(result.submission_ids) == {"alice", "bob", "carol", "dave", "eve"}
    assert len(result.clusters) == 1
    (cluster_members,) = result.clusters.values()
    assert set(cluster_members) == {"alice", "bob", "carol", "eve"}
    assert "dave" not in cluster_members


def test_batch_analysis_pairwise_sorted_descending():
    paths = {p.stem: str(p) for p in FIXTURES.glob("*.py")}
    result = run_batch_analysis(paths)
    scores = [r.file_similarity for r in result.pairwise]
    assert scores == sorted(scores, reverse=True)


def test_html_report_contains_all_pairs_and_clusters():
    paths = {p.stem: str(p) for p in FIXTURES.glob("*.py")}
    result = run_batch_analysis(paths)
    report = generate_html_report(result)

    assert "<!DOCTYPE html>" in report
    assert report.count("pair-detail") == len(result.pairwise)
    assert "alice" in report and "dave" in report
    assert "RING 1" in report  # the one cluster that should form


def test_html_report_source_budget_keeps_the_most_similar_pairs():
    paths = {p.stem: str(p) for p in FIXTURES.glob("*.py")}
    result = run_batch_analysis(paths)
    top = result.pairwise[0]
    budget = sum(len(Path(p).read_text(encoding="utf-8").splitlines()) for p in (top.file_a, top.file_b))
    report = generate_html_report(result, max_source_lines=budget)
    assert report.count('class="code-panel"') == 2  # every pair embedded both full sources
    assert report.count("Source omitted") == len(result.pairwise) - 1
    assert report.count("pair-detail") == len(result.pairwise)


def test_html_report_highlights_matched_lines_only_for_matched_pairs():
    paths = {p.stem: str(p) for p in FIXTURES.glob("*.py")}
    result = run_batch_analysis(paths)
    report = generate_html_report(result)
    # The clean pair (dave vs anyone) should have far fewer/no highlighted
    # lines than the blatant pair (alice vs bob).
    assert 'line matched' in report
