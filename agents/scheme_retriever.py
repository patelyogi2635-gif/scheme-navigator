"""
agents/scheme_retriever.py
───────────────────────────
Node 3: Semantic search over ChromaDB to get candidate schemes.

Builds a rich query from UserProfile → embeds → retrieves top K.
Applies fast metadata pre-filters (state, income) before LLM step.
"""
from __future__ import annotations

from typing import Any, Dict, List

from sentence_transformers import SentenceTransformer

from config.settings import settings
from data.ingest import get_chroma_client, get_collection
from graph.state import AgentState
from utils.logger import logger

_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
    return _model


def _build_query(profile: Dict) -> str:
    """
    Convert profile dict → rich natural-language query.
    More context = better semantic retrieval.
    """
    parts = []

    occ = profile.get("occupation", "")
    if occ:
        parts.append(f"I am a {occ}")

    land = profile.get("land_acres")
    if land:
        parts.append(f"with {land} acres of land")

    state = profile.get("state", "")
    if state:
        parts.append(f"in {state}")

    income = profile.get("annual_income")
    if income:
        parts.append(f"annual income ₹{income:,.0f}")

    age = profile.get("age")
    if age:
        parts.append(f"age {age}")

    gender = profile.get("gender", "")
    if gender:
        parts.append(gender)

    caste = profile.get("caste_category", "")
    if caste and caste != "General":
        parts.append(f"{caste} category")

    if profile.get("is_disabled"):
        pct = profile.get("disability_percent", "")
        parts.append(f"disabled {pct}%" if pct else "disabled person")

    if profile.get("is_bpl"):
        parts.append("BPL card holder below poverty line")

    edu = profile.get("education_level", "")
    if edu:
        parts.append(f"education {edu}")

    religion = profile.get("religion", "")
    if religion and religion.lower() not in ("hindu", ""):
        parts.append(f"religion {religion}")

    # Fallback to raw input if profile is sparse
    if len(parts) < 2:
        raw = profile.get("raw_input", "")
        if raw:
            return raw

    return " ".join(parts)


def _metadata_pre_filter(schemes: List[Dict], profile: Dict) -> List[Dict]:
    """
    Fast pre-filter on metadata — removes obviously ineligible schemes
    BEFORE sending to LLM (saves tokens & time).
    """
    income = profile.get("annual_income")
    state  = profile.get("state", "").lower()

    filtered = []
    for s in schemes:
        meta = s.get("metadata", {})

        # Income hard filter: scheme has limit AND user exceeds it
        income_limit = meta.get("income_limit", -1.0)
        if income and income_limit and income_limit > 0:
            if income > income_limit * 1.1:   # 10% buffer for rounding
                logger.debug(f"Filtered out '{meta.get('name')}' — income too high")
                continue

        # State filter: scheme is state-specific and doesn't match user's state
        scheme_state = meta.get("state", "Central").lower()
        if scheme_state not in ("central", "") and state:
            if scheme_state not in state and state not in scheme_state:
                logger.debug(f"Filtered out '{meta.get('name')}' — wrong state")
                continue

        filtered.append(s)

    return filtered


def retrieve_schemes(state: AgentState) -> AgentState:
    """
    LangGraph node — retrieves candidate schemes from ChromaDB.
    """
    profile = state.get("profile", {})

    if not profile:
        return {**state, "candidate_schemes": [], "error": "Profile is empty"}

    query = _build_query(profile)
    logger.info(f"Retrieval query: '{query}'")

    try:
        client     = get_chroma_client()
        collection = get_collection(client)
        model      = _get_model()

        total_in_db = collection.count()
        if total_in_db == 0:
            return {
                **state,
                "candidate_schemes": [],
                "error": "ChromaDB is empty — run Phase 1 pipeline first",
            }

        embedding = model.encode(query).tolist()
        n_results = min(settings.RETRIEVAL_TOP_K, total_in_db)

        results = collection.query(
            query_embeddings=[embedding],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        candidates = []
        for doc, meta, dist in zip(
            results["documents"][0],
            results["metadatas"][0],
            results["distances"][0],
        ):
            candidates.append({
                "document":   doc,
                "metadata":   meta,
                "similarity": round(1 - dist, 4),
            })

        # Metadata pre-filter
        pre_filtered = _metadata_pre_filter(candidates, profile)

        logger.info(
            f"Retrieved {len(candidates)} candidates, "
            f"{len(pre_filtered)} after pre-filter"
        )

        return {**state, "candidate_schemes": pre_filtered}

    except Exception as e:
        logger.error(f"Retrieval failed: {e}")
        return {**state, "candidate_schemes": [], "error": str(e)}