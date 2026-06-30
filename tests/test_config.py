import pytest

from veriquote.config import Config, load_config


def test_validated_clamps_limits():
    cfg = Config(max_file_mb=99999, max_items=10**9, top_k=999).validated()
    assert cfg.max_file_mb <= 500
    assert cfg.max_items <= 100_000
    assert cfg.top_k <= 50


def test_invalid_thresholds_raise():
    with pytest.raises(ValueError):
        Config(quote_green=10, quote_yellow=90).validated()
    with pytest.raises(ValueError):
        Config(claim_green=10, claim_yellow=90).validated()


def test_unknown_backend_raises():
    with pytest.raises(ValueError):
        Config(backend="magic").validated()


def test_load_config_env_override(monkeypatch):
    monkeypatch.setenv("VERIQUOTE_BACKEND", "fuzzy")
    monkeypatch.setenv("VERIQUOTE_OLLAMA_HOST", "http://localhost:9999")
    cfg = load_config()
    assert cfg.backend == "fuzzy"
    assert cfg.ollama_host == "http://localhost:9999"


def test_load_config_from_toml(tmp_path):
    p = tmp_path / "cfg.toml"
    p.write_text(
        "[veriquote]\nquote_green = 90.0\nbackend = \"fuzzy\"\n", encoding="utf-8"
    )
    cfg = load_config(p)
    assert cfg.quote_green == 90.0


def test_load_config_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_config(tmp_path / "nope.toml")
