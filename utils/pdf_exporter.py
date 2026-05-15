"""
utils/pdf_exporter.py — PDF scheme checklist generator
Uses fpdf2 (free, no API key).

Generates a clean, printable PDF with:
  - User profile summary
  - Each eligible scheme card
  - Document checklist (have / missing)
  - Apply links
"""
from __future__ import annotations
from pathlib import Path
from datetime import datetime
from typing import List
from fpdf import FPDF, XPos, YPos
from utils.logger import logger


class YojanaPDF(FPDF):
    def header(self):
        self.set_fill_color(247, 127, 17)       # saffron
        self.rect(0, 0, 210, 18, "F")
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(255, 255, 255)
        self.set_y(4)
        self.cell(0, 10, "YojanaAI - Government Scheme Report", align="C")
        self.set_text_color(0, 0, 0)
        self.ln(16)

    def footer(self):
        self.set_y(-14)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"YojanaAI  |  myscheme.gov.in  |  Helpline: 14567  |  Page {self.page_no()}", align="C")


def _safe(text: str) -> str:
    """Remove non-latin1 chars that fpdf can't render."""
    return text.encode("latin-1", errors="replace").decode("latin-1")


def generate_pdf(
    profile: dict,
    schemes: list,
    output_path: str | Path,
) -> Path:
    """
    Generate PDF report.

    Args:
        profile:     UserProfile dict
        schemes:     List of EligibleScheme dicts
        output_path: Where to save the PDF

    Returns:
        Path to generated PDF
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    pdf = YojanaPDF()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()

    # ── Profile summary ───────────────────────────────────────
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 8, "Your Profile", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1)

    profile_fields = [
        ("Occupation",   profile.get("occupation", "—")),
        ("State",        profile.get("state", "—")),
        ("Annual Income",f"Rs. {profile.get('annual_income', '—'):,}" if profile.get("annual_income") else "—"),
        ("Age",          str(profile.get("age", "—"))),
        ("Gender",       profile.get("gender", "—")),
        ("Category",     profile.get("caste_category", "—")),
        ("BPL Card",     "Yes" if profile.get("is_bpl") else "No"),
        ("Land",         f"{profile.get('land_acres')} acres" if profile.get("land_acres") else "—"),
    ]

    pdf.set_font("Helvetica", "", 9)
    pdf.set_fill_color(248, 250, 252)
    col_w = 90
    for label, val in profile_fields:
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(col_w, 6, _safe(f"  {label}:"), fill=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.cell(col_w, 6, _safe(str(val)), fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # ── Summary line ──────────────────────────────────────────
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(247, 127, 17)
    pdf.cell(0, 8, _safe(f"Found {len(schemes)} Eligible Schemes"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(15, 23, 42)
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, _safe(f"Generated: {datetime.now().strftime('%d %b %Y, %I:%M %p')}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    # ── Scheme cards ──────────────────────────────────────────
    URGENCY_LABELS = {
        "urgent": "!! URGENT",
        "soon":   "SOON",
        "open":   "OPEN",
        "unknown":"OPEN",
        "expired":"EXPIRED",
    }

    for i, s in enumerate(schemes, 1):
        # Card header
        urgency = s.get("deadline_urgency", "unknown")
        urg_label = URGENCY_LABELS.get(urgency, "OPEN")
        score = s.get("eligibility_score", 0)

        if urgency == "urgent":
            pdf.set_fill_color(254, 226, 226)
        elif urgency == "soon":
            pdf.set_fill_color(255, 247, 237)
        else:
            pdf.set_fill_color(240, 253, 244)

        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 7, _safe(f"  {i}. {s.get('name','')}  [{urg_label}]  {score}/100"), fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_fill_color(255, 255, 255)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(71, 85, 105)
        pdf.cell(0, 5, _safe(f"  Ministry: {s.get('ministry','')}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Why eligible
        reason = s.get("eligibility_reason", "")
        if reason:
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(20, 5, "  Why:")
            pdf.set_font("Helvetica", "", 8)
            pdf.multi_cell(0, 5, _safe(reason[:200]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Benefits
        benefits = s.get("benefits", "")
        if benefits:
            pdf.set_font("Helvetica", "B", 8)
            pdf.cell(20, 5, "  Benefit:")
            pdf.set_font("Helvetica", "", 8)
            pdf.multi_cell(0, 5, _safe(benefits[:180]), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Documents
        have    = s.get("already_have", [])
        missing = s.get("missing_documents", [])

        if have:
            pdf.set_font("Helvetica", "B", 8)
            pdf.set_text_color(22, 101, 52)
            pdf.cell(0, 5, _safe(f"  Documents you have ({len(have)}): {', '.join(have[:4])}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        if missing:
            pdf.set_text_color(153, 27, 27)
            pdf.cell(0, 5, _safe(f"  Still needed ({len(missing)}): {', '.join(missing[:4])}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        else:
            pdf.set_text_color(22, 101, 52)
            pdf.cell(0, 5, "  All required documents ready!", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Apply link
        pdf.set_text_color(247, 127, 17)
        pdf.cell(0, 5, _safe(f"  Apply: {s.get('apply_url','')}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        pdf.set_text_color(15, 23, 42)
        pdf.ln(3)

    pdf.output(str(output_path))
    logger.info(f"PDF generated: {output_path}")
    return output_path