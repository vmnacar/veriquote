import pytest

from veriquote.sources import (
    SourceResolver,
    numeric_map_from_keys,
    parse_bibtex_keys,
)


def test_resolve_pdf_and_text(sources_dir):
    r = SourceResolver([str(sources_dir)])
    assert r.resolve("smith2020").name == "smith2020.pdf"
    assert r.resolve("jones2019").name == "jones2019.txt"


def test_resolve_unknown_key_returns_none(sources_dir):
    r = SourceResolver([str(sources_dir)])
    assert r.resolve("nope2099") is None


def test_explicit_map_inside_base(sources_dir):
    target = sources_dir / "smith2020.pdf"
    r = SourceResolver([str(sources_dir)], explicit_map={"x": str(target)})
    assert r.resolve("x") == target.resolve()


def test_explicit_map_outside_base_rejected(tmp_path, sources_dir):
    outside = tmp_path / "secret.txt"
    outside.write_text("secret", encoding="utf-8")
    with pytest.raises(ValueError):
        SourceResolver([str(sources_dir)], explicit_map={"x": str(outside)})


def test_traversal_key_returns_none(sources_dir):
    r = SourceResolver([str(sources_dir)])
    # A key containing path separators does not match the key pattern.
    assert r.resolve("../../etc/passwd") is None
    assert r.resolve("..\\..\\windows\\win.ini") is None


def test_missing_base_dir_raises(tmp_path):
    with pytest.raises(NotADirectoryError):
        SourceResolver([str(tmp_path / "does-not-exist")])


def test_bibtex_parse_and_numeric_map(tmp_path):
    bib = tmp_path / "refs.bib"
    bib.write_text(
        "@article{smith2020, title={A}}\n@book{jones2019, title={B}}\n",
        encoding="utf-8",
    )
    keys = parse_bibtex_keys(bib)
    assert keys == ["smith2020", "jones2019"]
    nmap = numeric_map_from_keys(keys)
    assert nmap == {1: "smith2020", 2: "jones2019"}
