"""Match quotes and claims against source documents.

Quotes are checked with fuzzy alignment to find the best matching substring in a
source (and the page it sits on). Claims are checked by sliding a window over the
source, scoring each window with the selected backend, and keeping the best.
"""

from __future__ import annotations

from rapidfuzz import fuzz

from .backends import Backend
from .config import Config
from .models import Match, SourceDoc


def best_quote_match(quote: str, source: SourceDoc) -> Match:
    """Find the best matching passage for a verbatim quote within a source.

    Returns the page with the highest partial ratio and the aligned snippet from
    that page, so the user can see exactly what was matched and where.
    """
    best_score = -1.0
    best_page = None
    best_snippet = ""
    for page in source.pages:
        if not page.text:
            continue
        # Match case insensitively. str.lower preserves length, so the alignment
        # offsets below remain valid indices into the original page text.
        score = fuzz.partial_ratio(quote, page.text, processor=str.lower)
        # partial_ratio_alignment locates where the quote best aligns in the page.
        alignment = fuzz.partial_ratio_alignment(quote, page.text, processor=str.lower)
        if alignment is None:
            snippet = page.text[:160]
        else:
            snippet = page.text[alignment.dest_start : alignment.dest_end].strip()
        if score > best_score:
            best_score = score
            best_page = page.number
            best_snippet = snippet
    return Match(
        source_key=source.key,
        score=float(max(best_score, 0.0)),
        page=best_page,
        snippet=_clip(best_snippet, 240),
    )


def best_claim_match(
    claim: str, source: SourceDoc, backend: Backend, config: Config
) -> Match:
    """Find the best supporting window for a claim within a source."""
    best_score = -1.0
    best_page = None
    best_snippet = ""
    for page in source.pages:
        for window, _offset in _windows(page.text, config.window_chars):
            score = backend.score_claim(claim, window) * 100.0
            if score > best_score:
                best_score = score
                best_page = page.number
                best_snippet = window
    return Match(
        source_key=source.key,
        score=float(max(best_score, 0.0)),
        page=best_page,
        snippet=_clip(best_snippet.strip(), 240),
    )


def _windows(text: str, size: int):
    """Yield overlapping (window, offset) chunks of ``text``.

    Windows overlap by half their size so a claim spanning a boundary is still
    captured in at least one window.
    """
    if not text:
        return
    step = max(1, size // 2)
    n = len(text)
    if n <= size:
        yield text, 0
        return
    for start in range(0, n, step):
        chunk = text[start : start + size]
        if chunk:
            yield chunk, start
        if start + size >= n:
            break


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"
