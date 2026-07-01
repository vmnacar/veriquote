"""Load source documents (PDF or text) into the SourceDoc page model.

PDF text is extracted with PyMuPDF (fitz). Plain text and Markdown sources are
loaded as a single page. A configurable byte ceiling guards against very large
or hostile files.
"""

from __future__ import annotations

from pathlib import Path

from .models import Page, SourceDoc

_TEXT_SUFFIXES = {".txt", ".md", ".markdown", ".text"}
_PDF_SUFFIXES = {".pdf"}


def load_source(key: str, path: str | Path, max_bytes: int) -> SourceDoc:
    """Load a single source document.

    Raises ValueError if the file is larger than ``max_bytes`` or has an
    unsupported extension. The caller is expected to have already validated that
    the path is within an allowed base directory (see sources.SourceResolver).
    """
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"source not found: {p}")
    size = p.stat().st_size
    if size > max_bytes:
        raise ValueError(
            f"source {p.name} is {size} bytes, larger than the limit of {max_bytes} bytes"
        )

    suffix = p.suffix.lower()
    if suffix in _PDF_SUFFIXES:
        pages = _load_pdf_pages(p)
    elif suffix in _TEXT_SUFFIXES:
        pages = [Page(number=1, text=p.read_text(encoding="utf-8", errors="replace"))]
    else:
        raise ValueError(f"unsupported source type: {suffix!r} ({p.name})")

    return SourceDoc(key=key, path=str(p), pages=pages)


def _load_pdf_pages(path: Path) -> list[Page]:
    import fitz  # PyMuPDF, imported locally so text sources need no PDF engine

    pages: list[Page] = []
    # A corrupt or non PDF file makes PyMuPDF raise (for example FileDataError,
    # which is a RuntimeError). Convert any read failure into a ValueError so the
    # caller can report it as a friendly warning instead of crashing the run.
    try:
        with fitz.open(str(path)) as doc:
            for index, page in enumerate(doc, start=1):
                text = page.get_text("text")
                pages.append(Page(number=index, text=text))
    except ValueError:
        raise
    except Exception as exc:  # PyMuPDF errors are not a stable exception type
        raise ValueError(f"could not read PDF {path.name}: {exc}") from exc
    if not pages:
        pages = [Page(number=1, text="")]
    return pages
