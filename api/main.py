"""
FastAPI service — the deployable front door to the whole pipeline.

Routes:
    GET  /            upload form (full web UI)
    POST /analyze      accepts 2+ .py files, runs the function-level AST
                        comparison (with normalization) on every pair plus
                        Union-Find clustering, and returns the same HTML
                        report reports/html_report.py generates locally
    POST /check-public-source  checks one .py file against GitHub code search
    GET  /health        for Render's health check
"""

from __future__ import annotations

import ast
import importlib.util
import logging
import multiprocessing
import os
import sys
import tempfile
import threading
import warnings
from contextlib import contextmanager
from pathlib import Path
from typing import List, Tuple

from fastapi import FastAPI, File, UploadFile, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "scoring"))
sys.path.insert(0, str(ROOT / "reports"))
sys.path.insert(0, str(ROOT / "api"))

from html_report import report_for_files, shorten  # noqa: E402
from design_tokens import page_shell            # noqa: E402
from public_source_check import check_public_source  # noqa: E402
from isolated import run_isolated as _run_isolated  # noqa: E402

app = FastAPI(title="Winnow — Code Similarity Detector", version="2.0.0")
logger = logging.getLogger("winnow")
# Uploads are parsed here; an invalid escape like '\d' warns on every parse and would flood the log.
warnings.filterwarnings("ignore", category=SyntaxWarning)

# What one request may cost; raise these with the environment variables. Analysis time grows
# with the square of the code uploaded (GST runs on every pair of functions across every pair of
# files) and some inputs are far slower than others, so the analysis runs in a child process
# that is stopped after ANALYSIS_TIMEOUT seconds. The other limits refuse what is clearly too
# big up front, with a message saying which limit, and bound memory.
ANALYSIS_TIMEOUT = float(os.environ.get("WINNOW_ANALYSIS_TIMEOUT", 60))
if not 0 < ANALYSIS_TIMEOUT <= 24 * 3600:  # 'inf' overflowed the wait and made every analysis a 500
    raise ValueError("WINNOW_ANALYSIS_TIMEOUT must be more than 0 and at most 86400 seconds")
MAX_FILES = int(os.environ.get("WINNOW_MAX_FILES", 50))
MAX_SOURCE_BYTES = int(os.environ.get("WINNOW_MAX_SOURCE_KB", 200)) * 1024  # all files together
MAX_FUNCTION_NODES = int(os.environ.get("WINNOW_MAX_FUNCTION_NODES", 2000))  # one function
MAX_TOTAL_NODES = int(os.environ.get("WINNOW_MAX_NODES", 30000))  # all functions together
MIN_FUNCTION_CHARGE = 30  # nodes charged per function, so thousands of tiny ones count too
MAX_BODY_BYTES = MAX_SOURCE_BYTES + 64 * 1024  # room for the multipart headers
MAX_REPORT_SOURCE_BYTES = 5 * 1024 * 1024  # rendered source embedded in a report

# One analysis and one public check at a time: the GIL gives no throughput past one, memory would
# add up, and the public check's pauses would otherwise hold threadpool workers.
_analysis_slot = threading.BoundedSemaphore(1)
_public_check_slot = threading.BoundedSemaphore(1)


@contextmanager
def _one_at_a_time(slot: threading.BoundedSemaphore, what: str):
    if not slot.acquire(blocking=False):
        raise HTTPException(status_code=503, detail=f"Another {what} is running; try again shortly.",
                            headers={"Retry-After": "30"})
    try:
        yield
    finally:
        slot.release()


@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    # The multipart body is read in full before a handler runs, so an oversized upload is refused
    # from its Content-Length, which the server stops reading at. With Transfer-Encoding present
    # the body is framed by that instead, so such requests are refused too.
    if request.method == "POST":
        length = request.headers.get("content-length", "")
        if "transfer-encoding" in request.headers or not (length.isascii() and length.isdigit()):
            return JSONResponse({"detail": "Send the upload with a Content-Length, not chunked."},
                                status_code=411)
        if len(length) > 12 or int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": f"Uploads are limited to {MAX_SOURCE_BYTES // 1024} KB."},
                                status_code=413)
    return await call_next(request)


