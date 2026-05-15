"""
agents/eligibility_checker.py
───────────────────────────────
Node 4: Score each candidate scheme for eligibility.

Two-step process:
  Step 1 — Hard rules  (instant, no LLM)
  Step 2 — LLM batch   (score remaining schemes 0-100)
"""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List

from graph.state import AgentState, EligibleScheme
from agents.llm import chat
from utils.logger import logger

ELIGIBILITY_THRESHOLD = 50   # schemes scoring below this are excluded

SYSTEM_PROMPT = """You are an eligibility checker for Indian government schemes.

Given a user profile and a list of schemes, score each scheme's eligibility for this user.

Return ONLY a JSON array. Each element:
{
  "scheme_id": "...",
  "score": 0-100,
  "reason": "2-sentence explanation why eligible or not"
}

Scoring guide:
- 90-100: Clearly eligible, all criteria match
- 70-89:  Likely eligible, most criteria match
- 50-69:  Possibly eligible, some criteria match (user should check)
- 0-49:   Not eligible

Rules:
- If income limit exists and user income exceeds it → score max 20
- If caste requirement doesn't match → score max 30
- Central schemes apply to all states
- If scheme requires specific occupation and user has different → score max 40
- When in doubt about eligibility → score 60 (include it, let user verify)
- Return ONLY the JSON array, no explanation"""


def _hard_filter(scheme_meta: Dict, profile: Dict) -> tuple[bool, str]:
    """
    Instant rule-based checks. Returns (pass, reason).
    If pass=False, scheme is excluded without calling LLM.
    """
    income = profile.get("annual_income")
    caste  = profile.get("caste_category", "")
    gender = profile.get("gender", "")
    age    = profile.get("age")

    # Income
    income_limit = scheme_meta.get("income_limit", -1.0)
    if income and income_limit and income_limit > 0:
        if income > income_limit * 1.15:
            return False, f"Income ₹{income:,.0f} exceeds scheme limit ₹{income_limit:,.0f}"

    return True, "passed hard filter"


def _parse_scores(text: str) -> List[Dict]:
    """Parse LLM JSON output safely."""
    text = re.sub(r"```(?:json)?", "", text).strip()
    start = text.find("[")
    end   = text.rfind("]") + 1
    if start == -1:
        return []
    try:
        return json.loads(text[start:end])
    except json.JSONDecodeError:
        return []


def check_eligibility(state: AgentState) -> AgentState:
    """
    LangGraph node — scores all candidates, returns top eligible schemes.
    """
    candidates = state.get("candidate_schemes", [])
    profile    = state.get("profile", {})

    if not candidates:
        return {**state, "eligible_schemes": []}

    # ── Step 1: Hard filter ──────────────────────────────────
    passed = []
    for c in candidates:
        meta = c.get("metadata", {})
        ok, reason = _hard_filter(meta, profile)
        if ok:
            passed.append(c)
        else:
            logger.debug(f"Hard filtered: {meta.get('name')} — {reason}")

    logger.info(f"After hard filter: {len(passed)}/{len(candidates)} schemes remain")

    if not passed:
        return {**state, "eligible_schemes": []}

    # ── Step 2: LLM batch scoring ────────────────────────────
    # Summarise schemes for the prompt (avoid huge token usage)
    scheme_summaries = []
    for c in passed:
        meta = c.get("metadata", {})
        scheme_summaries.append({
            "scheme_id":   meta.get("scheme_id", ""),
            "name":        meta.get("name", ""),
            "eligibility": meta.get("eligibility", "")[:300],
            "category":    meta.get("category", ""),
            "state":       meta.get("state", "Central"),
            "income_limit": meta.get("income_limit", -1),
            "beneficiaries": meta.get("target_beneficiaries", "")[:200],
        })

    user_msg = f"""
User Profile:
{json.dumps(profile, indent=2)}

Schemes to evaluate:
{json.dumps(scheme_summaries, indent=2)}
"""
    try:
        llm_out = chat(SYSTEM_PROMPT, user_msg)
        scores  = _parse_scores(llm_out)
        score_map = {s["scheme_id"]: s for s in scores if "scheme_id" in s}
    except Exception as e:
        logger.error(f"LLM scoring failed: {e}")
        # Fallback: give all passed schemes a score of 60
        score_map = {
            c["metadata"].get("scheme_id", ""): {"score": 60, "reason": "Could not verify — please check eligibility"}
            for c in passed
        }

    # ── Assemble eligible schemes ────────────────────────────
    eligible: List[EligibleScheme] = []
    for c in passed:
        meta     = c.get("metadata", {})
        sid      = meta.get("scheme_id", "")
        scored   = score_map.get(sid, {})
        score    = scored.get("score", 60)

        if score < ELIGIBILITY_THRESHOLD:
            continue

        docs_raw = meta.get("documents_required", "")
        docs     = [d.strip() for d in docs_raw.split("|") if d.strip()] if docs_raw else []

        eligible.append(EligibleScheme(
            scheme_id          = sid,
            name               = meta.get("name", ""),
            ministry           = meta.get("ministry", ""),
            state              = meta.get("state", "Central"),
            category           = meta.get("category", ""),
            description        = c.get("document", "")[:400],
            benefits           = meta.get("benefits", ""),
            eligibility        = meta.get("eligibility", ""),
            apply_url          = meta.get("apply_url", ""),
            scheme_url         = meta.get("scheme_url", ""),
            deadline           = meta.get("deadline", ""),
            eligibility_score  = score,
            eligibility_reason = scored.get("reason", ""),
            documents_required = docs,
            missing_documents  = [],  # filled by document_advisor
            already_have       = [],
        ))

    # Sort by score descending
    eligible.sort(key=lambda x: x.get("eligibility_score", 0), reverse=True)

    logger.info(f"Eligible schemes: {len(eligible)}")
    return {**state, "eligible_schemes": eligible}