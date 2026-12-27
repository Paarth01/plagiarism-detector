"""
Self-contained HTML report generator — single file, no external assets
except Google Fonts (degrades gracefully to system fonts if offline), so
it can be opened directly in a browser or emailed to an instructor.

Built against docs/DESIGN.md's "Winnow" design system via design_tokens.py —
shared with api/main.py's upload page so the whole product reads as one
system, not a landing page bolted onto a different-looking report.

Sections:
    1. Summary table of every pair, sorted by similarity, verdict badges
    2. Cluster view — plagiarism rings rendered as an actual connected-node
       graph (the underlying data structure IS a graph, per docs/DESIGN.md's
       component spec, so it's drawn as one instead of a bullet list)
    3. Per-pair detail — source code side by side with matched functions
       highlighted using the match-amber convention, so a reviewer sees
       exactly which lines matched instead of trusting a bare percentage
"""

from __future__ import annotations

import html
import math
import sys
import warnings
from itertools import combinations
from pathlib import Path
from typing import Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).parent.parent / "scoring"))
sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from batch_analysis import (BatchResult, _verdict, _id_from_path, REVIEW_THRESHOLD,  # noqa: E402
                            exit_if_unparseable, run_batch_analysis)
from design_tokens import page_shell                                                # noqa: E402
from ast_utils import read_source                                                  # noqa: E402

VERDICT_CLASS = {"BLATANT": "blatant", "NEEDS_REVIEW": "review", "CLEAN": "clean"}


def shorten(name: str, limit: int = 64) -> str:
    """name, cut in the middle if longer than limit, so names that differ only
    at either end stay distinct. Names repeat in every pair, so a report of
    long names would otherwise grow with their length times the pair count."""
    if len(name) <= limit:
        return name
    keep = (limit - 1) // 2
    return name[:keep] + "…" + name[-(limit - 1 - keep):]


def _badge(verdict: str) -> str:
    return f'<span class="verdict-badge {VERDICT_CLASS[verdict]}">{verdict.replace("_", " ")}</span>'


def _source_lines(path: str) -> List[str]:
    # Split only where Python's tokenizer does (read_text has already turned \r\n and \r into
    # \n), so row numbers match the AST's: str.splitlines() also splits on \f, \x85, U+2028...
    text = read_source(path)
    return text.removesuffix("\n").split("\n") if text else []


def _highlighted_source(path: str, matched_ranges: List[tuple]) -> str:
    lines = _source_lines(path)
    matched_lines = set()
    for start, end in matched_ranges:
        matched_lines.update(range(start, end + 1))

    out = []
    for i, line in enumerate(lines, start=1):
        escaped = html.escape(line) or "&nbsp;"
        cls = "line matched" if i in matched_lines else "line"
        out.append(f'<div class="{cls}"><span class="ln">{i}</span>{escaped}</div>')
    return "\n".join(out)


def _cluster_graph_svg(members: List[str], similarity_lookup: Dict[frozenset, float]) -> str:
    """
    Render a plagiarism ring as an actual connected-node graph, per
    docs/DESIGN.md: 'nodes are small surface-2 circles with ink initials,
    edges are 1px lines in match color when the edge crossed the review
    threshold.' This visualizes the real Union-Find structure rather than
    a generic bullet list.
    """
    members = sorted(members)
    n = len(members)
    size = 260
    cx, cy, r = size / 2, size / 2, 90

    positions = {}
    for i, member in enumerate(members):
        angle = (2 * math.pi * i / n) - math.pi / 2
        x = cx + r * math.cos(angle)
        y = cy + r * math.sin(angle)
        positions[member] = (x, y)

    edges_svg = []
    for a, b in combinations(members, 2):
        sim = similarity_lookup.get(frozenset((a, b)))
        if sim is not None and sim >= REVIEW_THRESHOLD:
            x1, y1 = positions[a]
            x2, y2 = positions[b]
            opacity = 0.35 + 0.65 * min(sim, 1.0)
            edges_svg.append(
                f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
                f'stroke="var(--match)" stroke-width="1.5" opacity="{opacity:.2f}"/>'
            )

    nodes_svg = []
    for member, (x, y) in positions.items():
        initials = member[:2].upper()
        nodes_svg.append(f"""
        <g>
          <circle cx="{x:.1f}" cy="{y:.1f}" r="22" fill="var(--surface-2)" stroke="var(--hairline-strong)" stroke-width="1"/>
          <text x="{x:.1f}" y="{y:.1f}" text-anchor="middle" dominant-baseline="central"
                font-family="JetBrains Mono" font-size="11" fill="var(--ink)">{html.escape(initials)}</text>
          <text x="{x:.1f}" y="{y + 36:.1f}" text-anchor="middle"
                font-family="JetBrains Mono" font-size="10" fill="var(--muted)">{html.escape(member)}</text>
        </g>""")

    return f"""<svg viewBox="0 0 {size} {size + 20}" width="100%" style="max-width:280px; display:block; margin:0 auto;">
      {"".join(edges_svg)}
      {"".join(nodes_svg)}
    </svg>"""


