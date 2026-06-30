import pytest

from veriquote.backends import (
    FuzzyBackend,
    OllamaBackend,
    get_backend,
)
from veriquote.config import Config


def test_fuzzy_backend_available_and_bounds():
    be = FuzzyBackend()
    assert be.available()
    high = be.score_claim("the cat sat on the mat", "the cat sat on the mat")
    low = be.score_claim("the cat sat on the mat", "quantum chromodynamics lecture notes")
    assert 0.0 <= low <= high <= 1.0
    assert high > 0.9
    assert low < 0.5


def test_fuzzy_backend_empty_inputs():
    be = FuzzyBackend()
    assert be.score_claim("", "something") == 0.0
    assert be.score_claim("something", "") == 0.0


def test_get_backend_fuzzy_default():
    be, warn = get_backend(Config())
    assert be.name == "fuzzy"
    assert warn is None


def test_get_backend_embedding_falls_back_when_missing():
    # sentence-transformers is an optional extra and not installed in CI; the
    # selector must degrade to fuzzy with a warning rather than crash.
    import importlib.util

    if importlib.util.find_spec("sentence_transformers") is not None:
        pytest.skip("sentence-transformers is installed; fallback path not exercised")
    be, warn = get_backend(Config(backend="embedding"))
    assert be.name == "fuzzy"
    assert warn and "embedding" in warn


def test_ollama_backend_rejects_bad_scheme():
    with pytest.raises(ValueError):
        OllamaBackend("ftp://localhost", "model", 5.0)


def test_ollama_unreachable_falls_back(tmp_path):
    # Point at a closed port so availability fails fast and deterministically.
    cfg = Config(backend="ollama", ollama_host="http://127.0.0.1:1", ollama_timeout=2.0)
    be, warn = get_backend(cfg)
    assert be.name == "fuzzy"
    assert warn is not None
