"""
graph/state.py
──────────────
LangGraph shared state — the single object that flows
through every node and carries all data end-to-end.
"""
from __future__ import annotations
from typing import Any, Dict, List, Optional
from typing_extensions import TypedDict


class UserProfile(TypedDict, total=False):
    """Structured profile extracted from user's free-text input."""
    occupation:         str        # "farmer", "student", "daily wage worker" …
    land_acres:         float      # for farmers
    state:              str        # "Gujarat", "Maharashtra" …
    district:           str
    annual_income:      float      # in ₹
    age:                int
    gender:             str        # "male" / "female" / "other"
    caste_category:     str        # "General" / "OBC" / "SC" / "ST"
    family_size:        int
    is_disabled:        bool
    disability_percent: int        # 0-100
    education_level:    str        # "illiterate","primary","secondary","graduate"…
    is_bpl:             bool
    religion:           str        # for minority schemes
    raw_input:          str        # original user text (preserved)


class EligibleScheme(TypedDict, total=False):
    """One matched scheme with eligibility reasoning."""
    scheme_id:          str
    name:               str
    ministry:           str
    state:              str
    category:           str
    description:        str
    benefits:           str
    eligibility:        str
    apply_url:          str
    scheme_url:         str
    deadline:           str
    deadline_urgency:   str        # "urgent" / "soon" / "open" / "unknown"
    days_remaining:     int
    eligibility_score:  int        # 0-100
    eligibility_reason: str
    documents_required: List[str]
    missing_documents:  List[str]  # after smart pre-fill
    already_have:       List[str]  # auto-detected from profile


class AgentState(TypedDict, total=False):
    """
    Full state flowing through the LangGraph graph.
    Every node reads from and writes to this dict.
    """
    # ── Input ─────────────────────────────────────────────────
    raw_input:          str            # original user message
    detected_language:  str            # "en", "hi", "gu" …

    # ── Profile ───────────────────────────────────────────────
    profile:            UserProfile
    missing_fields:     List[str]      # fields still needed
    followup_question:  str            # question to ask user

    # ── Retrieval ─────────────────────────────────────────────
    candidate_schemes:  List[Dict]     # raw ChromaDB results (top K)

    # ── Eligibility ───────────────────────────────────────────
    eligible_schemes:   List[EligibleScheme]

    # ── Output ────────────────────────────────────────────────
    final_response:     str            # formatted text response
    error:              Optional[str]  # any pipeline error