def _read_sources(files: List[UploadFile], count_nodes: bool = True) -> List[Tuple[str, bytes]]:
    """(filename, bytes) for each upload that decodes and parses, or a 4xx naming what can't be
    analysed. The bytes are kept as uploaded and decoded again the same way (ast_utils.read_source),
    so a coding line still matches its file. count_nodes applies the AST-node limits, which only
    the pairwise analysis needs."""
    if len(files) > MAX_FILES:
        raise HTTPException(status_code=413, detail=f"Upload at most {MAX_FILES} files.")
    sources, total_bytes, total_nodes = [], 0, 0
    for f in files:
        data = f.file.read(MAX_SOURCE_BYTES + 1 - total_bytes)
        total_bytes += len(data)
        if total_bytes > MAX_SOURCE_BYTES:
            raise HTTPException(status_code=413, detail=f"Uploads are limited to {MAX_SOURCE_BYTES // 1024} KB.")
        try:
            # decode as Python does: a PEP 263 coding line or a BOM, else UTF-8; newlines normalised
            source = importlib.util.decode_source(data)
            tree = ast.parse(source)
        except (UnicodeDecodeError, LookupError):  # LookupError: a coding line naming e.g. rot13
            raise HTTPException(status_code=400, detail=f"{f.filename} can't be decoded; save it as UTF-8.")
        except SyntaxError as e:
            where = f"line {e.lineno}: " if e.lineno else ""
            raise HTTPException(status_code=400, detail=f"{f.filename} can't be parsed ({where}{e.msg}).")
        except (ValueError, RecursionError, MemoryError):
            raise HTTPException(status_code=400, detail=f"{f.filename} can't be parsed.")

        for fn in ast.walk(tree) if count_nodes else ():
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                size = sum(1 for _ in ast.walk(fn))
                if size > MAX_FUNCTION_NODES:
                    raise HTTPException(status_code=413, detail=(
                        f"{f.filename}: {fn.name}() is too large to analyse ({size} AST nodes; "
                        f"the limit is {MAX_FUNCTION_NODES})."))
                total_nodes += max(size, MIN_FUNCTION_CHARGE)
        if total_nodes > MAX_TOTAL_NODES:
            raise HTTPException(status_code=413, detail=(
                f"Too much code to analyse at once (over {MAX_TOTAL_NODES} AST nodes in functions). "
                "Upload fewer or smaller files."))
        sources.append((f.filename, data))
    return sources

