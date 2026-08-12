"""
Self-contained HTML report generator — single file, no external assets,
so it can be opened directly in a browser or emailed to an instructor.

Sections:
    1. Summary table of every pair, sorted by similarity, color-coded by verdict
    2. Cluster view — plagiarism rings from Union-Find
    3. Per-pair detail — source code side by side with matched functions
       highlighted, so a reviewer can see exactly which lines matched
       instead of trusting a bare percentage (this is the explainability
       piece real tools like JPlag treat as non-negotiable).
"""

from __future__ import annotations

import html
import sys
from pathlib import Path
from typing import Dict, List

sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))
sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from batch_analysis import BatchResult, _verdict, _id_from_path  # noqa: E402

VERDICT_COLORS = {
    "BLATANT": "#dc2626",
    "NEEDS_REVIEW": "#d97706",
    "CLEAN": "#16a34a",
}


def _highlighted_source(path: str, matched_ranges: List[tuple]) -> str:
    """Render source with matched line ranges wrapped in <mark>."""
    lines = Path(path).read_text().splitlines()
    matched_lines = set()
    for start, end in matched_ranges:
        matched_lines.update(range(start, end + 1))

    out = []
    for i, line in enumerate(lines, start=1):
        escaped = html.escape(line) or "&nbsp;"
        if i in matched_lines:
            out.append(f'<div class="line matched"><span class="ln">{i}</span>{escaped}</div>')
        else:
            out.append(f'<div class="line"><span class="ln">{i}</span>{escaped}</div>')
    return "\n".join(out)


def _pair_section(result, id_a: str, id_b: str, index: int) -> str:
    ranges_a = [m.lines_a for m in result.matches]
    ranges_b = [m.lines_b for m in result.matches]

    match_rows = "\n".join(
        f'<tr><td>{html.escape(m.func_a)}()</td><td>{html.escape(m.func_b)}()</td>'
        f'<td>{m.similarity:.0%}</td><td>{m.match_type}</td></tr>'
        for m in result.matches
    )
    if result.unmatched_a:
        match_rows += (
            f'<tr class="unmatched"><td colspan="4">Unmatched in {html.escape(id_a)}: '
            f'{html.escape(", ".join(result.unmatched_a))}</td></tr>'
        )
    if result.unmatched_b:
        match_rows += (
            f'<tr class="unmatched"><td colspan="4">Unmatched in {html.escape(id_b)}: '
            f'{html.escape(", ".join(result.unmatched_b))}</td></tr>'
        )

    verdict = _verdict(result.file_similarity)
    color = VERDICT_COLORS[verdict]

    return f"""
    <section class="pair-detail" id="pair-{index}">
      <h3>{html.escape(id_a)} &harr; {html.escape(id_b)}
        <span class="badge" style="background:{color}">{result.file_similarity:.1%} · {verdict}</span>
      </h3>
      <table class="match-table">
        <thead><tr><th>{html.escape(id_a)} fn</th><th>{html.escape(id_b)} fn</th><th>Similarity</th><th>Match type</th></tr></thead>
        <tbody>{match_rows}</tbody>
      </table>
      <div class="source-pair">
        <div class="source-col">
          <h4>{html.escape(id_a)}</h4>
          <div class="source">{_highlighted_source(result.file_a, ranges_a)}</div>
        </div>
        <div class="source-col">
          <h4>{html.escape(id_b)}</h4>
          <div class="source">{_highlighted_source(result.file_b, ranges_b)}</div>
        </div>
      </div>
    </section>
    """


