"""VeriQuote: local quote and claim to source faithfulness checker.

VeriQuote takes a draft (Markdown, LaTeX, DOCX, or plain text) and a set of
source documents (PDF or text), then checks that every direct quotation and
every cited claim in the draft is actually supported by the source it cites.

The default verification backend is deterministic and fully offline (fuzzy
string alignment plus token overlap). Optional backends (sentence embeddings,
or a local LLM via Ollama) can be enabled for semantic claim support scoring,
but they are never required.
"""

from .models import Verdict, ItemResult, Report
from .config import Config

__version__ = "0.1.0"

__all__ = ["Verdict", "ItemResult", "Report", "Config", "__version__"]
