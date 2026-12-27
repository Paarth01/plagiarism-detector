"""
Tests for core/fragment_extraction.py, core/github_search.py, and
scoring/public_source_check.py.

Deliberately scoped: none of these tests make a real GitHub API call.
This project has no GitHub token to test with in its dev sandbox, and a
test suite that silently skips or fakes network calls would be exactly
the kind of "looks tested but isn't" gap this project's own CLAUDE.md
warns against. What IS tested here: fragment selection logic
(deterministic, verifiable) and the not-configured/error paths (which
must degrade honestly, not silently).
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))
sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))

from fragment_extraction import extract_search_fragments
from github_search import search_fragment, is_configured
from public_source_check import check_public_source

FIXTURES = Path(__file__).parent.parent / "data" / "obfuscation_tests"


def test_fragment_extraction_reads_bare_cr_line_breaks():
    src = "# comment\rdef calculate_shipping_cost(x):\r    return x\r"  # Python accepts \r alone
    texts = [f.text for f in extract_search_fragments(src)]  # was an IndexError
    assert "def calculate_shipping_cost(x):" in texts


def test_the_configured_check_reads_a_bom_file(tmp_path, monkeypatch):
    import public_source_check
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-for-testing")
    monkeypatch.setattr(public_source_check, "search_fragments", lambda texts: [])  # no network
    src = "def calculate_shipping_cost(weight, distance):\n    return weight * distance\n"
    (tmp_path / "bom.py").write_bytes(b"\xef\xbb\xbf" + src.encode())
    (tmp_path / "plain.py").write_bytes(src.encode())
    checked = [check_public_source(str(tmp_path / n)).fragments_checked for n in ("bom.py", "plain.py")]
    assert checked[0] == checked[1] and checked[0]


def test_a_token_never_reaches_the_log(monkeypatch, caplog):
    import urllib.request

    def bad_header(*args, **kwargs):  # what urllib raises for a token with a newline in it
        raise ValueError("Invalid header value b'Bearer ghp_secretvalue\\n'")
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secretvalue\n")
    monkeypatch.setattr(urllib.request, "urlopen", bad_header)
    with caplog.at_level("DEBUG"):
        assert search_fragment("some fragment text").error == "Couldn't reach GitHub"
    assert "ghp_secretvalue" not in caplog.text  # logger.exception wrote the message and traceback
    assert "ValueError" in caplog.text


def test_fragment_extraction_skips_boilerplate():
    src = "import os\nfrom pathlib import Path\n\ndef f(): pass\n"
    fragments = extract_search_fragments(src)
    texts = [f.text for f in fragments]
    assert not any(t.startswith("import") or t.startswith("from") for t in texts)


def test_fragment_extraction_picks_descriptive_function_signatures():
    src = "def calculate_shipping_cost(weight, distance):\n    return weight + distance\n"
    fragments = extract_search_fragments(src)
    assert any("calculate_shipping_cost" in f.text for f in fragments)


def test_fragment_extraction_picks_unusual_string_literals():
    src = 'def f(x):\n    raise ValueError("Package exceeds maximum weight limit of 50kg")\n'
    fragments = extract_search_fragments(src)
    assert any("Package exceeds maximum weight limit" in f.text for f in fragments)


def test_fragment_extraction_respects_max_fragments():
    src = "\n".join(f'def very_descriptive_function_name_{i}(a, b, c):\n    return a + b + c' for i in range(20))
    fragments = extract_search_fragments(src, max_fragments=3)
    assert len(fragments) <= 3


def test_fragment_extraction_deduplicates():
    src = "def f():\n    x = 1\n\ndef g():\n    x = 1\n"  # identical short lines, won't pass length filter anyway
    fragments = extract_search_fragments(src)
    texts = [f.text for f in fragments]
    assert len(texts) == len(set(texts))


def test_search_without_token_returns_honest_error_not_empty_result():
    """
    Critical correctness property: with no GITHUB_TOKEN set, the search
    must return an explicit error, NOT an empty match list. An empty
    list would be indistinguishable from 'searched and found nothing' --
    which is a categorically different (and misleading) result from
    'never actually searched.'
    """
    old_token = os.environ.pop("GITHUB_TOKEN", None)
    try:
        result = search_fragment("some fragment text")
        assert result.error is not None
        assert result.matches == []
        assert "not configured" in result.error.lower()
    finally:
        if old_token is not None:
            os.environ["GITHUB_TOKEN"] = old_token


def test_is_configured_reflects_env_var():
    old_token = os.environ.pop("GITHUB_TOKEN", None)
    try:
        assert is_configured() is False
        os.environ["GITHUB_TOKEN"] = "fake-token-for-testing"
        assert is_configured() is True
    finally:
        os.environ.pop("GITHUB_TOKEN", None)
        if old_token is not None:
            os.environ["GITHUB_TOKEN"] = old_token


def test_github_failures_are_reported_without_their_details(monkeypatch):
    import urllib.error
    import urllib.request

    def unreachable(*args, **kwargs):
        raise urllib.error.URLError("proxy internal-host.example:3128 refused")
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-for-testing")
    monkeypatch.setattr(urllib.request, "urlopen", unreachable)
    result = search_fragment("some fragment text")
    assert result.error == "Couldn't reach GitHub"  # was 'Request failed: <urlopen error ...>'
    assert result.matches == []


def test_an_error_body_that_fails_to_arrive_is_still_an_error_result(monkeypatch):
    import http.client
    import urllib.error
    import urllib.request

    class Truncated(urllib.error.HTTPError):
        def read(self, *args):
            raise http.client.IncompleteRead(b"")

    def fails(*args, **kwargs):
        raise Truncated("https://api.github.com", 422, "Unprocessable", {}, None)
    monkeypatch.setenv("GITHUB_TOKEN", "fake-token-for-testing")
    monkeypatch.setattr(urllib.request, "urlopen", fails)
    result = search_fragment("some fragment text")  # raised, and the whole check became a 500
    assert result.error == "GitHub returned an error (HTTP 422)"


def test_searches_are_paced_across_concurrent_checks(monkeypatch):
    import threading
    import time
    import github_search

    calls = []

    def record(text, language):
        calls.append(time.monotonic())
        return github_search.FragmentSearchResult(text, [])
    monkeypatch.setattr(github_search, "search_fragment", record)
    monkeypatch.setattr(github_search, "_last_call", float("-inf"))
    threads = [threading.Thread(target=github_search.search_fragments, args=(["a", "b"],),
                                kwargs={"pause_seconds": 0.3}) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    times = sorted(calls)
    assert len(times) == 4
    assert min(b - a for a, b in zip(times, times[1:])) >= 0.29  # each check paced only itself


def test_check_public_source_degrades_honestly_without_token():
    old_token = os.environ.pop("GITHUB_TOKEN", None)
    try:
        result = check_public_source(str(FIXTURES / "original.py"))
        assert result.configured is False
        assert result.fragments_checked == []
        assert result.total_matches == 0
    finally:
        if old_token is not None:
            os.environ["GITHUB_TOKEN"] = old_token
