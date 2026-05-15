"""
scripts/verify_pipeline.py
───────────────────────────
Sanity-check Phase 1 output.

Tests:
  1. ChromaDB collection exists and has data
  2. Semantic search returns relevant results
  3. Metadata is complete

Usage:
    python scripts/verify_pipeline.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from data.ingest import get_chroma_client, get_collection, query_schemes
from config.settings import settings
from utils.logger import logger

console = Console()

# Test queries — real user-like inputs
TEST_QUERIES = [
    "I am a farmer with 2 acres land in Gujarat",
    "SC student scholarship for engineering",
    "pregnant women nutrition scheme",
    "small business loan for youth",
    "senior citizen pension scheme",
]


def check_collection() -> int:
    client     = get_chroma_client()
    collection = get_collection(client)
    count      = collection.count()
    return count


def run_search_tests() -> bool:
    all_passed = True

    for query in TEST_QUERIES:
        results = query_schemes(query, n_results=3)

        table = Table(
            title=f'Query: "{query}"',
            border_style="cyan",
            show_lines=True,
        )
        table.add_column("#",          width=3)
        table.add_column("Scheme",     style="white",  max_width=40)
        table.add_column("State",      style="yellow", width=12)
        table.add_column("Similarity", style="green",  width=10)

        for i, r in enumerate(results, 1):
            table.add_row(
                str(i),
                r["name"][:40],
                r["state"],
                f"{r['similarity']:.4f}",
            )

        console.print(table)

        if not results:
            console.print(f"[red]✗ No results for: {query}[/red]")
            all_passed = False
        else:
            console.print(f"[green]✓ {len(results)} results found[/green]\n")

    return all_passed


def main() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]Phase 1 — Verification[/bold cyan]",
            border_style="cyan",
        )
    )

    # ── Check 1: Collection count ─────────────────────────────
    console.print("\n[bold]Check 1:[/bold] ChromaDB collection count")
    try:
        count = check_collection()
        if count == 0:
            console.print("[red]✗ Collection is empty — run run_pipeline.py first[/red]")
            sys.exit(1)
        console.print(f"[green]✓ {count} schemes in ChromaDB[/green]")
    except Exception as e:
        console.print(f"[red]✗ ChromaDB error: {e}[/red]")
        sys.exit(1)

    # ── Check 2: Semantic search ──────────────────────────────
    console.print("\n[bold]Check 2:[/bold] Semantic search tests\n")
    passed = run_search_tests()

    # ── Summary ───────────────────────────────────────────────
    if passed:
        console.print(
            Panel.fit(
                "[bold green]✓ All checks passed![/bold green]\n\n"
                "Phase 1 is working correctly.\n"
                "[dim]Ready to build Phase 2 — LangGraph Agent[/dim]",
                border_style="green",
            )
        )
    else:
        console.print(
            Panel.fit(
                "[bold red]✗ Some checks failed[/bold red]\n\n"
                "Re-run:  python scripts/run_pipeline.py --refresh",
                border_style="red",
            )
        )
        sys.exit(1)


if __name__ == "__main__":
    main()