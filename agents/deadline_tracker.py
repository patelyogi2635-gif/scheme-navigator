"""
agents/deadline_tracker.py
───────────────────────────
Node 5: Classify deadline urgency for each eligible scheme.

urgent  → closes within 30 days   🔴
soon    → closes within 90 days   🟡
open    → closes after 90 days    🟢
unknown → no deadline info        ⚪
"""
from __future__ import annotations

from datetime import datetime, date
from typing import List

from graph.state import AgentState, EligibleScheme
from utils.logger import logger

# Common "no deadline" phrases to skip
NO_DEADLINE_PHRASES = {
    "", "na", "n/a", "none", "ongoing", "open", "no deadline",
    "rolling", "throughout the year", "as per availability",
}


def _parse_date(raw: str) -> date | None:
    """Try multiple date formats."""
    if not raw or raw.lower().strip() in NO_DEADLINE_PHRASES:
        return None

    raw = raw.strip()
    formats = [
        "%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d",
        "%d %B %Y", "%B %d, %Y", "%d-%b-%Y",
        "%d %b %Y",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return None


def _classify(days: int | None) -> str:
    if days is None:
        return "unknown"
    if days < 0:
        return "expired"
    if days <= 30:
        return "urgent"
    if days <= 90:
        return "soon"
    return "open"


def _urgency_emoji(urgency: str) -> str:
    return {
        "urgent":  "🔴",
        "soon":    "🟡",
        "open":    "🟢",
        "expired": "⛔",
        "unknown": "⚪",
    }.get(urgency, "⚪")


def track_deadlines(state: AgentState) -> AgentState:
    """
    LangGraph node — adds deadline_urgency and days_remaining
    to each eligible scheme.
    """
    eligible = state.get("eligible_schemes", [])
    today    = date.today()

    updated: List[EligibleScheme] = []
    for scheme in eligible:
        deadline_raw = scheme.get("deadline", "")
        deadline_dt  = _parse_date(str(deadline_raw))

        if deadline_dt:
            days      = (deadline_dt - today).days
            urgency   = _classify(days)
        else:
            days      = None
            urgency   = "unknown"

        updated.append({
            **scheme,
            "deadline_urgency": urgency,
            "days_remaining":   days if days is not None else -1,
        })

        logger.debug(
            f"{_urgency_emoji(urgency)} {scheme.get('name', '')} — "
            f"deadline: {deadline_raw or 'N/A'} | urgency: {urgency}"
        )

    # Re-sort: urgent first, then by eligibility score
    urgency_order = {"urgent": 0, "soon": 1, "open": 2, "unknown": 3, "expired": 4}
    updated.sort(key=lambda x: (
        urgency_order.get(x.get("deadline_urgency", "unknown"), 3),
        -x.get("eligibility_score", 0),
    ))

    return {**state, "eligible_schemes": updated}