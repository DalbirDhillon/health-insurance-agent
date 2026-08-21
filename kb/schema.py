"""
Knowledge Base record schema.

Every chunk stored in Chroma carries this metadata, so every retrieval
result is traceable back to a source, a category, and a version.
"""
from dataclasses import dataclass, field, asdict
from typing import Optional
import hashlib


@dataclass
class KBRecord:
    record_id: str          # stable id, e.g. kb_plan_basic_shield_003
    title: str               # human-readable title for citation
    content: str              # cleaned chunk text (the actual retrievable unit)
    category: str             # taxonomy: plan | rider | faq | objection | qualification_rule | escalation_rule
    source: str                # origin doc, e.g. "website_scrape_plans.html#basic-shield"
    version: str = "1.0"
    pii: bool = False           # True if this record ever contained PII (should be False after cleaning)
    plan_name: Optional[str] = None   # taxonomy sub-field: which plan this relates to, if any
    doc_hash: str = field(default="", init=False)

    def __post_init__(self):
        self.doc_hash = hashlib.sha256(self.content.encode("utf-8")).hexdigest()[:12]

    def to_metadata(self) -> dict:
        """Metadata dict stored alongside the embedding in Chroma (no 'content', that's the doc)."""
        return {
            "record_id": self.record_id,
            "title": self.title,
            "category": self.category,
            "source": self.source,
            "version": self.version,
            "pii": self.pii,
            "plan_name": self.plan_name or "",
            "doc_hash": self.doc_hash,
        }

    def to_dict(self) -> dict:
        return asdict(self)


TAXONOMY = {
    "plan": "Details of a specific insurance plan (coverage, sum insured, waiting period, age band)",
    "rider": "Optional add-on coverage attached to a base plan",
    "faq": "Direct question/answer pairs for common customer questions",
    "objection": "Sales objection + approved counter-response",
    "qualification_rule": "Lead scoring / eligibility logic used by the voice agent",
    "escalation_rule": "Rules for handing off to a human agent",
}
