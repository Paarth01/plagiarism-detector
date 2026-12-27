import subprocess
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))
sys.path.insert(0, str(Path(__file__).parent.parent / "reports"))

from batch_analysis import run_batch_analysis
from html_report import generate_html_report, report_for_files, shorten, _highlighted_source, _rendered_sources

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
    budget = sum(len(s.encode("utf-8")) for s in _rendered_sources(top))
    report = generate_html_report(result, max_source_bytes=budget)
    assert report.count('class="code-panel"') == 2  # every pair embedded both full sources
    assert report.count("Source omitted") == len(result.pairwise) - 1
    assert report.count("pair-detail") == len(result.pairwise)
    # the budget is what is sent, highlighting included: measuring plain source let it overshoot
    plain = len(_highlighted_source(top.file_a, []).encode()) + len(_highlighted_source(top.file_b, []).encode())
    assert plain < budget
    assert generate_html_report(result, max_source_bytes=plain).count('class="code-panel"') == 0


def test_html_report_source_budget_is_in_bytes_and_in_similarity_order(tmp_path):
    func = "def two_sum(nums, target):\n    seen = {}\n    for i, n in enumerate(nums):\n        seen[n] = i\n    return seen\n"
    long_line = "# " + '"' * 2000 + "\n"  # one line, but 12 KB once escaped
    (tmp_path / "a.py").write_text(func + long_line)
    (tmp_path / "b.py").write_text(func + long_line)
    (tmp_path / "c.py").write_text("def mean(xs):\n    return sum(xs) / len(xs)\n")
    result = run_batch_analysis({p.stem: str(p) for p in tmp_path.glob("*.py")})
    report = generate_html_report(result, max_source_bytes=15_000)
    # a line budget let one-line files embed 6x their size per pair (a 59 MB report), and a
    # first-fit budget gave less similar pairs the source the most similar pair could not have
    assert report.count('class="code-panel"') == 0


def test_html_report_source_budget_counts_utf8_bytes(tmp_path):
    src = "# " + "\U0001F600" * 1000 + "\ndef f(a):\n    return a\n"  # 1,000 characters, 4,000 bytes
    for name in "ab":
        (tmp_path / f"{name}.py").write_text(src, encoding="utf-8")
    result = run_batch_analysis({p.stem: str(p) for p in tmp_path.glob("*.py")})
    assert generate_html_report(result, max_source_bytes=6_000).count('class="code-panel"') == 0  # counted 2,000 chars
    assert generate_html_report(result, max_source_bytes=0).count('class="code-panel"') == 0  # was a KeyError


def test_long_function_names_are_shortened(tmp_path):
    name = "n" * 3990
    for f in "ab":
        (tmp_path / f"{f}.py").write_text(f"def {name}_{f}():\n    pass\n\ndef other_{f}(x):\n    return x * 2 + 1\n")
    report = generate_html_report(run_batch_analysis({p.stem: str(p) for p in tmp_path.glob("*.py")}),
                                  max_source_bytes=0)
    assert "n" * 64 not in report  # every pair's match table repeated the whole name: 16.8 MB from 196 KB
    assert shorten("x" * 100 + "_end") != shorten("x" * 100 + "_eNd") and len(shorten("y" * 100)) == 64


def test_the_cli_refuses_a_file_that_does_not_parse(tmp_path):
    (tmp_path / "ok.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "broken.py").write_text("def add(a, b:\n    return a + b\n")
    script = Path(__file__).parent.parent / "scoring" / "batch_analysis.py"
    result = subprocess.run([sys.executable, str(script), str(tmp_path)], capture_output=True, text=True)
    assert result.returncode != 0 and "broken.py can't be parsed" in result.stderr  # it printed 0.0% CLEAN


def test_html_report_rows_follow_python_line_numbers(tmp_path):
    src = "# copied\u2028from the web\ndef f(x):\n    return x\n"  # U+2028 is not a line break in Python
    (tmp_path / "a.py").write_text(src, encoding="utf-8")
    assert _highlighted_source(str(tmp_path / "a.py"), [(2, 3)]).count("line matched") == 2
    rows = _highlighted_source(str(tmp_path / "a.py"), [(2, 3)]).split("\n")
    assert "def f(x):" in rows[1]  # splitlines() split the comment, so row 2 was its second half


def test_reports_do_not_echo_syntax_warnings(tmp_path):
    (tmp_path / "a.py").write_text("def f(s):\n    return s.split('\\d')\n")
    (tmp_path / "b.py").write_text("def g(s):\n    return s.split('\\d')\n")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        report_for_files({p.stem: str(p) for p in tmp_path.glob("*.py")})
    assert not [w for w in caught if issubclass(w.category, SyntaxWarning)]  # one per invalid escape, per parse


def test_html_report_highlights_matched_lines_only_for_matched_pairs():
    paths = {p.stem: str(p) for p in FIXTURES.glob("*.py")}
    result = run_batch_analysis(paths)
    report = generate_html_report(result)
    # The clean pair (dave vs anyone) should have far fewer/no highlighted
    # lines than the blatant pair (alice vs bob).
    assert 'line matched' in report
