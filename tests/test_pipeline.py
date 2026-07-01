from veriquote.config import Config
from veriquote.models import ItemKind, Verdict
from veriquote.pipeline import verify_draft
from veriquote.sources import SourceResolver


def _find(report, kind, needle):
    for it in report.items:
        if it.kind == kind and needle.lower() in it.text.lower():
            return it
    return None


def test_end_to_end_verdicts(draft_file, sources_dir):
    resolver = SourceResolver([str(sources_dir)])
    report, warnings = verify_draft(draft_file, resolver, Config())

    assert report.backend == "fuzzy"
    assert report.summary["total"] > 0

    # A verbatim quote present in the source is supported.
    verbatim = _find(report, ItemKind.QUOTE, "community led programs outperform top down mandates")
    assert verbatim is not None
    assert verbatim.verdict == Verdict.GREEN
    assert verbatim.best_match.page == 1

    # A fabricated quote is unsupported.
    fake = _find(report, ItemKind.QUOTE, "quantum teleportation cured all diseases")
    assert fake is not None
    assert fake.verdict == Verdict.RED

    # A citation with no resolvable source is unresolved.
    ghost = next((it for it in report.items if "ghost1999" in it.citations), None)
    assert ghost is not None
    assert ghost.verdict == Verdict.UNRESOLVED


def test_report_flags_problems(draft_file, sources_dir):
    resolver = SourceResolver([str(sources_dir)])
    report, _ = verify_draft(draft_file, resolver, Config())
    assert report.has_problems
    assert report.red_count >= 1


def test_corrupt_pdf_source_is_handled_gracefully(tmp_path):
    # A corrupt cited PDF must not crash the run: the item becomes unresolved and
    # a warning is emitted.
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "smith2020.pdf").write_bytes(b"garbage, not a pdf")
    draft = tmp_path / "draft.md"
    draft.write_text('A claim "with a quote" here [@smith2020].\n', encoding="utf-8")
    resolver = SourceResolver([str(sources)])
    report, warnings = verify_draft(draft, resolver, Config())
    assert any(it.verdict == Verdict.UNRESOLVED for it in report.items)
    assert any("could not load source" in w or "could not read PDF" in w for w in warnings)


def test_max_items_truncation(draft_file, sources_dir):
    resolver = SourceResolver([str(sources_dir)])
    cfg = Config(max_items=1)
    report, warnings = verify_draft(draft_file, resolver, cfg)
    assert len(report.items) == 1
    assert any("truncating" in w for w in warnings)