UPLOAD_BODY = """
<nav class="nav">
  <div class="wordmark"><span class="dot"></span>Winnow</div>
  <div style="display:flex; gap:12px;">
    <a href="https://github.com/Paarth01/plagiarism-detector" class="btn btn-ghost" style="font-size:13px; padding:8px 16px;">GitHub</a>
  </div>
</nav>

<main style="max-width: 1160px; margin: 0 auto; padding: 64px 24px 96px;">

  <!-- Hero -->
  <section style="text-align:center; max-width: 720px; margin: 0 auto 56px;">
    <div class="stat-callout" style="margin-bottom: 24px;">
      <span class="dot"></span>Built on the algorithms behind MOSS and JPlag
    </div>
    <h1 style="font-size:48px; font-weight:700; letter-spacing:-0.02em; line-height:1.05; margin-bottom:16px;">
      Find out what actually<br>matched — line by line.
    </h1>
    <p style="color:var(--body); font-size:16px; max-width: 560px; margin: 0 auto;">
      Function-level AST comparison with compiler-style normalization,
      over the Greedy String Tiling algorithm JPlag uses — with a report
      that shows each pair's matched functions side by side, and honest
      about what's still open.
    </p>
  </section>

  <!-- Signature moment: live diff panel showing the actual matching mechanic -->
  <section class="panel" style="padding: 4px; margin-bottom: 64px; overflow: hidden; position: relative;">
    <div style="position:absolute; top:0; left:0; right:0; height:2px; background: linear-gradient(90deg, transparent, var(--match), transparent); animation: sweep 3s ease-in-out infinite;"></div>
    <div style="display:grid; grid-template-columns: 1fr 1fr; gap: 1px; background: var(--hairline);">
      <div class="code-panel" style="border:none; border-radius:0;">
        <div style="padding:10px 12px; border-bottom:1px solid var(--hairline); font-size:12px; color:var(--muted); letter-spacing:0.05em;">alice.py</div>
        <div class="line"><span class="ln">1</span>def two_sum(nums, target):</div>
        <div class="line matched"><span class="ln">2</span>&nbsp;&nbsp;seen = {}</div>
        <div class="line matched"><span class="ln">3</span>&nbsp;&nbsp;for i, num in enumerate(nums):</div>
        <div class="line matched"><span class="ln">4</span>&nbsp;&nbsp;&nbsp;&nbsp;complement = target - num</div>
        <div class="line matched"><span class="ln">5</span>&nbsp;&nbsp;&nbsp;&nbsp;if complement in seen:</div>
        <div class="line"><span class="ln">6</span>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;return [seen[complement], i]</div>
      </div>
      <div class="code-panel" style="border:none; border-radius:0;">
        <div style="padding:10px 12px; border-bottom:1px solid var(--hairline); font-size:12px; color:var(--muted); letter-spacing:0.05em;">bob.py</div>
        <div class="line"><span class="ln">1</span>def find_pair(arr, goal):</div>
        <div class="line matched"><span class="ln">2</span>&nbsp;&nbsp;lookup = {}</div>
        <div class="line matched"><span class="ln">3</span>&nbsp;&nbsp;for idx, val in enumerate(arr):</div>
        <div class="line matched"><span class="ln">4</span>&nbsp;&nbsp;&nbsp;&nbsp;need = goal - val</div>
        <div class="line matched"><span class="ln">5</span>&nbsp;&nbsp;&nbsp;&nbsp;if need in lookup:</div>
        <div class="line"><span class="ln">6</span>&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;return [lookup[need], idx]</div>
      </div>
    </div>
    <div style="display:flex; align-items:center; justify-content:space-between; padding: 14px 16px;">
      <span class="verdict-badge blatant">Blatant</span>
      <span class="score">100% structural match</span>
    </div>
  </section>
  <style>
    @keyframes sweep {
      0%, 100% { transform: translateY(0); opacity: 0; }
      50% { transform: translateY(120px); opacity: 1; }
    }
  </style>

  <!-- Upload: peer comparison -->
  <section class="panel" style="padding: 32px; max-width: 560px; margin: 0 auto 32px;">
    <h2 style="font-size:18px; margin-bottom:6px;">Compare submissions</h2>
    <p style="color:var(--body); font-size:14px; margin-bottom:20px;">Upload 2 or more .py files to check them against each other.</p>

    <form id="upload-form">
      <label class="dropzone" id="dropzone" style="display:block; border:2px dashed var(--hairline); border-radius: var(--r-lg); padding: 32px; text-align:center; cursor:pointer; transition: border-color 0.15s;">
        <input type="file" id="file-input" name="files" accept=".py" multiple style="display:none;">
        <div style="font-family: var(--font-mono); font-size: 13px; color: var(--body);" id="dz-text">Click or drag .py files here</div>
        <p style="margin: 8px 0 0; color: var(--muted); font-size: 12px;">At least 2 files required</p>
      </label>
      <ul id="file-list" style="margin-top:12px; font-size:13px; padding:0; list-style:none;"></ul>
      <button type="submit" id="submit-btn" class="btn btn-primary" style="width:100%; justify-content:center; margin-top:16px;" disabled>Run Analysis</button>
      <div id="status" style="margin-top:12px; font-size:13px; color:var(--primary); text-align:center;"></div>
    </form>
  </section>

  <!-- Upload: single-file public source check -->
  <section class="panel" style="padding: 32px; max-width: 560px; margin: 0 auto 80px;">
    <div style="display:flex; align-items:center; gap:10px; margin-bottom:6px;">
      <h2 style="font-size:18px;">Check one file against public GitHub</h2>
    </div>
    <p style="color:var(--body); font-size:14px; margin-bottom:12px;">
      Checks a few distinctive lines from a single file against GitHub's public code index.
      Not a database of "the internet" or academic papers — see the report for exactly what this does and doesn't cover.
    </p>
    <form id="single-form">
      <label class="dropzone" id="single-dropzone" style="display:block; border:2px dashed var(--hairline); border-radius: var(--r-lg); padding: 24px; text-align:center; cursor:pointer; transition: border-color 0.15s;">
        <input type="file" id="single-file-input" name="file" accept=".py" style="display:none;">
        <div style="font-family: var(--font-mono); font-size: 13px; color: var(--body);" id="single-dz-text">Click or drag one .py file here</div>
      </label>
      <button type="submit" id="single-submit-btn" class="btn btn-primary" style="width:100%; justify-content:center; margin-top:16px;" disabled>Check Against GitHub</button>
      <div id="single-status" style="margin-top:12px; font-size:13px; color:var(--primary); text-align:center;"></div>
    </form>
  </section>

  <!-- How it works -->
  <section>
    <h2 style="text-align:center; font-size:28px; margin-bottom:8px;">Four layers, each catching what the last one misses</h2>
    <p style="text-align:center; color:var(--body); font-size:14px; margin-bottom:40px;">This page runs layers 02 and 03 on every pair of files; layers 01 and 04 are in the command-line tools.</p>
    <div style="display:flex; gap: 16px; flex-wrap: wrap;">
      <div class="panel" style="padding:20px; flex: 1 1 220px;">
        <div class="mono" style="font-size:11px; color:var(--match); letter-spacing:0.05em; margin-bottom:10px;">LAYER 01</div>
        <h3 style="font-size:15px; margin-bottom:8px;">Winnowing</h3>
        <p style="color:var(--body); font-size:13px; margin:0;">K-gram fingerprinting, MOSS's core algorithm. The two-file CLI's pre-filter.</p>
      </div>
      <div class="panel" style="padding:20px; flex: 1 1 220px;">
        <div class="mono" style="font-size:11px; color:var(--match); letter-spacing:0.05em; margin-bottom:10px;">LAYER 02</div>
        <h3 style="font-size:15px; margin-bottom:8px;">AST + GST</h3>
        <p style="color:var(--body); font-size:13px; margin:0;">Structural comparison per function, resistant to renaming and reordering.</p>
      </div>
      <div class="panel" style="padding:20px; flex: 1 1 220px;">
        <div class="mono" style="font-size:11px; color:var(--match); letter-spacing:0.05em; margin-bottom:10px;">LAYER 03</div>
        <h3 style="font-size:15px; margin-bottom:8px;">Normalization</h3>
        <p style="color:var(--body); font-size:13px; margin:0;">Dead code elimination, copy propagation, loop-idiom canonicalization.</p>
      </div>
      <div class="panel" style="padding:20px; flex: 1 1 220px;">
        <div class="mono" style="font-size:11px; color:var(--match); letter-spacing:0.05em; margin-bottom:10px;">LAYER 04</div>
        <h3 style="font-size:15px; margin-bottom:8px;">PDG</h3>
        <p style="color:var(--body); font-size:13px; margin:0;">Dependency-graph comparison via Weisfeiler-Lehman hashing (scoring/pdg_score.py).</p>
      </div>
    </div>
  </section>

</main>

<script>
  const input = document.getElementById('file-input');
  const dropzone = document.getElementById('dropzone');
  const fileList = document.getElementById('file-list');
  const submitBtn = document.getElementById('submit-btn');
  const status = document.getElementById('status');
  let files = [];

  function renderFiles() {
    // file names as text: a name like <img onerror=...>.py must not become markup
    fileList.replaceChildren(...files.map(f => {
      const li = document.createElement('li');
      li.style.cssText = 'padding:4px 0; color:var(--body); font-family:var(--font-mono); font-size:12px;';
      li.textContent = f.name;
      return li;
    }));
    submitBtn.disabled = files.length < 2;
  }

  input.addEventListener('change', (e) => { files = Array.from(e.target.files); renderFiles(); });
  dropzone.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.style.borderColor = 'var(--primary)'; });
  dropzone.addEventListener('dragleave', () => { dropzone.style.borderColor = 'var(--hairline)'; });
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.style.borderColor = 'var(--hairline)';
    files = Array.from(e.dataTransfer.files).filter(f => f.name.endsWith('.py'));
    renderFiles();
  });

  document.getElementById('upload-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (files.length < 2) return;
    submitBtn.disabled = true;
    status.textContent = 'Analyzing...';

    const formData = new FormData();
    files.forEach(f => formData.append('files', f));

    try {
      const res = await fetch('/analyze', { method: 'POST', body: formData });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Analysis failed');
      }
      const html = await res.text();
      document.open();
      document.write(html);
      document.close();
    } catch (err) {
      status.textContent = 'Error: ' + err.message;
      submitBtn.disabled = false;
    }
  });

  // Single-file public source check form
  const singleInput = document.getElementById('single-file-input');
  const singleDropzone = document.getElementById('single-dropzone');
  const singleSubmitBtn = document.getElementById('single-submit-btn');
  const singleStatus = document.getElementById('single-status');
  let singleFile = null;

  singleInput.addEventListener('change', (e) => {
    singleFile = e.target.files[0] || null;
    document.getElementById('single-dz-text').textContent = singleFile ? singleFile.name : 'Click or drag one .py file here';
    singleSubmitBtn.disabled = !singleFile;
  });
  singleDropzone.addEventListener('dragover', (e) => { e.preventDefault(); singleDropzone.style.borderColor = 'var(--primary)'; });
  singleDropzone.addEventListener('dragleave', () => { singleDropzone.style.borderColor = 'var(--hairline)'; });
  singleDropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    singleDropzone.style.borderColor = 'var(--hairline)';
    const f = Array.from(e.dataTransfer.files).find(f => f.name.endsWith('.py'));
    if (f) {
      singleFile = f;
      document.getElementById('single-dz-text').textContent = f.name;
      singleSubmitBtn.disabled = false;
    }
  });

  document.getElementById('single-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!singleFile) return;
    singleSubmitBtn.disabled = true;
    singleStatus.textContent = 'Checking against public GitHub (this takes a few seconds due to rate limits)...';

    const formData = new FormData();
    formData.append('file', singleFile);

    try {
      const res = await fetch('/check-public-source', { method: 'POST', body: formData });
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Check failed');
      }
      const html = await res.text();
      document.open();
      document.write(html);
      document.close();
    } catch (err) {
      singleStatus.textContent = 'Error: ' + err.message;
      singleSubmitBtn.disabled = false;
    }
  });
</script>
"""

