"""
PDF and Excel Election Report Generators (ReportLab & OpenPyXL).
"""

import io
from datetime import datetime, timezone
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_pdf_report(result: dict[str, Any]) -> bytes:
    """Render an official election tally PDF report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title="SmartVote Election Report")
    styles = getSampleStyleSheet()
    story = []

    election = result["election"]
    story.append(Paragraph("SmartVote — Official Election Report", styles["Title"]))
    story.append(Spacer(1, 8))
    story.append(Paragraph(f"<b>Election:</b> {election.get('title', '')}", styles["Normal"]))
    story.append(Paragraph(f"<b>Category:</b> {election.get('category', 'General')} | <b>Status:</b> {election.get('status', '')}", styles["Normal"]))
    story.append(Paragraph(f"<b>Total Votes Cast:</b> {result['total_votes']} | <b>Eligible Voters:</b> {result['eligible_voters']} | <b>Turnout:</b> {result['turnout_percentage']}%", styles["Normal"]))
    story.append(Paragraph(f"<b>Generated (UTC):</b> {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}", styles["Normal"]))
    story.append(Spacer(1, 14))

    if result.get("winner"):
        w = result["winner"]
        story.append(Paragraph(f"<b>Leading / Winner:</b> {w['full_name']} ({w['vote_count']} votes, {w['vote_percentage']}%)", styles["Heading3"]))
        story.append(Spacer(1, 8))
    elif result.get("is_tie"):
        story.append(Paragraph("<b>Result Status:</b> Tied lead between top candidates.", styles["Heading3"]))
        story.append(Spacer(1, 8))

    table_data = [["Rank", "Candidate", "Department", "Organisation", "Votes", "Share (%)"]]
    for idx, c in enumerate(result.get("candidates", []), start=1):
        table_data.append([
            str(idx),
            c["full_name"],
            c.get("department") or "—",
            c.get("organization") or "—",
            str(c["vote_count"]),
            f"{c['vote_percentage']}%",
        ])

    table = Table(table_data, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14213D")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("PADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(table)
    doc.build(story)
    return buf.getvalue()


def generate_excel_report(result: dict[str, Any]) -> bytes:
    """Render an election tally Excel (.xlsx) workbook."""
    wb = Workbook()
    ws_summary = wb.active
    ws_summary.title = "Summary"

    election = result["election"]
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor="14213D")

    summary_rows = [
        ("Election Title", election.get("title", "")),
        ("Category", election.get("category", "General")),
        ("Department", election.get("department") or "All Departments"),
        ("Status", election.get("status", "")),
        ("Published", "Yes" if election.get("results_published") else "No"),
        ("Total Votes Cast", result["total_votes"]),
        ("Eligible Voters", result["eligible_voters"]),
        ("Turnout (%)", result["turnout_percentage"]),
        ("Generated UTC", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")),
    ]
    for label, val in summary_rows:
        ws_summary.append([label, val])
    ws_summary.column_dimensions["A"].width = 24
    ws_summary.column_dimensions["B"].width = 48

    ws_tally = wb.create_sheet("Candidate Tally")
    headers = ["Rank", "Candidate Name", "Department", "Organisation", "Votes", "Percentage (%)"]
    ws_tally.append(headers)
    for cell in ws_tally[1]:
        cell.font = header_font
        cell.fill = header_fill

    for idx, c in enumerate(result.get("candidates", []), start=1):
        ws_tally.append([
            idx,
            c["full_name"],
            c.get("department") or "",
            c.get("organization") or "",
            c["vote_count"],
            c["vote_percentage"],
        ])

    for col in ("A", "B", "C", "D", "E", "F"):
        ws_tally.column_dimensions[col].width = 22

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