def _rendered_sources(result) -> Tuple[str, str]:
    """Both files of a pair as highlighted code rows."""
    return (_highlighted_source(result.file_a, [m.lines_a for m in result.matches]),
            _highlighted_source(result.file_b, [m.lines_b for m in result.matches]))


def _pair_section(result, id_a: str, id_b: str, index: int, rendered: Tuple[str, str] | None) -> str:
    """rendered: _rendered_sources(result), or None to leave the source out."""
    match_rows = "\n".join(
        f'<tr><td class="mono">{html.escape(shorten(m.func_a))}()</td><td class="mono">{html.escape(shorten(m.func_b))}()</td>'
        f'<td class="mono">{m.similarity:.0%}</td><td class="mono" style="color:var(--muted); font-size:11px;">{m.match_type}</td></tr>'
        for m in result.matches
    )
    if result.unmatched_a:
        match_rows += (
            f'<tr><td colspan="4" style="color:var(--muted); font-size:12px; font-style:italic;">'
            f'Unmatched in {html.escape(id_a)}: {html.escape(", ".join(map(shorten, result.unmatched_a)))}</td></tr>'
        )
    if result.unmatched_b:
        match_rows += (
            f'<tr><td colspan="4" style="color:var(--muted); font-size:12px; font-style:italic;">'
            f'Unmatched in {html.escape(id_b)}: {html.escape(", ".join(map(shorten, result.unmatched_b)))}</td></tr>'
        )

    verdict = _verdict(result.file_similarity)

    if rendered is not None:
        sources = f"""<div style="display:grid; grid-template-columns: 1fr 1fr; gap:16px;">
        <div>
          <div class="mono" style="font-size:11px; color:var(--muted); margin-bottom:8px; letter-spacing:0.05em;">{html.escape(id_a).upper()}</div>
          <div class="code-panel" style="max-height:360px; overflow-y:auto;">{rendered[0]}</div>
        </div>
        <div>
          <div class="mono" style="font-size:11px; color:var(--muted); margin-bottom:8px; letter-spacing:0.05em;">{html.escape(id_b).upper()}</div>
          <div class="code-panel" style="max-height:360px; overflow-y:auto;">{rendered[1]}</div>
        </div>
      </div>"""
    else:
        sources = ('<p style="color:var(--muted); font-size:13px;">Source omitted to keep the report small; '
                   'the most similar pairs show theirs.</p>')

    return f"""
    <section class="pair-detail panel" id="pair-{index}" style="padding:24px; margin-top:16px;">
      <div style="display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:12px; margin-bottom:16px;">
        <h3 style="font-size:16px;">{html.escape(id_a)} &harr; {html.escape(id_b)}</h3>
        <div style="display:flex; align-items:center; gap:12px;">
          <span class="score">{result.file_similarity:.1%}</span>
          {_badge(verdict)}
        </div>
      </div>
      <table style="margin-bottom:20px;">
        <thead><tr><th>{html.escape(id_a)} fn</th><th>{html.escape(id_b)} fn</th><th>Similarity</th><th>Match type</th></tr></thead>
        <tbody>{match_rows}</tbody>
      </table>
      {sources}
    </section>
    """