UPLOAD_PAGE = page_shell("Winnow — Code Similarity Detector", UPLOAD_BODY)


@app.get("/", response_class=HTMLResponse)
async def upload_form():
    return UPLOAD_PAGE


@app.get("/health")
async def health():
    return {"status": "ok"}


# The handlers are plain `def`, so FastAPI runs them in a worker thread: waiting for an analysis,
# or the public check's pauses between GitHub requests, doesn't stall every other request.

@app.post("/analyze", response_class=HTMLResponse)
def analyze(files: List[UploadFile] = File(...)):
    if len(files) < 2:
        raise HTTPException(status_code=400, detail="Upload at least 2 files to compare.")

    non_py = [f.filename for f in files if not f.filename.endswith(".py")]
    if non_py:
        raise HTTPException(status_code=400, detail=f"Only .py files are supported: {non_py}")

    with _one_at_a_time(_analysis_slot, "analysis"), tempfile.TemporaryDirectory() as tmpdir:
        sources = _read_sources(files)
        tmp = Path(tmpdir)
        paths = {}
        seen_ids = set()
        for i, (filename, data) in enumerate(sources):
            stem = shorten(Path(filename).stem)  # shown several times per pair in the report
            # de-duplicate identical stems (e.g. two uploads both named "solution.py")
            sid = stem
            counter = 1
            while sid in seen_ids:
                sid = f"{stem}_{counter}"
                counter += 1
            seen_ids.add(sid)

            dest = tmp / f"{i}.py"  # the id is for display; the file name on disk is ours
            dest.write_bytes(data)
            paths[sid] = str(dest)

        try:
            html = _run_isolated(ANALYSIS_TIMEOUT, report_for_files, paths, "Code Similarity Report",
                                 MAX_REPORT_SOURCE_BYTES)
        except multiprocessing.TimeoutError:
            raise HTTPException(status_code=413, detail=(
                f"The analysis took longer than {ANALYSIS_TIMEOUT:g} s, so it was stopped. "
                "Upload fewer or smaller files, or run the CLI (reports/html_report.py)."))
        except RecursionError:
            raise HTTPException(status_code=400, detail="A file is too deeply nested to analyse.")
        except Exception:
            logger.exception("Analysis failed")
            raise HTTPException(status_code=500, detail="Analysis failed. The server log has the details.")
        return HTMLResponse(content=html)


