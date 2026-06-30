"""Configuration for VeriQuote.

Configuration is a plain dataclass. Values can be overridden, in order of
precedence: explicit arguments, a TOML config file, environment variables, then
built in defaults. No secrets are stored here. The only externally meaningful
setting is the Ollama host (used only if the optional ollama backend is
selected), which is read from the environment and never logged.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path


# Environment variable names (documented in the README).
ENV_OLLAMA_HOST = "VERIQUOTE_OLLAMA_HOST"
ENV_BACKEND = "VERIQUOTE_BACKEND"

# Hard safety ceilings. These bound resource use on hostile or accidental input.
DEFAULT_MAX_FILE_MB = 50
ABSOLUTE_MAX_FILE_MB = 500
DEFAULT_MAX_ITEMS = 5000
ABSOLUTE_MAX_ITEMS = 100_000


@dataclass(frozen=True)
class Config:
    # Verdict thresholds on a 0..100 scale.
    quote_green: float = 95.0   # at or above: verbatim match
    quote_yellow: float = 80.0  # at or above: close paraphrase, review
    claim_green: float = 60.0   # at or above: claim supported
    claim_yellow: float = 40.0  # at or above: partial support, review

    backend: str = "fuzzy"            # fuzzy | embedding | ollama
    model: str = "qwen2.5"            # used only by the ollama backend
    ollama_host: str = "http://localhost:11434"
    ollama_timeout: float = 30.0

    top_k: int = 3                    # candidate passages scored per claim
    window_chars: int = 320           # source window size for claim retrieval

    max_file_mb: int = DEFAULT_MAX_FILE_MB
    max_items: int = DEFAULT_MAX_ITEMS

    def validated(self) -> "Config":
        """Return a copy with all values clamped to safe ranges.

        Raises ValueError on clearly invalid combinations so the caller can show
        a friendly error rather than misbehaving later.
        """
        for name in ("quote_green", "quote_yellow", "claim_green", "claim_yellow"):
            v = getattr(self, name)
            if not (0.0 <= v <= 100.0):
                raise ValueError(f"{name} must be between 0 and 100, got {v}")
        if self.quote_yellow > self.quote_green:
            raise ValueError("quote_yellow must be <= quote_green")
        if self.claim_yellow > self.claim_green:
            raise ValueError("claim_yellow must be <= claim_green")
        if self.backend not in {"fuzzy", "embedding", "ollama"}:
            raise ValueError(f"unknown backend: {self.backend!r}")

        max_file_mb = max(1, min(int(self.max_file_mb), ABSOLUTE_MAX_FILE_MB))
        max_items = max(1, min(int(self.max_items), ABSOLUTE_MAX_ITEMS))
        top_k = max(1, min(int(self.top_k), 50))
        window = max(80, min(int(self.window_chars), 4000))
        timeout = max(1.0, min(float(self.ollama_timeout), 600.0))
        return replace(
            self,
            max_file_mb=max_file_mb,
            max_items=max_items,
            top_k=top_k,
            window_chars=window,
            ollama_timeout=timeout,
        )

    @property
    def max_file_bytes(self) -> int:
        return self.max_file_mb * 1024 * 1024


def load_config(toml_path: str | os.PathLike | None = None) -> Config:
    """Load configuration from an optional TOML file plus environment overrides.

    The TOML file, if given, must contain a single flat table of known keys.
    Unknown keys are ignored (forward compatibility). tomllib is read only and
    cannot execute code, so this is safe against malicious config files.
    """
    cfg = Config()

    if toml_path is not None:
        p = Path(toml_path)
        if not p.is_file():
            raise FileNotFoundError(f"config file not found: {p}")
        with p.open("rb") as fh:
            data = tomllib.load(fh)
        table = data.get("veriquote", data)
        known = {f for f in Config.__dataclass_fields__}
        updates = {k: v for k, v in table.items() if k in known}
        cfg = replace(cfg, **updates)

    # Environment overrides (lowest surprise, highest convenience for the host).
    env_host = os.environ.get(ENV_OLLAMA_HOST)
    if env_host:
        cfg = replace(cfg, ollama_host=env_host)
    env_backend = os.environ.get(ENV_BACKEND)
    if env_backend:
        cfg = replace(cfg, backend=env_backend)

    return cfg.validated()
