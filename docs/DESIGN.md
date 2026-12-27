---
name: Winnow Design System
colors:
  canvas: '#0b0c0e'
  surface-1: '#131417'
  surface-2: '#191a1e'
  surface-3: '#202126'
  hairline: '#232428'
  hairline-strong: '#2f3036'
  ink: '#f2f1ee'
  body: '#a8a6a0'
  muted: '#726f68'
  primary: '#4c8dff'
  primary-hover: '#6ea1ff'
  on-primary: '#04101f'
  match: '#f5b942'
  match-soft: 'rgba(245, 185, 66, 0.12)'
  verdict-clean: '#4ade80'
  verdict-clean-soft: 'rgba(74, 222, 128, 0.12)'
  verdict-review: '#f5b942'
  verdict-review-soft: 'rgba(245, 185, 66, 0.12)'
  verdict-blatant: '#fb6b6b'
  verdict-blatant-soft: 'rgba(251, 107, 107, 0.12)'
typography:
  display-xl:
    fontFamily: Space Grotesk
    fontSize: 56px
    fontWeight: '700'
    lineHeight: '1.05'
    letterSpacing: -0.02em
  display-lg:
    fontFamily: Space Grotesk
    fontSize: 40px
    fontWeight: '600'
    lineHeight: '1.1'
    letterSpacing: -0.01em
  headline-md:
    fontFamily: Space Grotesk
    fontSize: 24px
    fontWeight: '600'
    lineHeight: '1.25'
  headline-sm:
    fontFamily: Space Grotesk
    fontSize: 18px
    fontWeight: '600'
    lineHeight: '1.3'
  body-md:
    fontFamily: Inter
    fontSize: 16px
    fontWeight: '400'
    lineHeight: '1.6'
  body-sm:
    fontFamily: Inter
    fontSize: 14px
    fontWeight: '400'
    lineHeight: '1.5'
  label-mono:
    fontFamily: JetBrains Mono
    fontSize: 12px
    fontWeight: '500'
    lineHeight: '1.0'
    letterSpacing: 0.08em
  code-block:
    fontFamily: JetBrains Mono
    fontSize: 13px
    fontWeight: '400'
    lineHeight: '1.65'
rounded:
  sm: 4px
  DEFAULT: 6px
  lg: 8px
  xl: 12px
  full: 9999px
spacing:
  base: 4px
  scale: [4, 8, 12, 16, 24, 32, 48, 64, 96]
  container-max: 1160px
  gutter: 24px
  margin-mobile: 16px
  margin-desktop: 64px
---

## Overview

Winnow is named after the first algorithm this product actually
implements — Winnowing, the k-gram fingerprinting method behind MOSS.
That's the governing design principle: nothing in this system decorates
the product, it comes from what the product does. The core visual act of
this tool is showing a human exactly which lines of two files matched,
how confidently, and why — closer to a forensic lab report than a SaaS
dashboard. The audience is programmers and instructors who are inherently
skeptical of confident-looking tools that are wrong; the design has to
earn trust through precision, not polish.

The canvas is a near-black, slightly warm dark (`#0b0c0e`, not a cold
blue-black) with a three-step surface ladder for cards and panels,
separated by hairline borders rather than shadows — depth reads as
tonal layering, the way a well-organized case file reads as layering of
documents, not as drama.

**Two chromatic accents, each with exactly one job, never interchangeable:**

- **Match amber** (`#f5b942`) is the color of marking evidence — used to
  highlight matched source lines in diff views, AND reused for the
  `NEEDS_REVIEW` verdict state. This is deliberate, not a missed
  opportunity for a third color: both mean the same thing, "a human
  should look at this," so they share a color rather than forcing an
  arbitrary distinction.
- **System blue** (`#4c8dff`) does everything else chromatic: primary
  buttons, focus rings, links, the brand mark. It never appears in a
  verdict or a diff highlight, so it always reads as "you can act on
  this" rather than "this is a finding."

