"""
scripts/test_api.py
────────────────────
Tests FastAPI endpoints directly.
Run AFTER starting:  uvicorn api.main:app --reload --port 8000

Usage:
    python scripts/test_api.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()
BASE = "http://localhost:8000"

TESTS = [
    ("Farmer Gujarat",    "I am a farmer with 2 acres in Gujarat, income 1.5 lakh"),
    ("SC Student",        "SC student, engineering, Maharashtra, 2 lakh income"),
    ("Widow BPL",         "65 year old widow, BPL card, Rajasthan"),
    ("Business OBC",      "want to start a business, OBC, age 28, UP"),
    ("Pregnant BPL",      "pregnant woman, BPL, Bihar"),
]

def test_health():
    r = requests.get(f"{BASE}/health", timeout=5)
    assert r.status_code == 200
    console.print("[green]✓ /health OK[/green]")

def test_query(label, message):
    r = requests.post(f"{BASE}/query", json={"message": message, "session_id": f"test-{label}"}, timeout=60)
    assert r.status_code == 200
    d = r.json()
    table = Table(title=f"[cyan]{label}[/cyan]: {message[:50]}", border_style="green", show_lines=True)
    table.add_column("Field", style="cyan", width=20)
    table.add_column("Value", style="white")
    table.add_row("Profile",    str(d.get("profile",{})))
    table.add_row("Followup?",  d.get("followup_question") or "—")
    table.add_row("Schemes",    str(d.get("scheme_count",0)))
    if d.get("eligible_schemes"):
        for s in d["eligible_schemes"][:3]:
            table.add_row(f"  ✅ {s.get('eligibility_score')}/100", s.get("name",""))
    console.print(table)

def main():
    console.print(Panel.fit("[bold cyan]Phase 4A — FastAPI Test[/bold cyan]", border_style="cyan"))
    try:
        test_health()
    except Exception as e:
        console.print(f"[red]✗ API not running. Start it first:\n  uvicorn api.main:app --reload --port 8000\n\nError: {e}[/red]")
        sys.exit(1)

    for label, msg in TESTS:
        try:
            test_query(label, msg)
        except Exception as e:
            console.print(f"[red]✗ {label}: {e}[/red]")

    console.print(Panel.fit("[bold green]✓ API tests complete![/bold green]", border_style="green"))

if __name__ == "__main__":
    main()