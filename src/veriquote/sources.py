"""Resolve citation keys to source files, safely.

Security is the main concern here: a draft (which may be untrusted) drives which
files we open. The resolver only ever returns paths that live inside an allowed
base directory, after resolving symlinks, so a crafted key or mapping cannot be
used to read arbitrary files (path traversal). Only whitelisted extensions are
accepted.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

ALLOWED_SUFFIXES = {".pdf", ".txt", ".md", ".markdown", ".text"}

# Keys must look like BibTeX keys. This prevents a key from smuggling path
# separators or parent references into a filename lookup.
_KEY_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_:.\-]{0,80}")


class SourceResolver:
    """Map citation keys to validated source file paths.

    Resolution order for a key:
      1. an explicit mapping entry (key -> path), if provided;
      2. a file named ``<key>.<ext>`` in one of the source directories.

    Every returned path is guaranteed to resolve to a real file inside one of the
    allowed base directories.
    """

    def __init__(
        self,
        base_dirs: list[str | os.PathLike],
        explicit_map: dict[str, str] | None = None,
    ) -> None:
        if not base_dirs:
            raise ValueError("at least one base directory is required")
        # Canonical, symlink resolved base directories used for containment checks.
        self._bases = [Path(b).resolve() for b in base_dirs]
        for b in self._bases:
            if not b.is_dir():
                raise NotADirectoryError(f"source directory not found: {b}")
        self._explicit: dict[str, Path] = {}
        for key, raw in (explicit_map or {}).items():
            resolved = self._contain(Path(raw))
            if resolved is None:
                raise ValueError(
                    f"mapping for {key!r} points outside the allowed directories: {raw}"
                )
            self._explicit[key] = resolved

    def resolve(self, key: str) -> Path | None:
        """Return the source path for a key, or None if it cannot be found."""
        if key in self._explicit:
            return self._explicit[key]
        if not _KEY_RE.fullmatch(key):
            # Synthetic numeric keys ("#12") and malformed keys are unresolvable
            # by filename, which is correct and safe.
            return None
        for base in self._bases:
            for suffix in ALLOWED_SUFFIXES:
                candidate = base / f"{key}{suffix}"
                resolved = self._contain(candidate)
                if resolved is not None and resolved.is_file():
                    return resolved
        return None

    def _contain(self, candidate: Path) -> Path | None:
        """Resolve ``candidate`` and confirm it sits inside an allowed base.

        Returns the resolved path, or None if it escapes every base directory or
        has a disallowed extension.
        """
        try:
            resolved = candidate.resolve()
        except (OSError, RuntimeError):
            return None
        if resolved.suffix.lower() not in ALLOWED_SUFFIXES:
            return None
        for base in self._bases:
            try:
                resolved.relative_to(base)
            except ValueError:
                continue
            return resolved
        return None


def parse_bibtex_keys(path: str | os.PathLike) -> list[str]:
    """Extract citation keys from a BibTeX file, in document order.

    A deliberately small, safe parser: it only scans for ``@type{key,`` headers
    with a bounded regex. It does not evaluate or expand anything, so a malicious
    .bib file cannot do more than provide odd looking keys (which are then
    validated by the resolver).
    """
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    keys: list[str] = []
    seen: set[str] = set()
    pattern = re.compile(r"@\s*[A-Za-z]+\s*\{\s*([A-Za-z0-9_][A-Za-z0-9_:.\-]{0,80})\s*,")
    for m in pattern.finditer(text):
        key = m.group(1)
        if key not in seen:
            seen.add(key)
            keys.append(key)
    return keys


def numeric_map_from_keys(keys: list[str]) -> dict[int, str]:
    """Build a 1 based number -> key map from an ordered key list."""
    return {i: k for i, k in enumerate(keys, start=1)}