`CLEAN` (green) and `BLATANT` (red) complete the verdict vocabulary at
the two ends outside the amber "needs a look" middle state — a
three-color spectrum that mirrors the tool's actual `similarity_score.py`
verdict thresholds (0-15% clean, 15-80% review, 80%+ blatant), not an
arbitrary status-badge palette.

**Key characteristics:**
- Near-black warm canvas (`#0b0c0e`), three-step surface ladder, hairline
  borders — no drop shadows above the base level.
- Exactly two chromatic accents with strictly separated jobs (action vs.
  finding); verdict red/green complete a meaningful 3-state spectrum tied
  to the tool's real thresholds, not a generic status palette.
- Space Grotesk for display type (geometric, has enough presence to
  anchor a headline without competing with dense code below it), Inter
  for body/UI, JetBrains Mono for anything that IS data — code, diffs,
  verdicts, stats. The mono face is never decorative; if it's in mono,
  it's because it's literally output from the pipeline.
- Small, consistent radius (4-8px) — precise, instrument-panel feel.
  Never pill-shaped except verdict badges and the match-amber highlight
  marker, which stay capsule-shaped to read as "tag," not "button."
- The signature moment is the hero: a live two-pane diff panel showing
  real matched-line highlighting with a slow amber scan-line sweep — the
  literal visual of what Winnowing/GST do, not a stock screenshot.

## Colors

- **Canvas & surfaces**: `#0b0c0e` base, stepping up through `#131417`
  (cards), `#191a1e` (elevated panels, modals), `#202126` (hover states,
  the highest tier). Each step is a deliberate, small jump — enough to
  read as "closer to the viewer," never enough to look like a different
  section of the page.
- **Text**: `ink` (`#f2f1ee`, warm off-white — a "printed report" warmth,
  not sterile pure white) for headlines and primary content. `body`
  (`#a8a6a0`) for descriptions and secondary UI text. `muted` (`#726f68`)
  for labels, timestamps, metadata — the equivalent of small print on a
  report.
- **System blue** (`#4c8dff`, hover `#6ea1ff`): every actionable element —
  primary buttons, links, focus rings, the wordmark. `on-primary`
  (`#04101f`) is the near-black text color used on filled blue buttons.
- **Match amber** (`#f5b942`): source-line highlighting in diff views AND
  the `NEEDS_REVIEW` verdict badge. Soft variant (`rgba(245,185,66,0.12)`)
  is the background wash behind highlighted code lines — never full
  opacity behind text, or the code becomes unreadable.
- **Verdict red** (`#fb6b6b`) / **verdict green** (`#4ade80`): `BLATANT`
  and `CLEAN` respectively. Soft (12% opacity) variants back their
  badges; full-strength only for the badge text/icon itself.
- **Hairlines**: `#232428` for standard borders, `#2f3036` for a
  slightly-brighter hover/active state on cards — brightening a border
  on interaction, never adding a shadow.

## Typography

Three-family strategy, each with one job:

- **Space Grotesk** (display-xl, display-lg, headline-md, headline-sm):
  geometric sans with enough character to anchor a page, restrained
  enough not to fight with monospace code sitting right next to it.
  Negative tracking at the largest sizes only (-0.02em at 56px, tapering
  to 0 by body text) — confidence at the top of the hierarchy, neutrality
  everywhere else.
- **Inter** (body-md, body-sm): the actual reading and UI-control face —
  descriptions, form labels, table cells, button text. Never bold for
  emphasis; use `ink` vs `body` vs `muted` color contrast instead, the
  same discipline a good technical report uses (weight signals structure,
  not importance).
- **JetBrains Mono** (label-mono, code-block): reserved exclusively for
  things that ARE data — verdict badges, similarity percentages, source
  code panels, function names, file paths, stat callouts like "27/34
  tests passing" or "benchmarked against JPlag v5.1.0." If a human wrote
  the sentence, it's Inter. If the pipeline produced the value, it's
  JetBrains Mono. This distinction is load-bearing, not a style
  preference — it's how a user's eye tells "the tool's finding" apart
  from "the tool's explanation" at a glance.

## Layout & Spacing

