import json

from veriquote.models import ItemKind, ItemResult, Match, Report, Verdict
from veriquote.report import render_html, render_json, render_markdown


def _report_with(text):
    item = ItemResult(
        kind=ItemKind.QUOTE,
        text=text,
        span=(0, len(text)),
        citations=["smith2020"],
        verdict=Verdict.RED,
        best_match=Match(source_key="smith2020", score=12.0, page=1, snippet="evidence here"),
    )
    return Report(draft_path="draft.md", backend="fuzzy", items=[item])


def test_render_json_roundtrips():
    rep = _report_with("a quote")
    data = json.loads(render_json(rep))
    assert data["backend"] == "fuzzy"
    assert data["summary"]["total"] == 1
    assert data["items"][0]["verdict"] == "red"


def test_render_markdown_has_table():
    rep = _report_with("a quote")
    md = render_markdown(rep)
    assert "VeriQuote report" in md
    assert "| kind | verdict |" in md


def test_render_html_escapes_untrusted_text():
    rep = _report_with('<script>alert("xss")</script>')
    html = render_html(rep)
    # The dangerous markup must be escaped, not emitted verbatim.
    assert "<script>alert" not in html
    assert "&lt;script&gt;" in html


def test_render_html_contains_badges():
    rep = _report_with("a quote")
    html = render_html(rep)
    assert "VeriQuote report" in html
    assert "unsupported" in html
