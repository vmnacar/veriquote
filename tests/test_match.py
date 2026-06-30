from veriquote.backends import FuzzyBackend
from veriquote.config import Config
from veriquote.match import _windows, best_claim_match, best_quote_match
from veriquote.models import Page, SourceDoc


def _doc():
    return SourceDoc(
        key="s",
        path="s",
        pages=[
            Page(1, "Community led programs outperform top down mandates in arid regions."),
            Page(2, "A second page about monitoring and evaluation gaps."),
        ],
    )


def test_quote_exact_match_scores_high_and_reports_page():
    m = best_quote_match("community led programs outperform top down mandates", _doc())
    assert m.score >= 95
    assert m.page == 1
    assert "community led programs" in m.snippet.lower()


def test_quote_absent_scores_low():
    m = best_quote_match("unicorns regulate the monsoon season", _doc())
    assert m.score < 80


def test_claim_supported_vs_unsupported():
    cfg = Config()
    be = FuzzyBackend()
    supported = best_claim_match(
        "Community led programs outperform top down mandates in arid regions.",
        _doc(),
        be,
        cfg,
    )
    unsupported = best_claim_match(
        "The central bank raised interest rates to fight inflation.",
        _doc(),
        be,
        cfg,
    )
    assert supported.score > unsupported.score
    assert supported.score >= cfg.claim_green


def test_windows_cover_full_text():
    text = "abcdefghij" * 10  # 100 chars
    chunks = list(_windows(text, 40))
    assert chunks[0][0].startswith("abc")
    # the final window must reach the end of the text
    assert chunks[-1][0].endswith("ij")
