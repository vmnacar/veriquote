"""Shared pytest fixtures for VeriQuote.

A small PDF source is generated with PyMuPDF so tests exercise the real PDF code
path without needing any checked in binary fixtures.
"""

from __future__ import annotations

from pathlib import Path

import pytest

SOURCE_PAGE_LINES = [
    "Climate adaptation requires local knowledge and sustained funding.",
    "Community led programs outperform top down mandates in arid regions, the authors argue.",
    "Monitoring and evaluation remain weak across most surveyed projects.",
]

DRAFT_MD = """# Findings

As the study reports, "community led programs outperform top down mandates" in arid regions [@smith2020].

Community led programs outperform top down mandates in arid regions, the authors conclude [@smith2020].

The paper allegedly shows that "quantum teleportation cured all diseases" overnight [@smith2020].

Quantum teleportation cured every disease by Tuesday, the report states [@smith2020].

A separate point cites a source that does not exist in our library [@ghost1999].
"""


def write_pdf(path: Path, pages: list[list[str]]) -> None:
    """Write a simple text PDF with the given pages (each a list of lines)."""
    import fitz

    doc = fitz.open()
    for lines in pages:
        page = doc.new_page()
        y = 72.0
        for line in lines:
            page.insert_text((72.0, y), line, fontsize=11)
            y += 18.0
    doc.save(str(path))
    doc.close()


@pytest.fixture
def sources_dir(tmp_path: Path) -> Path:
    d = tmp_path / "sources"
    d.mkdir()
    write_pdf(d / "smith2020.pdf", [SOURCE_PAGE_LINES])
    # A plain text source too, to cover the text loader.
    (d / "jones2019.txt").write_text(
        "Open data improves reproducibility in field research.", encoding="utf-8"
    )
    return d


@pytest.fixture
def draft_file(tmp_path: Path) -> Path:
    p = tmp_path / "draft.md"
    p.write_text(DRAFT_MD, encoding="utf-8")
    return p
