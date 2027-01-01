"""SpanWarden: keep confidential knowledge-base text out of RAG answers."""
from .audit import AuditReport, audit
from .corpus import Corpus, Document
from .index import DEFAULT_TIERS, Finding, SpanIndex, Tier
from .output import OutputGuard, Verdict
from .pipeline import SpanWarden
from .prompt import PromptHardener
from .session import SessionLedger
from .shield import RetrievalShield, ShieldResult

__version__ = "0.1.0"
__all__ = ["AuditReport", "Corpus", "DEFAULT_TIERS", "Document", "Finding", "OutputGuard",
           "PromptHardener", "RetrievalShield", "SessionLedger", "ShieldResult", "SpanWarden",
           "SpanIndex", "Tier", "Verdict", "audit"]
