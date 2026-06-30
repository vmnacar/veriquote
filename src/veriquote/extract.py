"""Extract quotes, citations, and cited claims from a draft.

Supported draft formats: Markdown, LaTeX, plain text (parsed as text), and DOCX
(read via python-docx, then parsed as text).

Design notes:
- All regular expressions are linear and bounded (explicit length limits, no
  nested quantifiers over the same class) to avoid catastrophic backtracking
  (ReDoS) on adversarial input.
- A "quote" is a span of quoted text. A "claim" is a sentence that carries at
  least one citation. Quotes inherit the citations of the sentence they sit in.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .models import Citation


@dataclass
class DraftItem:
    kind: str  # "quote" or "claim"
    text: str
    span: tuple[int, int]
    citations: list[str]


# Maximum characters we accept inside a single quote or citation marker. This
# bounds regex work and prevents a single pathological token from dominating.
_MAX_QUOTE_LEN = 1000
_MAX_CITE_INNER = 200

# Direct quotations: straight double quotes, curly double quotes, and guillemets.
# Each alternative forbids its own closing delimiter and newlines, keeping the
# match linear. Minimum 3 inner characters avoids matching stray punctuation.
_QUOTE_RE = re.compile(
    r"\"(?P<q1>[^\"\n]{3,%d})\""
    r"|“(?P<q2>[^”\n]{3,%d})”"
    r"|«(?P<q3>[^»\n]{3,%d})»"
    % (_MAX_QUOTE_LEN, _MAX_QUOTE_LEN, _MAX_QUOTE_LEN)
)

# Pandoc / Markdown citations like [@key], [@key, p. 12], [@a; @b].
_PANDOC_BLOCK_RE = re.compile(r"\[(?P<inner>@[^\]\[]{1,%d})\]" % _MAX_CITE_INNER)
_PANDOC_KEY_RE = re.compile(r"@(?P<key>[A-Za-z0-9_][A-Za-z0-9_:.\-]{0,80})")

# LaTeX citations like \cite{key}, \citep{a,b}, \citet*{key}.
_LATEX_RE = re.compile(
    r"\\(?:cite|citep|citet|citeauthor|citeyear|parencite|textcite)\*?"
    r"(?:\[[^\]]{0,80}\])?\{(?P<keys>[^}]{1,%d})\}" % _MAX_CITE_INNER
)

# Numeric citations like [12] or [3, 4]. Resolved to keys via an optional map.
_NUMERIC_RE = re.compile(r"\[(?P<nums>\d{1,4}(?:\s*,\s*\d{1,4}){0,30})\]")

# A page locator inside a citation marker, e.g. "p. 12", "pp. 3-5".
# The class also accepts U+2013 (en dash), common in printed page ranges.
_LOCATOR_RE = re.compile("\\bpp?\\.?\\s*\\d[\\d–\\-]*", re.IGNORECASE)

# Sentence splitter: break after . ! ? when followed by whitespace and a likely
# sentence start. Bounded and linear.
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?…])[\"”\)\]]?\s+(?=[A-Z0-9\"“(\\\[])")


def read_draft(path: str | Path) -> str:
    """Read a draft file into text based on its extension.

    DOCX is read paragraph by paragraph. Everything else is read as UTF-8 text
    (errors replaced, never raised) so malformed encodings cannot crash a run.
    """
    p = Path(path)
    suffix = p.suffix.lower()
    if suffix == ".docx":
        return _read_docx(p)
    # .md, .markdown, .tex, .txt, and anything else: treat as text.
    return p.read_text(encoding="utf-8", errors="replace")


def _read_docx(path: Path) -> str:
    import docx  # local import: only needed for DOCX drafts

    document = docx.Document(str(path))
    return "\n".join(par.text for par in document.paragraphs)


def extract_citations(
    text: str, numeric_map: dict[int, str] | None = None
) -> list[Citation]:
    """Find all citation markers in the text.

    numeric_map maps a bracket number (e.g. 12) to a citation key, used to
    resolve numeric reference styles. When absent, numeric citations are still
    recorded with a synthetic key of the form ``#<n>`` so they remain visible.
    """
    cites: list[Citation] = []

    for m in _PANDOC_BLOCK_RE.finditer(text):
        inner = m.group("inner")
        locator = _find_locator(inner)
        for km in _PANDOC_KEY_RE.finditer(inner):
            cites.append(
                Citation(key=km.group("key"), raw=m.group(0), span=m.span(), locator=locator)
            )

    for m in _LATEX_RE.finditer(text):
        keys = [k.strip() for k in m.group("keys").split(",") if k.strip()]
        for k in keys:
            if _valid_key(k):
                cites.append(Citation(key=k, raw=m.group(0), span=m.span()))

    for m in _NUMERIC_RE.finditer(text):
        for num_str in m.group("nums").split(","):
            num_str = num_str.strip()
            if not num_str.isdigit():
                continue
            num = int(num_str)
            key = (numeric_map or {}).get(num, f"#{num}")
            cites.append(Citation(key=key, raw=m.group(0), span=m.span()))

    cites.sort(key=lambda c: c.span[0])
    return cites


def extract_quotes(text: str) -> list[tuple[str, tuple[int, int]]]:
    """Return (quote_text, span) for every quoted span in the text."""
    out: list[tuple[str, tuple[int, int]]] = []
    for m in _QUOTE_RE.finditer(text):
        q = m.group("q1") or m.group("q2") or m.group("q3")
        if q and q.strip():
            out.append((q.strip(), m.span()))
    return out


def split_sentences(text: str) -> list[tuple[str, tuple[int, int]]]:
    """Split text into sentences, returning (sentence, span) pairs.

    A pragmatic splitter is enough here: we only need to attribute citations and
    quotes to the sentence that contains them. Spans are character offsets into
    the original text.
    """
    sentences: list[tuple[str, tuple[int, int]]] = []
    start = 0
    for m in _SENT_SPLIT_RE.finditer(text):
        end = m.start() + 1  # include the terminal punctuation
        chunk = text[start:end]
        if chunk.strip():
            sentences.append((chunk.strip(), (start, end)))
        start = m.end()
    tail = text[start:]
    if tail.strip():
        sentences.append((tail.strip(), (start, len(text))))
    return sentences


def extract_items(
    text: str, numeric_map: dict[int, str] | None = None
) -> list[DraftItem]:
    """Extract quotes and cited claims with their attributed citation keys.

    A quote is attributed to the citations of the sentence it falls in. A claim
    is any sentence that contains at least one citation.
    """
    citations = extract_citations(text, numeric_map=numeric_map)
    quotes = extract_quotes(text)
    sentences = split_sentences(text)

    def cites_in(span: tuple[int, int]) -> list[str]:
        lo, hi = span
        keys = [c.key for c in citations if lo <= c.span[0] < hi]
        # Preserve order, drop duplicates.
        seen: set[str] = set()
        ordered: list[str] = []
        for k in keys:
            if k not in seen:
                seen.add(k)
                ordered.append(k)
        return ordered

    items: list[DraftItem] = []

    # Quotes first: attribute each to the citations of its containing sentence.
    for qtext, qspan in quotes:
        sent_span = _containing_sentence(qspan, sentences)
        keys = cites_in(sent_span) if sent_span else []
        items.append(DraftItem("quote", qtext, qspan, keys))

    # Claims: sentences with at least one citation, excluding pure quote spans
    # already represented (a sentence may still be a claim in addition to its
    # quote, because the surrounding paraphrase also needs checking).
    for stext, sspan in sentences:
        keys = cites_in(sspan)
        if keys:
            items.append(DraftItem("claim", stext, sspan, keys))

    items.sort(key=lambda it: it.span[0])
    return items


def _containing_sentence(
    span: tuple[int, int], sentences: list[tuple[str, tuple[int, int]]]
) -> tuple[int, int] | None:
    lo, hi = span
    for _, sspan in sentences:
        if sspan[0] <= lo and hi <= sspan[1] + 1:
            return sspan
    return None


def _find_locator(inner: str) -> str | None:
    m = _LOCATOR_RE.search(inner)
    return m.group(0) if m else None


def _valid_key(key: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_:.\-]{0,80}", key))
