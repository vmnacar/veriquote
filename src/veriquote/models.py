"""Core data models for VeriQuote.

These are plain dataclasses with no behavior beyond simple derived helpers, so
they serialize cleanly to JSON and are easy to test. Keeping the domain model
separate from extraction, matching, and reporting keeps each layer small.
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class Verdict(str, Enum):
    """Result of checking one quote or claim against its cited source.

    GREEN      the quote or claim is supported by the cited source.
    YELLOW     a partial or approximate match was found (review recommended).
    RED        no adequate support was found in the cited source.
    UNRESOLVED the cited source could not be located, so no check was possible.
    """

    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"
    UNRESOLVED = "unresolved"


class ItemKind(str, Enum):
    QUOTE = "quote"
    CLAIM = "claim"


@dataclass
class Page:
    """One page of a source document."""

    number: int
    text: str


@dataclass
class SourceDoc:
    """A resolved source document split into pages.

    Plain text sources are represented as a single page numbered 1.
    """

    key: str
    path: str
    pages: list[Page] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n".join(p.text for p in self.pages)


@dataclass
class Citation:
    """A citation marker found in the draft."""

    key: str
    raw: str
    span: tuple[int, int]
    locator: Optional[str] = None  # e.g. "p. 12" when present in the marker


@dataclass
class Match:
    """The best supporting passage found for a quote or claim in a source."""

    source_key: str
    score: float  # 0..100, higher means stronger support
    page: Optional[int]
    snippet: str


@dataclass
class ItemResult:
    """The verification outcome for a single quote or claim."""

    kind: ItemKind
    text: str
    span: tuple[int, int]
    citations: list[str]
    verdict: Verdict
    best_match: Optional[Match] = None
    note: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        d["kind"] = self.kind.value
        d["verdict"] = self.verdict.value
        return d


@dataclass
class Report:
    """A full verification report over one draft."""

    draft_path: str
    backend: str
    items: list[ItemResult] = field(default_factory=list)

    @property
    def summary(self) -> dict:
        """Counts of verdicts, overall and split by item kind."""
        out: dict = {
            "total": len(self.items),
            "by_verdict": {v.value: 0 for v in Verdict},
            "by_kind": {
                ItemKind.QUOTE.value: {v.value: 0 for v in Verdict},
                ItemKind.CLAIM.value: {v.value: 0 for v in Verdict},
            },
        }
        for it in self.items:
            out["by_verdict"][it.verdict.value] += 1
            out["by_kind"][it.kind.value][it.verdict.value] += 1
        return out

    @property
    def has_problems(self) -> bool:
        """True if any item is RED (unsupported) or UNRESOLVED."""
        return any(
            it.verdict in (Verdict.RED, Verdict.UNRESOLVED) for it in self.items
        )

    @property
    def red_count(self) -> int:
        return sum(1 for it in self.items if it.verdict is Verdict.RED)

    def to_dict(self) -> dict:
        return {
            "draft_path": self.draft_path,
            "backend": self.backend,
            "summary": self.summary,
            "items": [it.to_dict() for it in self.items],
        }
