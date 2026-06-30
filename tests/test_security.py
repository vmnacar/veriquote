"""Security focused tests: input bounds, traversal, and injection resistance."""

import time

from veriquote.config import Config
from veriquote.extract import extract_citations, extract_items, extract_quotes
from veriquote.models import Verdict
from veriquote.pipeline import verify_draft
from veriquote.sources import SourceResolver


def test_extraction_is_fast_on_adversarial_input():
    # Long runs of quote and bracket characters must not cause catastrophic
    # backtracking. This should finish in well under a second.
    hostile = ('"' * 5000) + ("[@" * 5000) + ("a" * 20000)
    start = time.perf_counter()
    extract_quotes(hostile)
    extract_citations(hostile)
    extract_items(hostile)
    elapsed = time.perf_counter() - start
    assert elapsed < 2.0


def test_pipeline_does_not_resolve_outside_sources(tmp_path):
    # A draft citing a traversal style key cannot read files outside the base.
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP SECRET", encoding="utf-8")
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "ok2020.txt").write_text("benign source text", encoding="utf-8")

    draft = tmp_path / "draft.md"
    draft.write_text(
        'Claim with a sneaky key [@../secret] and a real one [@ok2020].\n',
        encoding="utf-8",
    )
    resolver = SourceResolver([str(sources)])
    report, _ = verify_draft(draft, resolver, Config())

    # The traversal key never resolves to the secret file.
    sneaky = [it for it in report.items if any(c.startswith("..") or c == "../secret" for c in it.citations)]
    for it in sneaky:
        assert it.verdict == Verdict.UNRESOLVED


def test_numeric_synthetic_keys_are_unresolvable(tmp_path):
    sources = tmp_path / "sources"
    sources.mkdir()
    r = SourceResolver([str(sources)])
    assert r.resolve("#12") is None
