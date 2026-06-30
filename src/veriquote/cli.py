"""Command line interface for VeriQuote."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

import typer

from . import __version__
from .backends import EmbeddingBackend, FuzzyBackend, OllamaBackend, get_backend
from .config import Config, load_config
from .report import render_html, render_json, render_markdown
from .pipeline import verify_draft
from .sources import SourceResolver, numeric_map_from_keys, parse_bibtex_keys

app = typer.Typer(
    add_completion=False,
    help="Verify that quotes and cited claims in a draft are supported by their sources.",
)


def _parse_map(entries: list[str]) -> dict[str, str]:
    """Parse repeated --map key=path options into a dict, with clear errors."""
    out: dict[str, str] = {}
    for entry in entries:
        if "=" not in entry:
            raise typer.BadParameter(f"--map entry must be key=path, got {entry!r}")
        key, _, path = entry.partition("=")
        key = key.strip()
        path = path.strip()
        if not key or not path:
            raise typer.BadParameter(f"--map entry must be key=path, got {entry!r}")
        out[key] = path
    return out


@app.command()
def check(
    draft: Path = typer.Argument(..., help="Draft file (.md, .tex, .docx, or .txt)."),
    sources: list[Path] = typer.Option(
        [], "--sources", "-s", help="Directory of source files. May be repeated."
    ),
    map_: list[str] = typer.Option(
        [], "--map", help="Explicit key=path mapping. May be repeated."
    ),
    bib: Optional[Path] = typer.Option(
        None, "--bib", help="BibTeX file, used to resolve numeric citations by order."
    ),
    base: list[Path] = typer.Option(
        [], "--base", help="Extra allowed root directory for source paths. May be repeated."
    ),
    backend: Optional[str] = typer.Option(
        None, "--backend", help="Claim backend: fuzzy (default), embedding, or ollama."
    ),
    model: Optional[str] = typer.Option(None, "--model", help="Model name for the ollama backend."),
    config_file: Optional[Path] = typer.Option(
        None, "--config", help="TOML config file with a [veriquote] table."
    ),
    out_html: Optional[Path] = typer.Option(None, "--out", help="Write an HTML report here."),
    out_md: Optional[Path] = typer.Option(None, "--md", help="Write a Markdown report here."),
    out_json: Optional[Path] = typer.Option(None, "--json", help="Write a JSON report here."),
    max_file_mb: Optional[int] = typer.Option(
        None, "--max-file-mb", help="Reject drafts or sources larger than this many MB."
    ),
    fail_on_red: bool = typer.Option(
        False, "--fail-on-red", help="Exit with code 2 if any item is unsupported."
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Suppress the summary on stdout."),
) -> None:
    """Check a draft against its cited sources and write report(s)."""
    try:
        config = load_config(config_file)
    except (FileNotFoundError, ValueError) as exc:
        raise typer.BadParameter(str(exc))

    overrides = {}
    if backend is not None:
        overrides["backend"] = backend
    if model is not None:
        overrides["model"] = model
    if max_file_mb is not None:
        overrides["max_file_mb"] = max_file_mb
    if overrides:
        from dataclasses import replace

        try:
            config = replace(config, **overrides).validated()
        except ValueError as exc:
            raise typer.BadParameter(str(exc))

    if not draft.is_file():
        raise typer.BadParameter(f"draft not found: {draft}")

    # Allowed roots default to the source directories; --base can add more.
    base_dirs = [str(s) for s in sources] + [str(b) for b in base]
    if not base_dirs:
        # No sources directory given: allow the draft's own folder so --map paths
        # next to the draft resolve, but nothing wider.
        base_dirs = [str(draft.resolve().parent)]

    try:
        resolver = SourceResolver(base_dirs, explicit_map=_parse_map(map_))
    except (ValueError, NotADirectoryError) as exc:
        raise typer.BadParameter(str(exc))

    numeric_map = None
    if bib is not None:
        if not bib.is_file():
            raise typer.BadParameter(f"bib file not found: {bib}")
        numeric_map = numeric_map_from_keys(parse_bibtex_keys(bib))

    try:
        report, warnings = verify_draft(draft, resolver, config, numeric_map=numeric_map)
    except (FileNotFoundError, ValueError) as exc:
        typer.secho(f"error: {exc}", fg=typer.colors.RED, err=True)
        raise typer.Exit(code=1)

    for w in warnings:
        typer.secho(f"warning: {w}", fg=typer.colors.YELLOW, err=True)

    wrote_file = False
    if out_html is not None:
        _safe_write(out_html, render_html(report))
        wrote_file = True
    if out_md is not None:
        _safe_write(out_md, render_markdown(report))
        wrote_file = True
    if out_json is not None:
        _safe_write(out_json, render_json(report))
        wrote_file = True

    if not quiet:
        if not wrote_file:
            # With no output file requested, print the JSON report to stdout so the
            # command is still useful in a pipeline.
            typer.echo(render_json(report))
        else:
            _print_summary(report)

    if fail_on_red and report.red_count > 0:
        raise typer.Exit(code=2)


@app.command()
def backends(
    ollama_host: Optional[str] = typer.Option(None, "--ollama-host"),
) -> None:
    """Show which claim backends are available on this machine."""
    cfg = load_config()
    if ollama_host:
        from dataclasses import replace

        cfg = replace(cfg, ollama_host=ollama_host)

    fuzzy = FuzzyBackend()
    typer.echo(f"fuzzy      : {'available' if fuzzy.available() else 'unavailable'} (default, offline)")

    emb = EmbeddingBackend()
    typer.echo(f"embedding  : {'available' if emb.available() else 'unavailable'} (needs the semantic extra)")

    try:
        oll = OllamaBackend(cfg.ollama_host, cfg.model, cfg.ollama_timeout)
        status = "available" if oll.available() else f"unreachable at {cfg.ollama_host}"
    except ValueError as exc:
        status = f"misconfigured ({exc})"
    typer.echo(f"ollama     : {status} (local LLM, optional)")


@app.command()
def version() -> None:
    """Print the VeriQuote version."""
    typer.echo(__version__)


def _print_summary(report) -> None:
    s = report.summary
    bv = s["by_verdict"]
    typer.echo(
        f"{s['total']} items checked  "
        f"supported={bv['green']} review={bv['yellow']} "
        f"unsupported={bv['red']} unresolved={bv['unresolved']}"
    )


def _safe_write(path: Path, content: str) -> None:
    """Write text to a file, creating parent directories as needed."""
    path = Path(path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
