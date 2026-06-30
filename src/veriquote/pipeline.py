"""Orchestrate the full verification: draft in, report out."""

from __future__ import annotations

from pathlib import Path

from .backends import Backend, get_backend
from .config import Config
from .extract import DraftItem, extract_items, read_draft
from .match import best_claim_match, best_quote_match
from .models import ItemKind, ItemResult, Match, Report, SourceDoc, Verdict
from .pdf import load_source
from .sources import SourceResolver


def verify_draft(
    draft_path: str | Path,
    resolver: SourceResolver,
    config: Config,
    numeric_map: dict[int, str] | None = None,
    backend: Backend | None = None,
) -> tuple[Report, list[str]]:
    """Verify a draft against its cited sources.

    Returns the report plus a list of non fatal warnings (for example, an
    optional backend that was unavailable and fell back to fuzzy).
    """
    config = config.validated()
    warnings: list[str] = []

    if backend is None:
        backend, warn = get_backend(config)
        if warn:
            warnings.append(warn)

    draft_path = Path(draft_path)
    _check_size(draft_path, config.max_file_bytes)
    text = read_draft(draft_path)

    items = extract_items(text, numeric_map=numeric_map)
    if len(items) > config.max_items:
        warnings.append(
            f"draft has {len(items)} items, truncating to the limit of {config.max_items}"
        )
        items = items[: config.max_items]

    # Cache loaded sources so each PDF is parsed at most once per run.
    cache: dict[str, SourceDoc | None] = {}

    report = Report(draft_path=str(draft_path), backend=backend.name)
    for item in items:
        result = _verify_item(item, resolver, config, backend, cache, warnings)
        report.items.append(result)
    return report, warnings


def _verify_item(
    item: DraftItem,
    resolver: SourceResolver,
    config: Config,
    backend: Backend,
    cache: dict[str, SourceDoc | None],
    warnings: list[str],
) -> ItemResult:
    kind = ItemKind.QUOTE if item.kind == "quote" else ItemKind.CLAIM

    sources = [s for s in (_get_source(k, resolver, config, cache, warnings) for k in item.citations) if s]
    if not item.citations or not sources:
        note = "no citation" if not item.citations else "cited source could not be resolved"
        return ItemResult(
            kind=kind,
            text=item.text,
            span=item.span,
            citations=item.citations,
            verdict=Verdict.UNRESOLVED,
            best_match=None,
            note=note,
        )

    # Score against every cited source; a quote or claim is supported if any one
    # of its sources supports it. Keep the strongest match for display.
    best: Match | None = None
    for src in sources:
        if kind is ItemKind.QUOTE:
            m = best_quote_match(item.text, src)
        else:
            m = best_claim_match(item.text, src, backend, config)
        if best is None or m.score > best.score:
            best = m

    verdict = _verdict_for(kind, best.score if best else 0.0, config)
    return ItemResult(
        kind=kind,
        text=item.text,
        span=item.span,
        citations=item.citations,
        verdict=verdict,
        best_match=best,
    )


def _verdict_for(kind: ItemKind, score: float, config: Config) -> Verdict:
    if kind is ItemKind.QUOTE:
        if score >= config.quote_green:
            return Verdict.GREEN
        if score >= config.quote_yellow:
            return Verdict.YELLOW
        return Verdict.RED
    if score >= config.claim_green:
        return Verdict.GREEN
    if score >= config.claim_yellow:
        return Verdict.YELLOW
    return Verdict.RED


def _get_source(
    key: str,
    resolver: SourceResolver,
    config: Config,
    cache: dict[str, SourceDoc | None],
    warnings: list[str],
) -> SourceDoc | None:
    if key in cache:
        return cache[key]
    path = resolver.resolve(key)
    if path is None:
        cache[key] = None
        return None
    try:
        doc = load_source(key, path, config.max_file_bytes)
    except (ValueError, FileNotFoundError, OSError) as exc:
        warnings.append(f"could not load source for {key!r}: {exc}")
        cache[key] = None
        return None
    cache[key] = doc
    return doc


def _check_size(path: Path, max_bytes: int) -> None:
    if not path.is_file():
        raise FileNotFoundError(f"draft not found: {path}")
    size = path.stat().st_size
    if size > max_bytes:
        raise ValueError(
            f"draft is {size} bytes, larger than the limit of {max_bytes} bytes"
        )
