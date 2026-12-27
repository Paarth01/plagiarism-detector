"""
Single-file public-source check: the orchestration layer tying
core/fragment_extraction.py and core/github_search.py together.

This is a DIFFERENT feature from scoring/batch_analysis.py's peer-to-peer
comparison -- deliberately named and routed separately (see api/main.py's
/check-public-source endpoint) rather than folded into /analyze, because
they answer different questions:
  - /analyze: "did these submissions copy from each other?"
  - /check-public-source: "does this one file match public GitHub code?"
Conflating them would misrepresent what either check actually covers.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List

sys.path.insert(0, str(Path(__file__).parent.parent / "core"))

from fragment_extraction import extract_search_fragments, Fragment  # noqa: E402
from github_search import search_fragments, FragmentSearchResult, is_configured  # noqa: E402
from ast_utils import read_source  # noqa: E402


@dataclass
class PublicSourceCheckResult:
    configured: bool
    fragments_checked: List[Fragment]
    search_results: List[FragmentSearchResult]
    total_matches: int


def check_public_source(file_path: str, max_fragments: int = 5) -> PublicSourceCheckResult:
    source = read_source(file_path)

    if not is_configured():
        return PublicSourceCheckResult(configured=False, fragments_checked=[], search_results=[], total_matches=0)

    fragments = extract_search_fragments(source, max_fragments=max_fragments)
    if not fragments:
        return PublicSourceCheckResult(configured=True, fragments_checked=[], search_results=[], total_matches=0)

    results = search_fragments([f.text for f in fragments])
    total = sum(len(r.matches) for r in results)

    return PublicSourceCheckResult(
        configured=True,
        fragments_checked=fragments,
        search_results=results,
        total_matches=total,
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Check a single file against public GitHub source code.")
    parser.add_argument("file")
    args = parser.parse_args()

    result = check_public_source(args.file)
    if not result.configured:
        print("GITHUB_TOKEN not set -- this check is disabled. See core/github_search.py's module docstring.")
    else:
        print(f"Checked {len(result.fragments_checked)} fragments, {result.total_matches} public matches found.\n")
        for frag, res in zip(result.fragments_checked, result.search_results):
            print(f"L{frag.line_number}: {frag.text[:60]}")
            if res.error:
                print(f"  -> {res.error}")
            for m in res.matches:
                print(f"  -> {m.repo}/{m.path}")
