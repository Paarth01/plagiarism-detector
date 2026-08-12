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

app = FastAPI(title="Code Similarity Detector", version="1.0.0")

UPLOAD_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Code Similarity Detector</title>
<style>
  :root { --bg:#0f172a; --panel:#1e293b; --text:#e2e8f0; --muted:#94a3b8; --border:#334155; --accent:#60a5fa; }
  * { box-sizing: border-box; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    background: var(--bg); color: var(--text); margin: 0;
    display: flex; align-items: center; justify-content: center; min-height: 100vh; padding: 2rem;
  }
  .card {
    background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
    padding: 2.5rem; max-width: 520px; width: 100%;
  }
  h1 { font-size: 1.4rem; margin: 0 0 0.4rem 0; }
  p.subtitle { color: var(--muted); font-size: 0.9rem; margin: 0 0 1.75rem 0; }
  .dropzone {
    border: 2px dashed var(--border); border-radius: 8px; padding: 2rem;
    text-align: center; cursor: pointer; transition: border-color 0.15s;
  }
  .dropzone:hover, .dropzone.dragover { border-color: var(--accent); }
  .dropzone p { margin: 0.5rem 0 0 0; color: var(--muted); font-size: 0.85rem; }
  input[type=file] { display: none; }
  #file-list { margin-top: 1rem; font-size: 0.85rem; color: var(--text); }
  #file-list li { padding: 0.3rem 0; border-bottom: 1px solid var(--border); list-style: none; }
  button {
    margin-top: 1.5rem; width: 100%; padding: 0.75rem; border: none; border-radius: 6px;
    background: var(--accent); color: #0f172a; font-weight: 600; font-size: 0.95rem;
    cursor: pointer;
  }
  button:disabled { background: var(--border); color: var(--muted); cursor: not-allowed; }
  .hint { font-size: 0.78rem; color: var(--muted); margin-top: 0.75rem; text-align: center; }
  #status { margin-top: 1rem; font-size: 0.85rem; color: var(--accent); text-align: center; }
</style>
</head>
<body>
  <div class="card">
    <h1>Code Similarity Detector</h1>
    <p class="subtitle">Upload 2 or more .py submissions to check for plagiarism. Runs Winnowing, AST structural comparison with obfuscation-resistant normalization, and Union-Find clustering.</p>

    <form id="upload-form">
      <label class="dropzone" id="dropzone">
        <input type="file" id="file-input" name="files" accept=".py" multiple>
        <div id="dz-text">Click or drag .py files here</div>
        <p>At least 2 files required</p>
      </label>
      <ul id="file-list"></ul>
      <button type="submit" id="submit-btn" disabled>Run Analysis</button>
      <div id="status"></div>
    </form>
    <p class="hint">Filenames (without .py) are used as submission IDs in the report.</p>
  </div>

<script>
  const input = document.getElementById('file-input');
  const dropzone = document.getElementById('dropzone');
  const fileList = document.getElementById('file-list');
  const submitBtn = document.getElementById('submit-btn');
  const status = document.getElementById('status');
  let files = [];

  function renderFiles() {
    fileList.innerHTML = files.map(f => `<li>${f.name}</li>`).join('');
    submitBtn.disabled = files.length < 2;
  }

  input.addEventListener('change', (e) => {
    files = Array.from(e.target.files);
    renderFiles();
  });

  dropzone.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.classList.add('dragover'); });
  dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
  dropzone.addEventListener('drop', (e) => {
    e.preventDefault();
    dropzone.classList.remove('dragover');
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
</body>
</html>"""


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