def generate_html_report(batch: BatchResult, title: str = "Plagiarism Detection Report") -> str:
    summary_rows = []
    for i, r in enumerate(batch.pairwise):
        id_a = _id_from_path(r.file_a, batch.paths)
        id_b = _id_from_path(r.file_b, batch.paths)
        verdict = _verdict(r.file_similarity)
        color = VERDICT_COLORS[verdict]
        summary_rows.append(
            f'<tr><td><a href="#pair-{i}">{html.escape(id_a)} &harr; {html.escape(id_b)}</a></td>'
            f'<td>{r.file_similarity:.1%}</td>'
            f'<td><span class="badge" style="background:{color}">{verdict}</span></td></tr>'
        )

    cluster_html = ""
    if batch.clusters:
        items = "".join(
            f"<li><strong>Ring {i+1}:</strong> {html.escape(', '.join(sorted(members)))}</li>"
            for i, members in enumerate(batch.clusters.values())
        )
        cluster_html = f'<ul class="clusters">{items}</ul>'
    else:
        cluster_html = "<p>No clusters formed — no pair crossed the review threshold.</p>"

    pair_sections = "\n".join(
        _pair_section(r, _id_from_path(r.file_a, batch.paths), _id_from_path(r.file_b, batch.paths), i)
        for i, r in enumerate(batch.pairwise)
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>{html.escape(title)}</title>
<style>
  :root {{
    --bg: #0f172a; --panel: #1e293b; --text: #e2e8f0; --muted: #94a3b8;
    --border: #334155; --mark: #f59e0b55;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    background: var(--bg); color: var(--text); margin: 0; padding: 2rem;
    line-height: 1.5;
  }}
  h1 {{ font-size: 1.5rem; margin-bottom: 0.25rem; }}
  h2 {{ font-size: 1.1rem; margin-top: 2.5rem; border-bottom: 1px solid var(--border); padding-bottom: 0.5rem; }}
  h3 {{ font-size: 1rem; display: flex; align-items: center; gap: 0.75rem; }}
  h4 {{ font-size: 0.85rem; color: var(--muted); margin: 0 0 0.5rem 0; }}
  .subtitle {{ color: var(--muted); margin-bottom: 2rem; font-size: 0.9rem; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
  th, td {{ text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 500; }}
  a {{ color: #60a5fa; text-decoration: none; }}
  a:hover {{ text-decoration: underline; }}
  .badge {{
    display: inline-block; padding: 0.15rem 0.6rem; border-radius: 999px;
    font-size: 0.75rem; font-weight: 600; color: white;
  }}
  .clusters {{ font-size: 0.9rem; }}
  .clusters li {{ margin-bottom: 0.4rem; }}
  .pair-detail {{
    background: var(--panel); border: 1px solid var(--border); border-radius: 8px;
    padding: 1.25rem; margin-top: 1.25rem;
  }}
  .match-table {{ margin: 0.75rem 0 1.25rem 0; }}
  tr.unmatched td {{ color: var(--muted); font-style: italic; font-size: 0.8rem; }}
  .source-pair {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; }}
  .source {{
    background: #0b1220; border: 1px solid var(--border); border-radius: 6px;
    max-height: 400px; overflow-y: auto; font-family: 'SF Mono', Consolas, monospace;
    font-size: 0.78rem;
  }}
  .line {{ padding: 0.1rem 0.5rem; white-space: pre; }}
  .line.matched {{ background: var(--mark); }}
  .ln {{ display: inline-block; width: 2.2rem; color: var(--muted); user-select: none; }}
  @media (max-width: 800px) {{ .source-pair {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>
  <h1>{html.escape(title)}</h1>
  <p class="subtitle">{len(batch.submission_ids)} submissions &middot; {len(batch.pairwise)} pairs compared &middot; {len(batch.clusters)} cluster(s) flagged</p>

  <h2>Summary</h2>
  <table>
    <thead><tr><th>Pair</th><th>Similarity</th><th>Verdict</th></tr></thead>
    <tbody>{"".join(summary_rows)}</tbody>
  </table>

  <h2>Clusters (plagiarism rings)</h2>
  {cluster_html}

  <h2>Pair Details</h2>
  {pair_sections}
</body>
</html>"""


if __name__ == "__main__":
    import argparse
    from batch_analysis import run_batch_analysis
    import glob

    parser = argparse.ArgumentParser(description="Generate an HTML plagiarism report for a directory of submissions.")
    parser.add_argument("directory")
    parser.add_argument("-o", "--output", default="report.html")
    args = parser.parse_args()

    files = sorted(glob.glob(str(Path(args.directory) / "*.py")))
    paths = {Path(f).stem: f for f in files}
    batch = run_batch_analysis(paths)

    html_content = generate_html_report(batch)
    Path(args.output).write_text(html_content)
    print(f"Report written to {args.output}")
