"""
scripts/test_agent.py
──────────────────────
Phase 2 test — runs the full agent pipeline on sample queries.

Usage:
    python scripts/test_agent.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

from graph.navigator_graph import run_agent
from utils.logger import logger

console = Console()

TEST_INPUTS = [
    "I am a farmer with 2 acres of land in Gujarat. My annual income is around 1.5 lakh.",
    "I am an SC student studying engineering in Maharashtra. Family income is 2 lakh per year.",
    "I am a 65 year old widow living in Rajasthan. I have a BPL card.",
    "I want to start a small business. I am from OBC category, age 28, in UP.",
    "Pregnant woman, 24 years old, Bihar, below poverty line.",
]


def run_test(query: str) -> None:
    console.rule(f"[bold cyan]Query[/bold cyan]")
    console.print(f"[white]{query}[/white]\n")

    result = run_agent(query)

    # Check if followup needed
    followup = result.get("followup_question")
    if followup:
        console.print(Panel(
            f"[yellow]🤖 Agent needs more info:[/yellow]\n\n{followup}",
            border_style="yellow",
        ))
        return

    # Print final response
    response = result.get("final_response", "No response generated")
    console.print(Panel(response, border_style="green", title="Agent Response"))

    # Debug info
    n_eligible  = len(result.get("eligible_schemes", []))
    n_candidates = len(result.get("candidate_schemes", []))
    profile     = result.get("profile", {})
    console.print(
        f"[dim]Profile extracted: {profile}\n"
        f"Candidates: {n_candidates} → Eligible: {n_eligible}[/dim]\n"
    )


def main() -> None:
    console.print(Panel.fit(
        "[bold cyan]Phase 2 — Agent Test[/bold cyan]\n"
        "[dim]Running full LangGraph pipeline on sample queries[/dim]",
        border_style="cyan",
    ))

    for i, query in enumerate(TEST_INPUTS, 1):
        console.print(Rule(f"[bold]Test {i}/{len(TEST_INPUTS)}[/bold]"))
        try:
            run_test(query)
        except Exception as e:
            console.print(f"[red]✗ Error: {e}[/red]")
        console.print()

    console.print(Panel.fit(
        "[bold green]✓ Phase 2 tests complete![/bold green]\n"
        "[dim]Next: run  python scripts/run_streamlit.py[/dim]",
        border_style="green",
    ))


if __name__ == "__main__":
    main()