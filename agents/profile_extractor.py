"""
agents/profile_extractor.py — Fixed
"""
from __future__ import annotations
import json, re
from typing import Any, Dict, List
from graph.state import AgentState, UserProfile
from agents.llm import chat
from utils.logger import logger

CRITICAL_FIELDS = ["occupation", "state"]

SYSTEM_PROMPT = """You are a profile extractor for an Indian government scheme navigator.

Extract structured fields from the user's text. Return ONLY valid JSON, no explanation.

IMPORTANT occupation inference rules:
- "widow" / "widower"          → occupation: "housewife"
- "retired"                    → occupation: "retired"
- "pregnant" / "expecting"     → occupation: "housewife"
- "want to start a business"   → occupation: "self-employed"
- "start a shop/enterprise"    → occupation: "self-employed"
- "housewife" / "homemaker"    → occupation: "housewife"
- "daily wage" / "labourer"    → occupation: "daily wage worker"
- "unemployed" / "job seeker"  → occupation: "unemployed"
- "salaried" / "job" / "works at" → occupation: "salaried"
- "pensioner"                  → occupation: "retired"

Fields to extract:
- occupation: string (farmer/student/daily wage worker/housewife/self-employed/salaried/retired/unemployed/other)
- land_acres: float or null
- state: string or null (full Indian state name in English)
- district: string or null
- annual_income: float or null (convert monthly×12, "1 lakh"=100000)
- age: int or null
- gender: "male"/"female"/"other" or null (infer: widow→female, pregnant→female)
- caste_category: "General"/"OBC"/"SC"/"ST" or null
- family_size: int or null
- is_disabled: bool or null
- disability_percent: int or null
- education_level: "illiterate"/"primary"/"secondary"/"graduate"/"postgraduate" or null
- is_bpl: bool or null
- religion: string or null

Return ONLY the JSON object."""


def _clean_json(text: str) -> str:
    text = re.sub(r"```(?:json)?", "", text).strip()
    start, end = text.find("{"), text.rfind("}") + 1
    return text[start:end] if start != -1 else text


def extract_profile(state: AgentState) -> AgentState:
    raw = state.get("raw_input", "").strip()
    if not raw:
        return {**state, "error": "No input provided"}

    logger.info(f"Extracting profile from: '{raw[:80]}'")
    try:
        data: Dict[str, Any] = json.loads(_clean_json(chat(SYSTEM_PROMPT, raw)))
        profile: UserProfile = {k: v for k, v in data.items() if v is not None}
        profile["raw_input"] = raw

        missing = [f for f in CRITICAL_FIELDS if not profile.get(f)]
        logger.info(f"Profile: {profile}")
        logger.info(f"Missing: {missing}")
        return {**state, "profile": profile, "missing_fields": missing}

    except Exception as e:
        logger.error(f"Profile extraction failed: {e}")
        return {**state, "profile": {"raw_input": raw}, "missing_fields": CRITICAL_FIELDS}