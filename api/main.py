"""
FastAPI service — the deployable front door to the whole pipeline.

Routes:
    GET  /            upload form (full web UI)
    POST /analyze      accepts 2+ .py files, runs Phase 1-3 batch analysis
                        + normalization, returns the same HTML report
                        reports/html_report.py generates locally
    GET  /health        for Render's health check
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path
from typing import List

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.responses import HTMLResponse

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "scoring"))
sys.path.insert(0, str(ROOT / "reports"))

from batch_analysis import run_batch_analysis  # noqa: E402
from html_report import generate_html_report    # noqa: E402
from design_tokens import page_shell            # noqa: E402

app = FastAPI(title="Winnow — Code Similarity Detector", version="2.0.0")

UPLOAD_BODY = """
<nav class="nav">
  <div class="wordmark"><span class="dot"></span>Winnow</div>
  <div style="display:flex; gap:12px;">
    <a href="https://github.com" class="btn btn-ghost" style="font-size:13px; padding:8px 16px;">GitHub</a>
  </div>
</nav>

<main style="max-width: 1160px; margin: 0 auto; padding: 64px 24px 96px;">

  <!-- Hero -->
  <section style="text-align:center; max-width: 720px; margin: 0 auto 56px;">
    <div class="stat-callout" style="margin-bottom: 24px;">
      <span class="dot"></span>Benchmarked against real JPlag v5.1.0
    </div>
    <h1 style="font-size:48px; font-weight:700; letter-spacing:-0.02em; line-height:1.05; margin-bottom:16px;">
      Find out what actually<br>matched — line by line.
    </h1>
    <p style="color:var(--body); font-size:16px; max-width: 560px; margin: 0 auto;">
      Winnowing fingerprinting, AST structural comparison, and Program
      Dependence Graph analysis — layered the way real plagiarism
      detectors are, benchmarked against the real thing, honest about
      what's still open.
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

  <!-- Upload -->
  <section class="panel" style="padding: 32px; max-width: 560px; margin: 0 auto 80px;">
    <h2 style="font-size:18px; margin-bottom:6px;">Run a comparison</h2>
    <p style="color:var(--body); font-size:14px; margin-bottom:20px;">Upload 2 or more .py submissions.</p>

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

  <!-- How it works -->
  <section>
    <h2 style="text-align:center; font-size:28px; margin-bottom:8px;">Four layers, each catching what the last one misses</h2>
    <p style="text-align:center; color:var(--body); font-size:14px; margin-bottom:40px;">Not a single algorithm — a pipeline, benchmarked layer by layer.</p>
    <div style="display:flex; gap: 16px; flex-wrap: wrap;">
      <div class="panel" style="padding:20px; flex: 1 1 220px;">
        <div class="mono" style="font-size:11px; color:var(--match); letter-spacing:0.05em; margin-bottom:10px;">LAYER 01</div>
        <h3 style="font-size:15px; margin-bottom:8px;">Winnowing</h3>
        <p style="color:var(--body); font-size:13px; margin:0;">K-gram fingerprinting, MOSS's core algorithm. Fast pre-filter across every pair.</p>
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
        <p style="color:var(--body); font-size:13px; margin:0;">Dependency-graph comparison via Weisfeiler-Lehman hashing.</p>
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
    fileList.innerHTML = files.map(f => `<li style="padding:4px 0; color:var(--body); font-family:var(--font-mono); font-size:12px;">${f.name}</li>`).join('');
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
</script>
"""

UPLOAD_PAGE = page_shell("Winnow — Code Similarity Detector", UPLOAD_BODY)


@app.get("/", response_class=HTMLResponse)
async def upload_form():
    return UPLOAD_PAGE


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/analyze", response_class=HTMLResponse)
async def analyze(files: List[UploadFile] = File(...)):
    if len(files) < 2:
        raise HTTPException(status_code=400, detail="Upload at least 2 files to compare.")

    non_py = [f.filename for f in files if not f.filename.endswith(".py")]
    if non_py:
        raise HTTPException(status_code=400, detail=f"Only .py files are supported: {non_py}")

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        paths = {}
        seen_ids = set()
        for f in files:
            stem = Path(f.filename).stem
            # de-duplicate identical stems (e.g. two uploads both named "solution.py")
            sid = stem
            counter = 1
            while sid in seen_ids:
                sid = f"{stem}_{counter}"
                counter += 1
            seen_ids.add(sid)

            dest = tmp / f"{sid}.py"
            content = await f.read()
            dest.write_bytes(content)
            paths[sid] = str(dest)

        try:
            batch = run_batch_analysis(paths)
        except Exception as e:
            raise HTTPException(status_code=422, detail=f"Analysis failed: {e}")

        html = generate_html_report(batch, title="Code Similarity Report")
        return HTMLResponse(content=html)


if __name__ == "__main__":
    import uvicorn
    import os
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)
