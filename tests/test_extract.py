from veriquote.extract import (
    extract_citations,
    extract_items,
    extract_quotes,
    split_sentences,
)


def test_extract_straight_and_curly_quotes():
    text = 'He said "the sky is blue" and then “grass is green” loudly.'
    quotes = [q for q, _ in extract_quotes(text)]
    assert "the sky is blue" in quotes
    assert "grass is green" in quotes


def test_extract_pandoc_citation_with_locator():
    text = "Adaptation matters [@smith2020, p. 12]."
    cites = extract_citations(text)
    assert len(cites) == 1
    assert cites[0].key == "smith2020"
    assert cites[0].locator == "p. 12"


def test_extract_latex_multi_key_citation():
    text = r"This is well established \citep{alpha2020,beta2021}."
    keys = sorted(c.key for c in extract_citations(text))
    assert keys == ["alpha2020", "beta2021"]


def test_extract_numeric_citation_with_map():
    text = "As shown earlier [3]."
    cites = extract_citations(text, numeric_map={3: "smith2020"})
    assert cites[0].key == "smith2020"


def test_extract_numeric_citation_without_map_is_synthetic():
    text = "As shown earlier [7]."
    cites = extract_citations(text)
    assert cites[0].key == "#7"


def test_split_sentences_basic():
    text = "First sentence here. Second one follows! Third ends? Yes."
    sents = [s for s, _ in split_sentences(text)]
    assert len(sents) == 4
    assert sents[0] == "First sentence here."


def test_extract_items_creates_quote_and_claim():
    text = 'The study says "alpha beats beta" in tests [@smith2020].'
    items = extract_items(text)
    kinds = {it.kind for it in items}
    assert "quote" in kinds
    assert "claim" in kinds
    # both inherit the citation
    for it in items:
        assert "smith2020" in it.citations


def test_extract_items_uncited_quote_has_no_citation():
    text = 'A bare "floating quote" with no source nearby.'
    items = extract_items(text)
    quotes = [it for it in items if it.kind == "quote"]
    assert quotes and quotes[0].citations == []
