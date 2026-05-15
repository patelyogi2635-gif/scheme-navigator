"""
agents/document_advisor.py
───────────────────────────
Node 6: Smart document pre-fill.

For each eligible scheme:
  1. Get full document list
  2. Auto-detect which docs the user likely already HAS (from profile)
  3. Show ONLY missing docs → reduces friction massively

Rules (based on profile fields):
  Everyone has       → Aadhaar Card
  Has bank account   → Bank Passbook (assumed for any adult)
  Farmer             → Land Records / Khatoni
  SC/ST              → Caste Certificate
  BPL card holder    → BPL / Ration Card
  Disabled           → Disability Certificate
  Student            → School/College ID, Mark Sheet
  Pregnant/women     → MCH Card (if mentioned)
"""
from __future__ import annotations

import re
from typing import Dict, List, Set

from graph.state import AgentState, EligibleScheme
from utils.logger import logger


def _infer_available_docs(profile: Dict) -> Set[str]:
    """
    Return a set of normalised doc keywords the user likely already has.
    Matching is keyword-based (case-insensitive substring).
    """
    available: Set[str] = set()

    # Universal — everyone 18+ has Aadhaar
    available.add("aadhaar")
    available.add("aadhar")
    available.add("uid")

    # Everyone with a bank account (assumed for any adult)
    available.add("bank")
    available.add("passbook")
    available.add("account")

    occ = profile.get("occupation", "").lower()

    if "farmer" in occ or profile.get("land_acres"):
        available.add("land record")
        available.add("khatoni")
        available.add("khatauni")
        available.add("7/12")
        available.add("patta")

    caste = profile.get("caste_category", "")
    if caste in ("SC", "ST", "OBC"):
        available.add("caste certificate")
        available.add("caste")
        available.add("community certificate")

    if profile.get("is_bpl"):
        available.add("bpl")
        available.add("ration card")
        available.add("ration")

    if profile.get("is_disabled") or profile.get("disability_percent", 0) > 0:
        available.add("disability certificate")
        available.add("disability")
        available.add("udid")

    if "student" in occ:
        available.add("mark sheet")
        available.add("marks")
        available.add("certificate")
        available.add("bonafide")
        available.add("school id")
        available.add("college id")

    # Passport photo — universally available
    available.add("passport photo")
    available.add("photo")
    available.add("photograph")

    # Address proof — anyone with Aadhaar effectively has this
    available.add("address proof")
    available.add("residence proof")

    return available


def _classify_docs(
    docs: List[str],
    available_keywords: Set[str],
) -> tuple[List[str], List[str]]:
    """
    Split docs into (already_have, missing).
    Matching: if ANY available keyword is a substring of the doc string.
    """
    have:    List[str] = []
    missing: List[str] = []

    for doc in docs:
        doc_lower = doc.lower()
        matched = any(kw in doc_lower for kw in available_keywords)
        if matched:
            have.append(doc)
        else:
            missing.append(doc)

    return have, missing


def advise_documents(state: AgentState) -> AgentState:
    """
    LangGraph node — annotates each scheme with have/missing docs.
    """
    eligible = state.get("eligible_schemes", [])
    profile  = state.get("profile", {})

    available_kw = _infer_available_docs(profile)
    logger.debug(f"User likely has docs matching: {available_kw}")

    updated: List[EligibleScheme] = []
    for scheme in eligible:
        docs    = scheme.get("documents_required", [])
        have, missing = _classify_docs(docs, available_kw)

        updated.append({
            **scheme,
            "already_have":     have,
            "missing_documents": missing,
        })

        logger.debug(
            f"'{scheme.get('name', '')}' — "
            f"have: {len(have)}, missing: {len(missing)}"
        )

    return {**state, "eligible_schemes": updated}