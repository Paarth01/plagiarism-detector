"""
Tests for api/main.py: upload handling, limits and error responses. Each test names the
behaviour that was wrong before.
"""

import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))

import main  # noqa: E402

CODE = b"def add(a, b):\n    total = a + b\n    return total\n"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    return TestClient(main.app, raise_server_exceptions=False)


def _analyze(client, *files):
    return client.post("/analyze", files=[("files", f) for f in files])


def test_public_check_never_writes_to_the_client_filename(client, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    for name in ["../escaped.py", (tmp_path / "absolute.py").as_posix()]:
        assert client.post("/check-public-source", files={"file": (name, CODE)}).status_code == 200
    # both were written: next to the temp dir, and at the absolute path
    assert not (tmp_path / "escaped.py").exists()
    assert not (tmp_path / "absolute.py").exists()


def test_too_many_files_are_refused(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_FILES", 3)
    resp = _analyze(client, *[(f"s{i}.py", CODE) for i in range(4)])
    assert resp.status_code == 413  # any number was analysed: 200 files took minutes
    assert "at most 3 files" in resp.json()["detail"]


@pytest.mark.parametrize("path", ["/analyze", "/check-public-source"])
def test_oversized_source_is_refused(client, monkeypatch, path):
    monkeypatch.setattr(main, "MAX_SOURCE_BYTES", 1000)
    big = b"x = 1\n" * 200  # 1200 bytes
    if path == "/analyze":
        resp = _analyze(client, ("a.py", CODE), ("b.py", big))
    else:
        resp = client.post(path, files={"file": ("big.py", big)})
    assert resp.status_code == 413  # a 6 MB file was accepted


def test_an_oversized_body_is_refused_before_it_is_parsed(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_BODY_BYTES", 500)
    resp = _analyze(client, ("a.py", CODE), ("b.py", b"x = 1\n" * 200))
    assert resp.status_code == 413  # any size was read in full (6 MB was accepted)


def test_a_body_without_content_length_is_refused(client):
    def chunks():
        yield b"--b\r\n"
    resp = client.post("/analyze", content=chunks(), headers={"content-type": "multipart/form-data; boundary=b"})
    assert resp.status_code == 411


def test_a_syntax_error_is_reported_not_scored_clean(client):
    resp = _analyze(client, ("ok.py", CODE), ("broken.py", b"def add(a, b:\n    return a + b\n"))
    assert resp.status_code == 400  # was a report calling the pair CLEAN
    assert "broken.py" in resp.json()["detail"] and "line 1" in resp.json()["detail"]


def test_a_non_utf8_file_is_reported(client):
    resp = _analyze(client, ("ok.py", CODE), ("latin1.py", "s = 'caf\xe9'\n".encode("latin-1")))
    assert resp.status_code == 400  # was 422 with the codec's message
    assert resp.json()["detail"] == "latin1.py is not UTF-8 text."


def test_a_utf8_bom_is_accepted(client):
    resp = _analyze(client, ("ok.py", CODE), ("bom.py", b"\xef\xbb\xbf" + CODE))
    assert resp.status_code == 200


def test_too_deeply_nested_code_is_a_client_error(client):
    deep = ("def f():\n    return " + "1+" * 50000 + "1\n").encode()
    resp = _analyze(client, ("ok.py", CODE), ("deep.py", deep))
    assert resp.status_code == 400  # was 422 'maximum recursion depth exceeded during ast construction'


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def broken(paths):
        raise RuntimeError("secret detail /srv/tmp/abc")
    monkeypatch.setattr(main, "run_batch_analysis", broken)
    resp = _analyze(client, ("a.py", CODE), ("b.py", CODE))
    assert resp.status_code == 500  # was 422 with the exception text
    assert "secret" not in resp.text


def test_health_answers_while_an_analysis_runs(monkeypatch):
    real = main.run_batch_analysis

    def slow(paths):
        time.sleep(2)
        return real(paths)
    monkeypatch.setattr(main, "run_batch_analysis", slow)
    with TestClient(main.app) as client:  # one event loop for both requests
        worker = threading.Thread(target=_analyze, args=(client, ("a.py", CODE), ("b.py", CODE)))
        worker.start()
        time.sleep(0.3)
        start = time.monotonic()
        assert client.get("/health").status_code == 200
        waited = time.monotonic() - start
        worker.join()
    assert waited < 1  # the analysis ran on the event loop, so /health waited for it


def test_reports_still_work(client):
    resp = _analyze(client, ("alice.py", CODE), ("bob.py", CODE.replace(b"total", b"result")))
    assert resp.status_code == 200
    assert "alice" in resp.text and "BLATANT" in resp.text


def test_the_github_link_points_to_the_repository(client):
    assert 'href="https://github.com/Paarth01/plagiarism-detector"' in client.get("/").text