- **Grid**: 12-column desktop, content capped at `1160px` so long
  identifier names and diff lines don't stretch into unreadable line
  lengths — narrower than a typical marketing site's 1200px+, because
  this product's actual content (code, tables) benefits from a tighter
  column more than prose would.
- **Rhythm**: 4px base scale (4, 8, 12, 16, 24, 32, 48, 64, 96).
  Section-level spacing on marketing/landing views uses the top of the
  scale (64-96px); in-product views (the report, the upload flow) stay
  tighter (16-32px) since density is a feature there, not a flaw — an
  instructor scanning 30 pairwise comparisons needs rows, not air.
- **Reflow**: the two-pane diff view is the one component that needs a
  real mobile strategy — it stacks vertically (file A above file B)
  rather than attempting a horizontal-scroll two-column squeeze, since
  reading two truncated code panels side-by-side on a phone defeats the
  entire point of the comparison.

## Elevation & Depth

Tonal layering + hairline borders only, no shadows above the base
surface — matches the "case file" metaphor: documents in a folder are
distinguished by being on top, not by casting light. The one exception:
a genuinely floating element (a tooltip, a dropdown menu) gets a single
soft, low-opacity shadow (`0 8px 24px rgba(0,0,0,0.4)`) since those
elements really are outside the normal stacking order and should read
that way.

## Shapes

- **Buttons, inputs, cards**: 6px radius (`rounded.DEFAULT`) — precise
  without being sharp-edged austere.
- **Verdict badges & the match-highlight marker**: fully rounded
  (capsule) — the one place pill shapes belong, because these are tags
  labeling a finding, not controls performing an action.
- **Diff/code panels**: 8px radius (`rounded.lg`), slightly softer than
  small UI elements since these are large content containers, not
  controls.
- **Cluster-ring visualization** (Union-Find plagiarism rings): rendered
  as literal connected-node graphics, not cards — this is the one place
  the shape language breaks from rectangles entirely, because the
  underlying data structure (a graph) deserves to look like one.

## Components

- **Verdict badge**: `label-mono` text, uppercase, capsule shape, soft
  background at 12% of the verdict color, full-strength text/icon color.
  `CLEAN` / `NEEDS_REVIEW` / `BLATANT` — exactly the three states
  `scoring/similarity_score.py` already produces; the UI must never
  invent a fourth state or soften the wording ("possible match" instead
  of the tool's real "NEEDS_REVIEW") — the badge says what the pipeline
  actually concluded.
- **Similarity score**: large `label-mono` numeral (headline-sm scale),
  always paired with its verdict badge — a percentage alone is
  meaningless without the threshold context, so the two are never
  separated in any layout.
- **Diff panel**: two source-code columns, `code-block` typography, line
  numbers in `muted`, matched lines get the `match-soft` background wash
  with a 2px `match` left-border accent — never a full-line background
  at full opacity, since the code must stay legible while flagged.
- **Upload dropzone**: `surface-1` background, `hairline` dashed border
  that shifts to `primary` solid on drag-over — the only place in the
  system a border changes color rather than just brightness, reserved
  for this one active-state moment so it stays meaningful.
- **Cluster ring graph**: nodes are small `surface-2` circles with `ink`
  initials/labels, edges are 1px lines in `match` when the edge crossed
  the review threshold — literally visualizing the Union-Find structure
  the backend already computes, not a decorative network illustration.
- **Stat callouts** (e.g. "Benchmarked against real JPlag v5.1.0", "27/34
  tests passing", "3 of 4 obfuscation attacks solved"): `label-mono`,
  small `verdict-clean` dot prefix, `surface-1` pill background — used
  exclusively for claims that are actually true and actually tested,
  per this project's own standing rule (see `.claude/CLAUDE.md`) against
  overclaiming. If a stat callout can't be traced to a real test or
  benchmark in the repo, it doesn't get to be a stat callout.
- **Navigation**: sticky, `canvas`-tinted with `backdrop-filter: blur(12px)`
  at 80% opacity, `hairline` bottom border — present but quiet, since
  the actual content (the report, the diff) is always the point.
