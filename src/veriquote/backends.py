"""Claim support scoring backends.

A backend answers one question: given a claim and a candidate passage, how
strongly does the passage support the claim, on a 0..1 scale?

- FuzzyBackend  (default) deterministic, offline, no model. Uses token overlap
  and fuzzy string similarity. Always available.
- EmbeddingBackend  optional. Uses sentence-transformers cosine similarity.
- OllamaBackend  optional. Asks a local LLM served by Ollama for an entailment
  probability. Network calls go only to the configured local host, with a
  timeout, and never carry secrets.

Backends are selected by name. Unavailable optional backends fall back to fuzzy
with a clear warning rather than failing the whole run.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Protocol

from rapidfuzz import fuzz
from rapidfuzz.utils import default_process

from .config import Config


class Backend(Protocol):
    name: str

    def available(self) -> bool: ...

    def score_claim(self, claim: str, passage: str) -> float: ...


class FuzzyBackend:
    """Deterministic, offline claim support scoring.

    The score blends a token set ratio (robust to word reordering and to the
    passage being longer than the claim) with a partial ratio (rewards a near
    verbatim substring). This is intentionally conservative: it cannot judge
    meaning, so it flags rather than vouches, which is the safe default for a
    verification tool.
    """

    name = "fuzzy"

    def available(self) -> bool:
        return True

    def score_claim(self, claim: str, passage: str) -> float:
        if not claim or not passage:
            return 0.0
        # default_process lowercases, trims, and normalizes punctuation so the
        # comparison reflects shared wording rather than surface formatting.
        token = fuzz.token_set_ratio(claim, passage, processor=default_process)
        partial = fuzz.partial_ratio(claim, passage, processor=default_process)
        return max(token, partial) / 100.0


class EmbeddingBackend:
    """Optional semantic scoring via sentence-transformers.

    Imported lazily so the dependency is only needed when this backend is chosen.
    """

    name = "embedding"

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        self._model_name = model_name
        self._model = None

    def available(self) -> bool:
        try:
            import sentence_transformers  # noqa: F401
        except Exception:
            return False
        return True

    def _ensure_model(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self._model_name)
        return self._model

    def score_claim(self, claim: str, passage: str) -> float:
        if not claim or not passage:
            return 0.0
        model = self._ensure_model()
        emb = model.encode([claim, passage], normalize_embeddings=True)
        cos = float((emb[0] * emb[1]).sum())
        # Map cosine [-1, 1] to [0, 1]; clamp for safety.
        return max(0.0, min(1.0, (cos + 1.0) / 2.0))


class OllamaBackend:
    """Optional entailment scoring via a local Ollama server.

    No data leaves the configured local host. The prompt asks for a single
    integer probability, which is parsed defensively; any unexpected response
    yields a neutral low score rather than an exception.
    """

    name = "ollama"

    _NUM_RE = re.compile(r"\b(\d{1,3})\b")

    def __init__(self, host: str, model: str, timeout: float) -> None:
        if not host.startswith(("http://", "https://")):
            raise ValueError("ollama host must be an http(s) URL")
        self._host = host.rstrip("/")
        self._model = model
        self._timeout = timeout

    def available(self) -> bool:
        try:
            req = urllib.request.Request(f"{self._host}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=min(self._timeout, 5.0)) as resp:
                return resp.status == 200
        except (urllib.error.URLError, OSError, ValueError):
            return False

    def score_claim(self, claim: str, passage: str) -> float:
        if not claim or not passage:
            return 0.0
        prompt = (
            "You are a careful fact checker. Given a PASSAGE and a CLAIM, estimate "
            "the probability (0 to 100) that the passage supports the claim. "
            "Reply with only the integer.\n\n"
            f"PASSAGE:\n{passage[:4000]}\n\nCLAIM:\n{claim[:1000]}\n\nProbability:"
        )
        payload = json.dumps(
            {
                "model": self._model,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": 0.0},
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self._host}/api/generate",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
        except (urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
            return 0.0
        text = str(body.get("response", ""))
        m = self._NUM_RE.search(text)
        if not m:
            return 0.0
        value = max(0, min(100, int(m.group(1))))
        return value / 100.0


def get_backend(config: Config) -> tuple[Backend, str | None]:
    """Return (backend, warning).

    Falls back to FuzzyBackend when the requested optional backend is not
    available, returning a human readable warning string in that case.
    """
    if config.backend == "fuzzy":
        return FuzzyBackend(), None
    if config.backend == "embedding":
        be = EmbeddingBackend()
        if be.available():
            return be, None
        return FuzzyBackend(), (
            "embedding backend unavailable (install the 'semantic' extra); "
            "falling back to the fuzzy backend"
        )
    if config.backend == "ollama":
        try:
            be = OllamaBackend(config.ollama_host, config.model, config.ollama_timeout)
        except ValueError as exc:
            return FuzzyBackend(), f"ollama backend misconfigured ({exc}); using fuzzy"
        if be.available():
            return be, None
        return FuzzyBackend(), (
            f"ollama server not reachable at {config.ollama_host}; using fuzzy backend"
        )
    return FuzzyBackend(), f"unknown backend {config.backend!r}; using fuzzy"
