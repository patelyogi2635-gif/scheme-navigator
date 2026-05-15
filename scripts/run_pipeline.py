"""
scripts/run_pipeline.py
───────────────────────
Phase 1 entry point.

Usage (PowerShell):
    python scripts/run_pipeline.py              # uses cache if exists
    python scripts/run_pipeline.py --refresh    # force re-scrape
    python scripts/run_pipeline.py --reset-db   # drop ChromaDB, re-ingest
"""
import argparse
import sys
import time
from pathlib import Path

# Make project root importable
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from config.settings import settings
from data.scraper import run_scraper
from data.ingest import ingest_schemes
from utils.logger import logger

console = Console()


def print_banner() -> None:
    console.print(
        Panel.fit(
            "[bold cyan]Government Scheme Navigator[/bold cyan]\n"
            "[dim]Phase 1 — Data Pipeline[/dim]\n\n"
            f"[white]Project  :[/white] {settings.PROJECT_NAME}\n"
            f"[white]Version  :[/white] {settings.VERSION}\n"
            f"[white]VectorDB :[/white] {settings.VECTORSTORE_DIR}\n"
            f"[white]Cache    :[/white] {settings.RAW_DATA_DIR / 'schemes_cache.json'}",
            border_style="cyan",
        )
    )


def print_summary(schemes) -> None:
    # Stats table
    from collections import Counter
    states   = Counter(s.state    for s in schemes)
    cats     = Counter(s.category for s in schemes)

    table = Table(title="Scrape Summary", border_style="green")
    table.add_column("Metric",  style="cyan",  no_wrap=True)
    table.add_column("Value",   style="white")

    table.add_row("Total schemes",        str(len(schemes)))
    table.add_row("Unique states",        str(len(states)))
    table.add_row("Central schemes",      str(states.get("Central", 0)))
    table.add_row("State schemes",        str(sum(v for k,v in states.items() if k != "Central")))
    table.add_row("Unique categories",    str(len(cats)))
    table.add_row("Top category",         cats.most_common(1)[0][0] if cats else "—")

    console.print(table)


def main() -> None:
    parser = argparse.ArgumentParser(description="Phase 1 pipeline")
    parser.add_argument("--refresh",  action="store_true", help="Force re-scrape")
    parser.add_argument("--reset-db", action="store_true", help="Drop and recreate ChromaDB")
    args = parser.parse_args()

    print_banner()
    start = time.time()

    # ── Step 1: Scrape ────────────────────────────────────────
    console.print("\n[bold]Step 1/2:[/bold] Scraping myscheme.gov.in")
    schemes = run_scraper(force_refresh=args.refresh)

    if not schemes:
        console.print("[bold red]✗ No schemes found. Exiting.[/bold red]")
        sys.exit(1)

    print_summary(schemes)

    # ── Step 2: Ingest ────────────────────────────────────────
    console.print("\n[bold]Step 2/2:[/bold] Embedding & storing in ChromaDB")
    ingest_schemes(schemes, reset=args.reset_db)

    elapsed = time.time() - start
    console.print(
        Panel.fit(
            f"[bold green]✓ Phase 1 Complete![/bold green]\n\n"
            f"Schemes scraped  : [white]{len(schemes)}[/white]\n"
            f"Time taken       : [white]{elapsed:.1f}s[/white]\n\n"
            "[dim]Next: run  python scripts/verify_pipeline.py[/dim]",
            border_style="green",
        )
    )


if __name__ == "__main__":
    main()