import pytest

from veriquote.pdf import load_source


def test_load_pdf_pages(sources_dir):
    doc = load_source("smith2020", sources_dir / "smith2020.pdf", max_bytes=10_000_000)
    assert len(doc.pages) == 1
    assert "community led programs" in doc.full_text.lower()


def test_load_text_source(sources_dir):
    doc = load_source("jones2019", sources_dir / "jones2019.txt", max_bytes=10_000_000)
    assert "reproducibility" in doc.full_text


def test_size_limit_enforced(sources_dir):
    with pytest.raises(ValueError):
        load_source("jones2019", sources_dir / "jones2019.txt", max_bytes=5)


def test_unsupported_extension(tmp_path):
    bad = tmp_path / "thing.xyz"
    bad.write_text("data", encoding="utf-8")
    with pytest.raises(ValueError):
        load_source("thing", bad, max_bytes=10_000)


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_source("ghost", tmp_path / "ghost.pdf", max_bytes=10_000)


def test_corrupt_pdf_raises_valueerror(tmp_path):
    # A file with a .pdf name but garbage content must raise ValueError, not a
    # raw PyMuPDF error, so the pipeline can report it as a warning.
    bad = tmp_path / "broken.pdf"
    bad.write_bytes(b"this is not a valid pdf at all")
    with pytest.raises(ValueError):
        load_source("broken", bad, max_bytes=10_000)
