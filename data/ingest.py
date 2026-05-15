"""
ChromaDB ingestion — Phase 1
─────────────────────────────
Takes validated Scheme objects → embeds → stores in ChromaDB.

Embedding model: all-MiniLM-L6-v2 (sentence-transformers)
  • ~90 MB, downloads once, runs 100% locally
  • No API key, no cost, no rate limits

ChromaDB runs fully embedded (no server process needed).
"""
from __future__ import annotations

import math
from typing import List

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer
from rich.console import Console
from rich.progress import (
    BarColumn,
    MofNCompleteColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
    TimeElapsedColumn,
)

from config.settings import settings
from data.models import Scheme
from utils.logger import logger

console = Console()


# ─────────────────────────────────────────────────────────────
# ChromaDB client  (singleton pattern)
# ─────────────────────────────────────────────────────────────
def get_chroma_client() -> chromadb.PersistentClient:
    return chromadb.PersistentClient(
        path=str(settings.VECTORSTORE_DIR),
        settings=ChromaSettings(anonymized_telemetry=False),
    )


def get_collection(client: chromadb.PersistentClient) -> chromadb.Collection:
    """
    Get-or-create the schemes collection.
    Uses cosine similarity (best for semantic text search).
    """
    return client.get_or_create_collection(
        name=settings.CHROMA_COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


# ─────────────────────────────────────────────────────────────
# Embedding model (singleton)
# ─────────────────────────────────────────────────────────────
_model: SentenceTransformer | None = None


def get_embedding_model() -> SentenceTransformer:
    global _model
    if _model is None:
        console.print(
            f"[cyan]Loading embedding model:[/cyan] {settings.EMBEDDING_MODEL}  "
            "(downloads ~90 MB on first run)"
        )
        _model = SentenceTransformer(settings.EMBEDDING_MODEL)
        console.print("[green]✓[/green] Embedding model ready")
    return _model


# ─────────────────────────────────────────────────────────────
# Core ingestion
# ─────────────────────────────────────────────────────────────
def ingest_schemes(schemes: List[Scheme], reset: bool = False) -> None:
    """
    Embed all schemes and upsert into ChromaDB.

    Args:
        schemes:  Validated Scheme objects from scraper.
        reset:    If True, drop and recreate the collection first.
    """
    if not schemes:
        logger.warning("No schemes to ingest — skipping")
        return

    client     = get_chroma_client()
    model      = get_embedding_model()

    # ── Optional reset ────────────────────────────────────────
    if reset:
        try:
            client.delete_collection(settings.CHROMA_COLLECTION_NAME)
            logger.info("Dropped existing collection for fresh ingest")
        except Exception:
            pass

    collection = get_collection(client)

    # ── Prepare data ──────────────────────────────────────────
    ids       = [s.scheme_id for s in schemes]
    documents = [s.to_document() for s in schemes]
    metadatas = [s.to_metadata() for s in schemes]

    # ── Batch embed + upsert ──────────────────────────────────
    batch_size  = settings.EMBEDDING_BATCH_SIZE
    total_batches = math.ceil(len(schemes) / batch_size)

    console.rule("[bold cyan]Phase 1 — Embedding & Ingesting[/bold cyan]")

    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        MofNCompleteColumn(),
        TaskProgressColumn(),
        TimeElapsedColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Embedding schemes...", total=total_batches)

        for i in range(0, len(schemes), batch_size):
            batch_docs  = documents[i : i + batch_size]
            batch_ids   = ids[i : i + batch_size]
            batch_meta  = metadatas[i : i + batch_size]

            # embed
            embeddings = model.encode(
                batch_docs,
                batch_size=batch_size,
                show_progress_bar=False,
            ).tolist()

            # upsert (add-or-update)
            collection.upsert(
                ids=batch_ids,
                documents=batch_docs,
                embeddings=embeddings,
                metadatas=batch_meta,
            )

            progress.advance(task)
            progress.update(
                task,
                description=(
                    f"Batch {i // batch_size + 1}/{total_batches}  "
                    f"({min(i + batch_size, len(schemes))}/{len(schemes)} schemes)"
                ),
            )

    final_count = collection.count()
    logger.info(f"Ingest complete — {final_count} schemes stored in ChromaDB")
    console.print(
        f"\n[bold green]✓ ChromaDB populated:[/bold green] "
        f"[white]{final_count}[/white] schemes in "
        f"[cyan]{settings.VECTORSTORE_DIR}[/cyan]"
    )


# ─────────────────────────────────────────────────────────────
# Query helper (used in verify script)
# ─────────────────────────────────────────────────────────────
def query_schemes(query: str, n_results: int = 5) -> List[dict]:
    """
    Semantic search over the ChromaDB collection.
    Returns list of metadata dicts for matched schemes.
    """
    client     = get_chroma_client()
    collection = get_collection(client)
    model      = get_embedding_model()

    embedding = model.encode(query).tolist()

    results = collection.query(
        query_embeddings=[embedding],
        n_results=min(n_results, collection.count()),
        include=["documents", "metadatas", "distances"],
    )

    output = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        output.append({
            "name":       meta.get("name", ""),
            "state":      meta.get("state", ""),
            "ministry":   meta.get("ministry", ""),
            "category":   meta.get("category", ""),
            "apply_url":  meta.get("apply_url", ""),
            "similarity": round(1 - dist, 4),   # cosine: 1=identical
            "snippet":    doc[:200] + "..." if len(doc) > 200 else doc,
        })

    return output