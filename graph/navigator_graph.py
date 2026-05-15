"""
graph/navigator_graph.py — Updated with multilingual support
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from langgraph.graph import END, StateGraph
from graph.state import AgentState
from agents.profile_extractor import extract_profile
from agents.followup_asker import ask_followup, needs_followup
from agents.scheme_retriever import retrieve_schemes
from agents.eligibility_checker import check_eligibility
from agents.deadline_tracker import track_deadlines
from agents.document_advisor import advise_documents
from agents.response_formatter import format_response
from utils.logger import logger

# Try importing translator — graceful fallback if langdetect not installed
try:
    from utils.translator import translate_pipeline, from_english
    TRANSLATION_ENABLED = True
    logger.info("Multilingual translation enabled")
except ImportError:
    TRANSLATION_ENABLED = False
    logger.warning("Translation not available — install: pip install deep-translator langdetect")


def translate_input(state: AgentState) -> AgentState:
    """Node: detect language + translate input to English."""
    if not TRANSLATION_ENABLED:
        return {**state, "detected_language": "en"}

    raw = state.get("raw_input", "")
    english, lang = translate_pipeline(raw)

    if lang != "en":
        logger.info(f"Translated input [{lang}→en]: '{raw[:40]}' → '{english[:40]}'")

    return {
        **state,
        "raw_input":         english,        # agent works in English
        "detected_language": lang,
        "_original_input":   raw,            # preserve original
    }


def translate_output(state: AgentState) -> AgentState:
    """Node: translate response back to user's language."""
    lang = state.get("detected_language", "en")
    if not TRANSLATION_ENABLED or lang == "en":
        return state

    # Translate followup question
    followup = state.get("followup_question")
    if followup:
        translated_followup = from_english(followup, lang)
        return {**state, "followup_question": translated_followup}

    # Translate final response
    response = state.get("final_response", "")
    if response:
        translated = from_english(response, lang)
        return {**state, "final_response": translated}

    return state


def build_graph():
    graph = StateGraph(AgentState)

    graph.add_node("translate_input",   translate_input)
    graph.add_node("extract_profile",   extract_profile)
    graph.add_node("ask_followup",      ask_followup)
    graph.add_node("retrieve_schemes",  retrieve_schemes)
    graph.add_node("check_eligibility", check_eligibility)
    graph.add_node("track_deadlines",   track_deadlines)
    graph.add_node("advise_documents",  advise_documents)
    graph.add_node("format_response",   format_response)
    graph.add_node("translate_output",  translate_output)

    graph.set_entry_point("translate_input")
    graph.add_edge("translate_input", "extract_profile")

    graph.add_conditional_edges(
        "extract_profile",
        needs_followup,
        {"ask": "ask_followup", "retrieve": "retrieve_schemes"},
    )

    graph.add_edge("ask_followup",      "translate_output")
    graph.add_edge("retrieve_schemes",  "check_eligibility")
    graph.add_edge("check_eligibility", "track_deadlines")
    graph.add_edge("track_deadlines",   "advise_documents")
    graph.add_edge("advise_documents",  "format_response")
    graph.add_edge("format_response",   "translate_output")
    graph.add_edge("translate_output",  END)

    return graph.compile()


_graph = None

def get_graph():
    global _graph
    if _graph is None:
        _graph = build_graph()
        logger.info("Navigator graph compiled")
    return _graph


def run_agent(user_input: str, existing_profile: dict | None = None) -> AgentState:
    graph = get_graph()
    result = graph.invoke({
        "raw_input": user_input,
        "profile":   existing_profile or {},
    })
    return result