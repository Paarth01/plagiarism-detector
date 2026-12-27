"""
Shared CSS implementing docs/DESIGN.md's "Winnow" design system.

Single source of truth so api/main.py's upload page and
reports/html_report.py's report page never drift from each other or from
the spec. Every color/type/spacing value here should trace back to
docs/DESIGN.md's frontmatter — if you're tempted to add a one-off hex value
in a page template, it belongs here instead, named and justified.
"""

FONT_IMPORTS = """<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;600;700&family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">"""

BASE_CSS = """
:root {
  --canvas: #0b0c0e;
  --surface-1: #131417;
  --surface-2: #191a1e;
  --surface-3: #202126;
  --hairline: #232428;
  --hairline-strong: #2f3036;
  --ink: #f2f1ee;
  --body: #a8a6a0;
  --muted: #726f68;
  --primary: #4c8dff;
  --primary-hover: #6ea1ff;
  --on-primary: #04101f;
  --match: #f5b942;
  --match-soft: rgba(245, 185, 66, 0.12);
  --verdict-clean: #4ade80;
  --verdict-clean-soft: rgba(74, 222, 128, 0.12);
  --verdict-review: #f5b942;
  --verdict-review-soft: rgba(245, 185, 66, 0.12);
  --verdict-blatant: #fb6b6b;
  --verdict-blatant-soft: rgba(251, 107, 107, 0.12);

  --font-display: 'Space Grotesk', sans-serif;
  --font-body: 'Inter', sans-serif;
  --font-mono: 'JetBrains Mono', monospace;

  --r-sm: 4px;
  --r: 6px;
  --r-lg: 8px;
  --r-xl: 12px;
  --r-full: 9999px;
}

* { box-sizing: border-box; }

body {
  background: var(--canvas);
  color: var(--ink);
  font-family: var(--font-body);
  margin: 0;
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
}

h1, h2, h3, h4 { font-family: var(--font-display); margin: 0; color: var(--ink); }

a { color: var(--primary); text-decoration: none; }
a:hover { color: var(--primary-hover); }

code, .mono { font-family: var(--font-mono); }

/* ---- Nav ---- */
.nav {
  position: sticky; top: 0; z-index: 50;
  display: flex; align-items: center; justify-content: space-between;
  padding: 16px 24px;
  background: rgba(11, 12, 14, 0.8);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--hairline);
}
.nav .wordmark {
  font-family: var(--font-display); font-weight: 700; font-size: 18px;
  color: var(--ink); display: flex; align-items: center; gap: 8px;
}
.nav .wordmark .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--match); }

/* ---- Verdict badge ---- */
.verdict-badge {
  display: inline-flex; align-items: center; gap: 6px;
  font-family: var(--font-mono); font-size: 12px; font-weight: 500;
  letter-spacing: 0.08em; text-transform: uppercase;
  padding: 4px 12px; border-radius: var(--r-full);
}
.verdict-badge.clean { background: var(--verdict-clean-soft); color: var(--verdict-clean); }
.verdict-badge.review { background: var(--verdict-review-soft); color: var(--verdict-review); }
.verdict-badge.blatant { background: var(--verdict-blatant-soft); color: var(--verdict-blatant); }

/* ---- Stat callout ---- */
.stat-callout {
  display: inline-flex; align-items: center; gap: 8px;
  font-family: var(--font-mono); font-size: 12px;
  padding: 6px 14px; border-radius: var(--r-full);
  background: var(--surface-1); border: 1px solid var(--hairline);
  color: var(--body);
}
.stat-callout .dot { width: 6px; height: 6px; border-radius: 50%; background: var(--verdict-clean); flex-shrink: 0; }

/* ---- Buttons ---- */
.btn {
  font-family: var(--font-body); font-weight: 600; font-size: 14px;
  padding: 10px 20px; border-radius: var(--r);
  border: 1px solid transparent; cursor: pointer;
  display: inline-flex; align-items: center; gap: 8px;
  transition: all 0.15s ease;
}
.btn-primary { background: var(--primary); color: var(--on-primary); }
.btn-primary:hover:not(:disabled) { background: var(--primary-hover); }
.btn-primary:disabled { background: var(--surface-3); color: var(--muted); cursor: not-allowed; }
.btn-ghost { background: transparent; border-color: var(--hairline); color: var(--ink); }
.btn-ghost:hover { border-color: var(--hairline-strong); background: var(--surface-1); }

/* ---- Cards / panels ---- */
.panel {
  background: var(--surface-1);
  border: 1px solid var(--hairline);
  border-radius: var(--r-lg);
}
.panel:hover { border-color: var(--hairline-strong); }

/* ---- Diff / code panel ---- */
.code-panel {
  background: var(--surface-1);
  border: 1px solid var(--hairline);
  border-radius: var(--r-lg);
  font-family: var(--font-mono); font-size: 13px; line-height: 1.65;
  overflow-x: auto;
}
.code-panel .line { padding: 1px 12px; white-space: pre; display: flex; }
.code-panel .line.matched {
  background: var(--match-soft);
  border-left: 2px solid var(--match);
  padding-left: 10px;
}
.code-panel .ln { display: inline-block; width: 2.5rem; color: var(--muted); user-select: none; flex-shrink: 0; }

/* ---- Table ---- */
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 10px 14px; border-bottom: 1px solid var(--hairline); }
th { color: var(--muted); font-weight: 500; font-family: var(--font-mono); font-size: 11px; letter-spacing: 0.05em; text-transform: uppercase; }
tr:hover td { background: var(--surface-1); }

/* ---- Similarity score ---- */
.score {
  font-family: var(--font-mono); font-weight: 500; font-size: 18px; color: var(--ink);
}
"""


def page_shell(title: str, body: str, extra_head: str = "") -> str:
    """Wrap body content in the shared HTML shell -- fonts, base CSS, meta tags."""
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
{FONT_IMPORTS}
<style>{BASE_CSS}</style>
{extra_head}
</head>
<body>
{body}
</body>
</html>"""
