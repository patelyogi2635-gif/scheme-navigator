"""
Pydantic models for a Government Scheme.

SchemeRaw   → raw API/scrape output (flexible, forgiving)
Scheme      → validated, clean domain model
"""
from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


# ─────────────────────────────────────────────────────────────
# Domain model
# ─────────────────────────────────────────────────────────────
class Scheme(BaseModel):
    scheme_id: str
    name: str
    ministry: str = ""
    department: str = ""
    state: str = "Central"          # "Central" or state name e.g. "Gujarat"
    category: str = ""
    sub_category: str = ""

    description: str = ""
    benefits: str = ""
    eligibility: str = ""

    target_beneficiaries: List[str] = Field(default_factory=list)
    documents_required: List[str] = Field(default_factory=list)

    application_process: str = ""
    apply_url: str = ""
    scheme_url: str = ""

    deadline: Optional[str] = None   # ISO string or human date
    income_limit: Optional[float] = None   # annual income ₹

    tags: List[str] = Field(default_factory=list)
    scraped_at: datetime = Field(default_factory=datetime.now)

    # ── Validators ───────────────────────────────────────────
    @field_validator("name", "description", "benefits", "eligibility", mode="before")
    @classmethod
    def strip_whitespace(cls, v: str) -> str:
        return v.strip() if isinstance(v, str) else v

    @field_validator("documents_required", "target_beneficiaries", "tags", mode="before")
    @classmethod
    def ensure_list(cls, v) -> List[str]:
        if isinstance(v, str):
            return [x.strip() for x in v.split(",") if x.strip()]
        if isinstance(v, list):
            return [str(x).strip() for x in v if x]
        return []

    # ── ChromaDB helpers ─────────────────────────────────────
    def to_document(self) -> str:
        """
        Text blob that gets embedded.
        More fields = richer semantic search.
        """
        parts = [
            f"Scheme Name: {self.name}",
            f"Ministry / Department: {self.ministry} {self.department}".strip(),
            f"State: {self.state}",
            f"Category: {self.category}",
            f"Description: {self.description}",
            f"Benefits: {self.benefits}",
            f"Eligibility: {self.eligibility}",
            f"Target Beneficiaries: {', '.join(self.target_beneficiaries)}",
            f"Documents Required: {', '.join(self.documents_required)}",
            f"Tags: {', '.join(self.tags)}",
        ]
        return "\n".join(p for p in parts if p.split(":", 1)[-1].strip())

    def to_metadata(self) -> dict:
        """
        Flat dict for ChromaDB metadata.
        Lists → comma-joined strings (ChromaDB limitation).
        """
        return {
            "scheme_id":             self.scheme_id,
            "name":                  self.name,
            "ministry":              self.ministry,
            "department":            self.department,
            "state":                 self.state,
            "category":              self.category,
            "apply_url":             self.apply_url,
            "scheme_url":            self.scheme_url,
            "deadline":              self.deadline or "",
            "income_limit":          float(self.income_limit) if self.income_limit else -1.0,
            "target_beneficiaries":  ",".join(self.target_beneficiaries),
            "documents_required":    "|".join(self.documents_required),
            "benefits":              self.benefits,
            "eligibility":           self.eligibility,
            "tags":                  ",".join(self.tags),
            "scraped_at":            self.scraped_at.isoformat(),
        }