def generate_html_report(batch: BatchResult, title: str = "Winnow Report",
                         max_source_bytes: int | None = None) -> str:
    """max_source_bytes caps the rendered source embedded across all pair
    sections (each pair shows both files in full, so a file appears once per
    pair it is in). Pairs come most similar first and keep their source until
    one doesn't fit; None embeds every pair's."""
    similarity_lookup: Dict[frozenset, float] = {}
    for r in batch.pairwise:
        id_a = _id_from_path(r.file_a, batch.paths)
        id_b = _id_from_path(r.file_b, batch.paths)
        similarity_lookup[frozenset((id_a, id_b))] = r.file_similarity

    summary_rows = []
    for i, r in enumerate(batch.pairwise):
        id_a = _id_from_path(r.file_a, batch.paths)
        id_b = _id_from_path(r.file_b, batch.paths)
        verdict = _verdict(r.file_similarity)
        summary_rows.append(
            f'<tr><td><a href="#pair-{i}">{html.escape(id_a)} &harr; {html.escape(id_b)}</a></td>'
            f'<td class="score">{r.file_similarity:.1%}</td>'
            f'<td>{_badge(verdict)}</td></tr>'
        )

    if batch.clusters:
        cards = []
        for i, members in enumerate(batch.clusters.values()):
            cards.append(f"""
            <div class="panel" style="padding:20px; flex:1 1 280px;">
              <div class="mono" style="font-size:11px; color:var(--match); letter-spacing:0.05em; margin-bottom:12px;">RING {i+1} &middot; {len(members)} SUBMISSIONS</div>
              {_cluster_graph_svg(members, similarity_lookup)}
            </div>""")
        cluster_html = f'<div style="display:flex; gap:16px; flex-wrap:wrap;">{"".join(cards)}</div>'
    else:
        cluster_html = '<p style="color:var(--body);">No clusters formed — no pair crossed the review threshold.</p>'

    budget = max_source_bytes
    sections = []
    for i, r in enumerate(batch.pairwise):
        rendered = _rendered_sources(r) if budget is None or budget > 0 else None
        if budget is not None and rendered is not None:
            size = sum(len(s.encode("utf-8")) for s in rendered)  # as sent, highlighting included
            if size <= budget:
                budget -= size
            else:
                rendered, budget = None, 0  # once a pair misses out, so do all less similar ones
        sections.append(_pair_section(r, _id_from_path(r.file_a, batch.paths),
                                      _id_from_path(r.file_b, batch.paths), i, rendered))
    pair_sections = "\n".join(sections)

    n_clean = sum(1 for r in batch.pairwise if _verdict(r.file_similarity) == "CLEAN")
    n_flagged = len(batch.pairwise) - n_clean

    body = f"""
    <nav class="nav">
      <div class="wordmark"><span class="dot"></span>Winnow</div>
      <a href="/" class="btn btn-ghost" style="font-size:13px; padding:8px 16px;">New comparison</a>
    </nav>

    <main style="max-width:1160px; margin:0 auto; padding:48px 24px 96px;">
      <h1 style="font-size:28px; margin-bottom:8px;">{html.escape(title)}</h1>
      <div style="display:flex; gap:10px; flex-wrap:wrap; margin-bottom:40px;">
        <span class="stat-callout"><span class="dot"></span>{len(batch.submission_ids)} submissions</span>
        <span class="stat-callout"><span class="dot"></span>{len(batch.pairwise)} pairs compared</span>
        <span class="stat-callout"><span class="dot" style="background:var(--verdict-blatant);"></span>{n_flagged} flagged</span>
        <span class="stat-callout"><span class="dot"></span>{len(batch.clusters)} cluster(s)</span>
      </div>

      <h2 style="font-size:18px; margin-bottom:16px;">Summary</h2>
      <div class="panel" style="padding:8px 16px; margin-bottom:40px;">
        <table>
          <thead><tr><th>Pair</th><th>Similarity</th><th>Verdict</th></tr></thead>
          <tbody>{"".join(summary_rows)}</tbody>
        </table>
      </div>

      <h2 style="font-size:18px; margin-bottom:16px;">Clusters</h2>
      <div style="margin-bottom:40px;">{cluster_html}</div>

      <h2 style="font-size:18px; margin-bottom:16px;">Pair details</h2>
      {pair_sections}
    </main>
    """

    return page_shell(title, body)


def report_for_files(paths: Dict[str, str], title: str = "Winnow Report",
                     max_source_bytes: int | None = None) -> str:
    """Analyse {submission_id: path} and render the report. api/main.py runs
    this in a child process it can stop."""
    with warnings.catch_warnings():
        # an invalid escape like '\d' warns on every parse; uploads would flood the log
        warnings.simplefilter("ignore", SyntaxWarning)
        return generate_html_report(run_batch_analysis(paths), title, max_source_bytes)


if __name__ == "__main__":
    import argparse
    import glob

    parser = argparse.ArgumentParser(description="Generate an HTML plagiarism report for a directory of submissions.")
    parser.add_argument("directory")
    parser.add_argument("-o", "--output", default="report.html")
    args = parser.parse_args()

    files = sorted(glob.glob(str(Path(args.directory) / "*.py")))
    paths = {Path(f).stem: f for f in files}
    exit_if_unparseable(files)
    batch = run_batch_analysis(paths)

    html_content = generate_html_report(batch)
    Path(args.output).write_text(html_content, encoding="utf-8")
    print(f"Report written to {args.output}")
