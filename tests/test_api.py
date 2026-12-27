"""
Tests for api/main.py: upload handling, limits and error responses. Each test names the
behaviour that was wrong before.
"""

import multiprocessing
import os
import subprocess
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
    # both were written: next to the request's temp dir, and at the absolute path
    assert list((tmp_path / "tmp").iterdir()) == []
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


def test_transfer_encoding_is_refused_even_with_a_content_length(client):
    # h11 frames such a body by Transfer-Encoding, so the declared length can't be trusted
    resp = client.post("/analyze", content=b"x", headers={"transfer-encoding": "chunked", "content-length": "1"})
    assert resp.status_code == 411


def test_an_absurd_content_length_is_413_not_500(client):
    resp = client.post("/analyze", content=b"x", headers={"content-length": "0" * 5000 + "1"})
    assert resp.status_code == 413  # int() of over 4,300 digits raised ValueError: 500


def test_a_function_over_the_node_limit_is_refused(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_FUNCTION_NODES", 10)
    resp = _analyze(client, ("a.py", CODE), ("b.py", CODE))
    assert resp.status_code == 413  # cost grows with function size, not bytes
    assert "a.py: add() is too large" in resp.json()["detail"]


def test_too_much_code_in_total_is_refused(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_TOTAL_NODES", 100)
    tiny = b"".join(b"def f%d(): pass\n" % i for i in range(4))  # 4 functions, charged 30 nodes each
    resp = _analyze(client, ("a.py", tiny), ("b.py", CODE))
    assert resp.status_code == 413  # 2 files of 2,171 one-line functions peaked at 1.35 GB
    assert "Too much code" in resp.json()["detail"]


@pytest.mark.parametrize("path, slot", [("/analyze", "_analysis_slot"), ("/check-public-source", "_public_check_slot")])
def test_a_second_concurrent_request_is_told_to_retry(client, path, slot):
    files = [("files", ("a.py", CODE)), ("files", ("b.py", CODE))] if path == "/analyze" else {"file": ("a.py", CODE)}
    getattr(main, slot).acquire()  # another request is running
    try:
        resp = client.post(path, files=files)
    finally:
        getattr(main, slot).release()
    assert resp.status_code == 503 and resp.headers["retry-after"] == "30"  # all ran at once: memory added up
    assert client.post(path, files=files).status_code == 200


def test_a_syntax_error_is_reported_not_scored_clean(client):
    resp = _analyze(client, ("ok.py", CODE), ("broken.py", b"def add(a, b:\n    return a + b\n"))
    assert resp.status_code == 400  # was a report calling the pair CLEAN
    assert "broken.py" in resp.json()["detail"] and "line 1" in resp.json()["detail"]


def test_a_non_utf8_file_is_reported(client):
    resp = _analyze(client, ("ok.py", CODE), ("latin1.py", "s = 'caf\xe9'\n".encode("latin-1")))
    assert resp.status_code == 400  # was 422 with the codec's message
    assert resp.json()["detail"] == "latin1.py can't be parsed (invalid or missing encoding declaration)."
    later = CODE + "s = 'caf\xe9'\n".encode("latin-1")  # past the lines a coding declaration may be on
    resp = _analyze(client, ("ok.py", CODE), ("latin1.py", later))
    assert resp.status_code == 400
    assert resp.json()["detail"] == "latin1.py can't be decoded; save it as UTF-8."


def test_a_coding_declaration_is_honoured(client):
    latin1 = "# -*- coding: latin-1 -*-\n".encode() + CODE.replace(b"total", "caf\xe9".encode("latin-1"))
    resp = _analyze(client, ("ok.py", CODE), ("latin1.py", latin1))
    assert resp.status_code == 200 and "BLATANT" in resp.text  # Python accepts it, so should we


def test_a_utf8_bom_is_accepted(client):
    resp = _analyze(client, ("ok.py", CODE), ("bom.py", b"\xef\xbb\xbf" + CODE))
    assert resp.status_code == 200
    assert "BLATANT" in resp.text  # the BOM made the file unparseable, so it scored 0%


def test_a_null_byte_error_has_no_line_none(client):
    resp = _analyze(client, ("ok.py", CODE), ("nul.py", b"x = 1\x00\n"))
    assert resp.status_code == 400 and "None" not in resp.json()["detail"]


def test_crlf_sources_show_one_row_per_line(client):
    crlf = CODE.replace(b"\n", b"\r\n")
    resp = _analyze(client, ("a.py", crlf), ("b.py", crlf))
    assert resp.text.count('<span class="ln">') == 6  # 3 lines each; on Windows CRLF became 6 rows each


def test_too_deeply_nested_code_is_a_client_error(client):
    deep = ("def f():\n    return " + "1+" * 50000 + "1\n").encode()
    resp = _analyze(client, ("ok.py", CODE), ("deep.py", deep))
    assert resp.status_code == 400  # was 422 'maximum recursion depth exceeded during ast construction'


def test_unexpected_errors_do_not_leak_details(client, monkeypatch):
    def broken(fn, *args):
        raise RuntimeError("secret detail /srv/tmp/abc")
    monkeypatch.setattr(main, "_run_isolated", broken)
    resp = _analyze(client, ("a.py", CODE), ("b.py", CODE))
    assert resp.status_code == 500  # was 422 with the exception text
    assert "secret" not in resp.text


def _tail_use_function(n=320):
    """About 1,900 AST nodes, but slow to normalise: every assignment is used once, at the end."""
    body = "".join(f"    a{k} = 0\n" for k in range(n))
    return f"def f(a):\n{body}    return ({', '.join(f'a{k}' for k in range(n))},)\n"


def test_a_slow_analysis_is_stopped_at_the_timeout(client, monkeypatch):
    monkeypatch.setattr(main, "ANALYSIS_TIMEOUT", 3)
    slow = "\n".join(_tail_use_function().replace("def f", f"def f{i}") for i in range(3)).encode()
    start = time.monotonic()
    resp = _analyze(client, ("a.py", slow), ("b.py", CODE))
    assert resp.status_code == 413 and "longer than 3 s" in resp.json()["detail"]
    assert time.monotonic() - start < 10  # inputs within every limit ran for minutes
    assert multiprocessing.active_children() == []  # and the child was stopped, not left running


def test_long_file_names_are_shortened_in_the_report(client):
    resp = _analyze(client, ("x" * 300 + "_anderson.py", CODE), ("x" * 300 + "_andrews.py", CODE))
    assert resp.status_code == 200
    assert "x" * 64 not in resp.text  # each name appeared about 4 times per pair: 4,000-character names gave 226 MB
    assert "_anderson" in resp.text and "_andrews" in resp.text  # cutting only the tail made them a and a_1


def test_the_public_check_has_no_node_limits(client, monkeypatch):
    monkeypatch.setattr(main, "MAX_FUNCTION_NODES", 10)
    assert client.post("/check-public-source", files={"file": ("a.py", CODE)}).status_code == 200  # was 413


def test_a_coding_line_naming_a_non_text_codec_is_a_400(client):
    resp = _analyze(client, ("ok.py", CODE), ("rot.py", b"# -*- coding: rot13 -*-\n" + CODE))
    assert resp.status_code == 400  # LookupError: 500
    assert resp.json()["detail"] == "rot.py can't be decoded; save it as UTF-8."


def _exit_at_once(*args):
    os._exit(3)  # a crash: no answer, no exception


def test_a_crashed_analysis_is_reported_at_once(client, monkeypatch):
    monkeypatch.setattr(main, "ANALYSIS_TIMEOUT", 30)
    monkeypatch.setattr(main, "report_for_files", _exit_at_once)
    start = time.monotonic()
    resp = _analyze(client, ("a.py", CODE), ("b.py", CODE))
    assert resp.status_code == 500  # was a 413 'took longer than' after the whole timeout
    assert time.monotonic() - start < 15


def _heartbeat(path):
    while True:
        with open(path, "a") as f:
            f.write(".")
        time.sleep(0.1)


def test_the_analysis_process_exits_with_the_server(tmp_path):
    beats = tmp_path / "beats"
    server = subprocess.Popen([sys.executable, "-c", (
        "import sys; sys.path[:0] = sys.argv[1:3]; import isolated, test_api; "
        "isolated.run_isolated(600, test_api._heartbeat, sys.argv[3])"),
        str(Path(main.__file__).parent), str(Path(__file__).parent), str(beats)])
    try:
        deadline = time.monotonic() + 60
        while not beats.exists() and time.monotonic() < deadline:
            time.sleep(0.2)
        assert beats.exists()
    finally:
        server.kill()  # a hard kill: nothing in the server gets to stop its child
    time.sleep(2)
    size = beats.stat().st_size
    time.sleep(1.5)
    assert beats.stat().st_size == size  # the orphaned child kept running for its whole analysis


def test_an_out_of_range_timeout_is_refused_at_startup():
    result = subprocess.run(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(Path(main.__file__).parent)!r}); import main"],
        env={**os.environ, "WINNOW_ANALYSIS_TIMEOUT": "inf"}, capture_output=True, text=True)
    assert result.returncode != 0 and "WINNOW_ANALYSIS_TIMEOUT" in result.stderr  # 'inf' made every analysis a 500


def test_health_answers_while_an_analysis_runs(monkeypatch):
    def slow(timeout, fn, *args):
        time.sleep(2)
        return fn(*args)
    monkeypatch.setattr(main, "_run_isolated", slow)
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


def test_the_upload_page_shows_file_names_as_text(client):
    page = client.get("/").text
    assert "li.textContent = f.name" in page
    assert "${f.name}</li>" not in page  # a file named <img src=x onerror=...>.py ran script
