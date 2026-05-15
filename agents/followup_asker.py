"""
agents/followup_asker.py — Fixed
Smarter: proceeds without occupation if enough context exists.
"""
from __future__ import annotations
from graph.state import AgentState
from utils.logger import logger

FIELD_QUESTIONS = {
    "occupation":    "What is your occupation? (e.g. farmer, student, daily wage worker, housewife, self-employed)",
    "state":         "Which state are you from? (e.g. Gujarat, Maharashtra, Rajasthan)",
    "annual_income": "What is your approximate annual family income? (e.g. ₹1 lakh, ₹2.5 lakh)",
    "age":           "How old are you?",
    "caste_category":"What is your caste category? (General / OBC / SC / ST)",
}

# Keywords in raw_input that imply occupation — skip asking if found
OCCUPATION_SIGNALS = [
    "widow", "widower", "retired", "pensioner", "pregnant", "expecting",
    "business", "shop", "enterprise", "startup", "housewife", "homemaker",
    "unemployed", "job seeker", "daily wage", "labourer", "worker",
    "farmer", "student", "salaried", "teacher", "doctor", "engineer",
]


def ask_followup(state: AgentState) -> AgentState:
    missing = state.get("missing_fields", [])
    question = next((FIELD_QUESTIONS[f] for f in FIELD_QUESTIONS if f in missing), None)
    logger.info(f"Followup question: {question}")
    return {**state, "followup_question": question}


def needs_followup(state: AgentState) -> str:
    missing   = state.get("missing_fields", [])
    profile   = state.get("profile", {})
    raw_input = profile.get("raw_input", "").lower()

    # Always need state
    if "state" in missing:
        return "ask"

    # Check if occupation can be inferred from raw text even if LLM missed it
    if "occupation" in missing:
        has_signal = any(sig in raw_input for sig in OCCUPATION_SIGNALS)
        if has_signal:
            # Re-infer occupation from signals
            for sig, occ in [
                ("widow", "housewife"), ("widower", "housewife"),
                ("retired", "retired"), ("pensioner", "retired"),
                ("pregnant", "housewife"), ("expecting", "housewife"),
                ("business", "self-employed"), ("enterprise", "self-employed"),
                ("housewife", "housewife"), ("homemaker", "housewife"),
                ("unemployed", "unemployed"), ("daily wage", "daily wage worker"),
                ("farmer", "farmer"), ("student", "student"),
                ("salaried", "salaried"),
            ]:
                if sig in raw_input:
                    profile["occupation"] = occ
                    logger.info(f"Inferred occupation '{occ}' from signal '{sig}'")
                    break
            missing = [f for f in missing if f != "occupation"]
            state = {**state, "profile": profile, "missing_fields": missing}

        if "occupation" in missing:
            return "ask"

    return "retrieve"