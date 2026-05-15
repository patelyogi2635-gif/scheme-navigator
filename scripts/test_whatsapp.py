"""
scripts/test_whatsapp.py
─────────────────────────
Simulates WhatsApp Twilio webhook locally — no real WhatsApp needed.
Run AFTER starting API:  uvicorn api.main:app --reload --port 8000

Usage:
    python scripts/test_whatsapp.py
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from rich.console import Console
from rich.panel import Panel
from rich.rule import Rule

console = Console()
BASE = "http://localhost:8000"

# Simulates a multi-turn WhatsApp conversation
CONVERSATION = [
    "I am a farmer with 2 acres in Gujarat",
    "My income is 1.5 lakh per year",
    "I am SC category",
]

def send_whatsapp(message: str, phone: str = "919876543210"):
    """Simulate Twilio POST to /whatsapp"""
    r = requests.post(
        f"{BASE}/whatsapp",
        data={
            "Body": message,
            "From": f"whatsapp:+{phone}",
            "To":   "whatsapp:+14155238886",
        },
        timeout=60,
    )
    return r.text   # TwiML XML

def main():
    console.print(Panel.fit("[bold cyan]Phase 4B — WhatsApp Webhook Test[/bold cyan]", border_style="cyan"))
    console.print("[dim]Simulating multi-turn WhatsApp conversation...[/dim]\n")

    for msg in CONVERSATION:
        console.rule(f"[cyan]User →[/cyan] {msg}")
        try:
            reply_xml = send_whatsapp(msg)
            # Extract text from <Message>...</Message>
            import re
            match = re.search(r"<Message>(.*?)</Message>", reply_xml, re.DOTALL)
            reply = match.group(1).strip() if match else reply_xml
            console.print(Panel(reply, title="[green]Bot Reply[/green]", border_style="green"))
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    # Test reset command
    console.rule("[yellow]User → reset[/yellow]")
    console.print(Panel(
        send_whatsapp("reset"),
        title="[yellow]Reset Response[/yellow]", border_style="yellow"
    ))

    console.print(Panel.fit("[bold green]✓ WhatsApp webhook test complete![/bold green]", border_style="green"))

if __name__ == "__main__":
    main()