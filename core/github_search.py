"""
GitHub code search client.

============================= HONEST SCOPE NOTE =============================
Confirmed empirically during development (not assumed from docs):
  - Unauthenticated requests: shared 60/hour rate limit across this
    sandbox's IP, already exhausted by two test calls. Unusable in practice.
  - Authenticated requests (personal access token): 10 requests/minute
    for the code search endpoint specifically. This means a single-file
    check can realistically run 3-5 queries, not an exhaustive search.
  - GitHub's code search index covers PUBLIC repositories' default
    branches, files under 384KB. This is "public GitHub," not "the
    internet" and not "academic papers" -- see the conversation that led
    to this feature for why that distinction matters.

This client REQUIRES a token (set as GITHUB_TOKEN in the environment) to
do anything useful. Without one, it returns a clear "not configured"
result rather than attempting a call that GitHub will just reject.
===============================================================================
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from typing import List, Optional

import urllib.error
import urllib.request
import urllib.parse
import json

logger = logging.getLogger(__name__)
_pace_lock = threading.Lock()
_last_call = float("-inf")  # time.monotonic() of the last search, for search_fragments' pacing


@dataclass
class GitHubMatch:
    repo: str
    path: str
    html_url: str


@dataclass
class FragmentSearchResult:
    fragment_text: str
    matches: List[GitHubMatch]
    error: Optional[str] = None


def _get_token() -> Optional[str]:
    return os.environ.get("GITHUB_TOKEN")


def is_configured() -> bool:
    return _get_token() is not None


def search_fragment(fragment_text: str, language: str = "python", max_results: int = 3) -> FragmentSearchResult:
    """
    Search GitHub's public code index for an exact match of `fragment_text`.
    Returns matches with a direct link to the source, or a clear error if
    the token is missing / rate-limited / the request otherwise fails --
    never silently returns an empty result that looks like "no matches
    found" when it actually means "couldn't check."
    """
    token = _get_token()
    if not token:
        return FragmentSearchResult(fragment_text, [], error="GITHUB_TOKEN not configured -- public source check is disabled")

    query = f'"{fragment_text}" language:{language}'
    url = "https://api.github.com/search/code?" + urllib.parse.urlencode({"q": query, "per_page": max_results})

    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "winnow-plagiarism-detector",
        },
    )

    # The error text is shown to whoever uploaded the file, so it is a fixed message; the details go to the log.
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return FragmentSearchResult(fragment_text, [], error="Rate limited by GitHub (10 req/min for code search) -- try again shortly")
        try:
            detail = e.read(200)
        except Exception:  # the error body can fail to arrive too
            detail = b""
        logger.warning("GitHub code search returned %s: %s", e.code, detail)
        if e.code == 401:
            return FragmentSearchResult(fragment_text, [], error="GitHub rejected the server's token")
        return FragmentSearchResult(fragment_text, [], error=f"GitHub returned an error (HTTP {e.code})")
    except Exception as exc:
        # Not the exception's text or traceback: a token with a newline in it makes urllib raise
        # ValueError("Invalid header value b'Bearer <token>...'"), which would put it in the log.
        reason = f": {exc.reason}" if isinstance(exc, urllib.error.URLError) else ""
        logger.error("GitHub code search failed (%s%s)", type(exc).__name__, reason)
        return FragmentSearchResult(fragment_text, [], error="Couldn't reach GitHub")

    matches = [
        GitHubMatch(repo=item["repository"]["full_name"], path=item["path"], html_url=item["html_url"])
        for item in data.get("items", [])
    ]
    return FragmentSearchResult(fragment_text, matches)


def search_fragments(fragments: List[str], language: str = "python", pause_seconds: float = 6.5) -> List[FragmentSearchResult]:
    """
    Search multiple fragments sequentially, pausing between requests to
    stay under the 10/min limit (6.5s gives real headroom rather than
    cutting it exactly to 6s). This is deliberately sequential and slow
    -- there is no way to safely parallelize against a 10/min budget.
    """
    global _last_call
    results = []
    for fragment in fragments:
        # Paced across every caller in the process, not just within this call:
        # concurrent checks share one token and one 10/min budget.
        with _pace_lock:
            time.sleep(max(0.0, _last_call + pause_seconds - time.monotonic()))
            try:
                results.append(search_fragment(fragment, language))
            finally:
                _last_call = time.monotonic()
    return results


if __name__ == "__main__":
    import sys
    if not is_configured():
        print("GITHUB_TOKEN not set -- set it in your environment to test this live.")
        sys.exit(1)
    result = search_fragment(sys.argv[1] if len(sys.argv) > 1 else "def quicksort(arr):")
    if result.error:
        print(f"Error: {result.error}")
    else:
        for m in result.matches:
            print(f"{m.repo}/{m.path} -> {m.html_url}")
