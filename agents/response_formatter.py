"""
agents/response_formatter.py
─────────────────────────────
Node 7 (final): Converts eligible_schemes into a clean
human-readable text response.

Produces both:
  - formatted_text  (for Streamlit rich display)
  - plain_text      (for WhatsApp / API)
"""
from __future__ import annotations

from typing import List

from graph.state import AgentState, EligibleScheme
from utils.logger import logger

URGENCY_LABELS = {
    "urgent":  "🔴 URGENT",
    "soon":    "🟡 SOON",
    "open":    "🟢 OPEN",
    "expired": "⛔ EXPIRED",
    "unknown": "⚪",
}


def _deadline_line(scheme: EligibleScheme) -> str:
    urgency = scheme.get("deadline_urgency", "unknown")
    days    = scheme.get("days_remaining", -1)
    label   = URGENCY_LABELS.get(urgency, "⚪")

    if urgency == "urgent":
        return f"{label} — Closes in {days} days!"
    if urgency == "soon":
        return f"{label} — Closes in {days} days"
    if urgency == "expired":
        return f"{label} — Application period has ended"
    if urgency == "open" and days > 0:
        return f"{label} — {days} days remaining"
    return ""


def _format_scheme_card(idx: int, scheme: EligibleScheme) -> str:
    lines = []

    # ── Header ────────────────────────────────────────────────
    deadline_line = _deadline_line(scheme)
    if deadline_line:
        lines.append(deadline_line)

    lines.append(f"{'─' * 50}")
    lines.append(f"📌 {idx}. {scheme.get('name', '')}")

    ministry = scheme.get("ministry", "")
    if ministry:
        lines.append(f"   Ministry: {ministry}")

    score = scheme.get("eligibility_score", 0)
    lines.append(f"   Match Score: {score}/100")

    # ── Why eligible ──────────────────────────────────────────
    reason = scheme.get("eligibility_reason", "")
    if reason:
        lines.append(f"\n✅ Why you qualify:")
        lines.append(f"   {reason}")

    # ── Benefit ───────────────────────────────────────────────
    benefits = scheme.get("benefits", "")
    if benefits:
        lines.append(f"\n💰 Benefit:")
        lines.append(f"   {benefits[:200]}")

    # ── Documents ─────────────────────────────────────────────
    missing = scheme.get("missing_documents", [])
    have    = scheme.get("already_have", [])

    if have:
        lines.append(f"\n✅ Documents you already have ({len(have)}):")
        for d in have[:5]:
            lines.append(f"   • {d}")

    if missing:
        lines.append(f"\n❗ Documents still needed ({len(missing)}):")
        for d in missing[:5]:
            lines.append(f"   • {d}")
    else:
        lines.append(f"\n✅ You likely have all required documents!")

    # ── Apply link ────────────────────────────────────────────
    apply_url = scheme.get("apply_url", "")
    if apply_url:
        lines.append(f"\n🔗 Apply: {apply_url}")

    return "\n".join(lines)


def format_response(state: AgentState) -> AgentState:
    """
    LangGraph node — builds the final response string.
    """
    eligible = state.get("eligible_schemes", [])
    profile  = state.get("profile", {})

    if not eligible:
        response = (
            "😔 No matching schemes found based on your profile.\n\n"
            "Try providing more details:\n"
            "• Your state (e.g. Gujarat, Maharashtra)\n"
            "• Annual family income\n"
            "• Caste category (SC/ST/OBC/General)\n"
            "• Specific need (health, education, housing, etc.)"
        )
        return {**state, "final_response": response}

    lines = []

    # ── Summary header ────────────────────────────────────────
    name_part = ""
    occ = profile.get("occupation", "")
    state_name = profile.get("state", "")
    if occ:
        name_part += f" for a {occ}"
    if state_name:
        name_part += f" in {state_name}"

    urgent_count = sum(
        1 for s in eligible
        if s.get("deadline_urgency") == "urgent"
    )

    lines.append(f"🇮🇳 Found {len(eligible)} schemes you may qualify for{name_part}!")

    if urgent_count:
        lines.append(f"⚠️  {urgent_count} scheme(s) closing SOON — apply immediately!")

    lines.append("")

    # ── Scheme cards ──────────────────────────────────────────
    for i, scheme in enumerate(eligible[:10], 1):   # max 10 shown
        lines.append(_format_scheme_card(i, scheme))
        lines.append("")

    # ── Footer ────────────────────────────────────────────────
    lines.append("─" * 50)
    lines.append("💡 Tip: Visit myscheme.gov.in for complete scheme details.")
    lines.append("📞 Helpline: 14567 (free, government scheme guidance)")

    response = "\n".join(lines)
    logger.info(f"Response formatted — {len(eligible)} schemes, {len(response)} chars")

    return {**state, "final_response": response}