@app.post("/check-public-source", response_class=HTMLResponse)
def check_public_source_endpoint(file: UploadFile = File(...)):
    if not file.filename.endswith(".py"):
        raise HTTPException(status_code=400, detail="Only .py files are supported.")

    with _one_at_a_time(_public_check_slot, "public source check"), tempfile.TemporaryDirectory() as tmpdir:
        ((filename, data),) = _read_sources([file], count_nodes=False)  # this check is linear
        # never the client's filename: it can hold ../ or an absolute path
        dest = Path(tmpdir) / "upload.py"
        dest.write_bytes(data)

        try:
            result = check_public_source(str(dest))
        except Exception:
            logger.exception("Public source check failed")
            raise HTTPException(status_code=500, detail="The check failed. The server log has the details.")

    return HTMLResponse(content=render_public_source_report(result, filename))


def render_public_source_report(result, filename: str) -> str:
    import html as html_lib

    if not result.configured:
        body = f"""
        <nav class="nav">
          <div class="wordmark"><span class="dot"></span>Winnow</div>
          <a href="/" class="btn btn-ghost" style="font-size:13px; padding:8px 16px;">New comparison</a>
        </nav>
        <main style="max-width:640px; margin:0 auto; padding:96px 24px; text-align:center;">
          <div class="verdict-badge review" style="margin-bottom:20px;">Not configured</div>
          <h1 style="font-size:22px; margin-bottom:12px;">Public source check is disabled</h1>
          <p style="color:var(--body); font-size:14px;">
            This feature needs a GitHub personal access token (<code>GITHUB_TOKEN</code>) set on the server
            to query GitHub's code search API. It hasn't been configured on this deployment yet.
          </p>
        </main>
        """
        return page_shell("Winnow — Public Source Check", body)

    rows = []
    for frag, res in zip(result.fragments_checked, result.search_results):
        frag_text = html_lib.escape(frag.text[:80])
        if res.error:
            rows.append(f"""
            <div class="panel" style="padding:16px; margin-bottom:12px;">
              <div class="mono" style="font-size:12px; color:var(--muted); margin-bottom:6px;">L{frag.line_number} &middot; {html_lib.escape(frag.reason)}</div>
              <div class="code-block mono" style="font-size:13px; margin-bottom:8px;">{frag_text}</div>
              <div style="font-size:13px; color:var(--verdict-blatant);">{html_lib.escape(res.error)}</div>
            </div>""")
        elif res.matches:
            links = "".join(
                f'<div style="margin-top:6px;"><a href="{html_lib.escape(m.html_url)}" target="_blank">{html_lib.escape(m.repo)}/{html_lib.escape(m.path)}</a></div>'
                for m in res.matches
            )
            rows.append(f"""
            <div class="panel" style="padding:16px; margin-bottom:12px; border-color:var(--verdict-review);">
              <div class="mono" style="font-size:12px; color:var(--muted); margin-bottom:6px;">L{frag.line_number} &middot; {html_lib.escape(frag.reason)}</div>
              <div class="code-block mono" style="font-size:13px; margin-bottom:8px;">{frag_text}</div>
              <div style="font-size:12px; color:var(--muted); margin-bottom:4px;">Found on public GitHub:</div>
              {links}
            </div>""")
        else:
            rows.append(f"""
            <div class="panel" style="padding:16px; margin-bottom:12px;">
              <div class="mono" style="font-size:12px; color:var(--muted); margin-bottom:6px;">L{frag.line_number} &middot; {html_lib.escape(frag.reason)}</div>
              <div class="code-block mono" style="font-size:13px; margin-bottom:8px;">{frag_text}</div>
              <div style="font-size:13px; color:var(--verdict-clean);">No public matches found</div>
            </div>""")

    body = f"""
    <nav class="nav">
      <div class="wordmark"><span class="dot"></span>Winnow</div>
      <a href="/" class="btn btn-ghost" style="font-size:13px; padding:8px 16px;">New comparison</a>
    </nav>
    <main style="max-width:760px; margin:0 auto; padding:48px 24px 96px;">
      <h1 style="font-size:24px; margin-bottom:8px;">Public source check</h1>
      <p style="color:var(--body); font-size:14px; margin-bottom:8px;">{html_lib.escape(filename)}</p>
      <div class="stat-callout" style="margin-bottom:32px;">
        <span class="dot"></span>{len(result.fragments_checked)} fragments checked against public GitHub &middot; {result.total_matches} matches
      </div>
      <p style="color:var(--muted); font-size:13px; margin-bottom:24px; max-width:600px;">
        This checks a handful of distinctive lines against GitHub's public code index only —
        not "the internet," not academic papers, not private repositories. GitHub's search API
        is rate-limited to 10 requests/minute, so only the most distinctive fragments in this
        file were checked, not every line.
      </p>
      {"".join(rows)}
    </main>
    """
    return page_shell("Winnow — Public Source Check", body)


if __name__ == "__main__":
    import uvicorn
    import os
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
