"""Excel + PDF exporters for scan results."""
from __future__ import annotations

import io
from datetime import datetime
from typing import List

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def build_excel(scan: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Matches"

    headers = [
        "Company", "Scrip Code", "NSE Symbol", "Headline",
        "Filing Date", "Matched Keywords", "Watchlist", "Snippet", "PDF URL",
    ]
    ws.append(headers)
    hdr_font = Font(bold=True, color="FFFFFF")
    hdr_fill = PatternFill(start_color="18181B", end_color="18181B", fill_type="solid")
    for c in ws[1]:
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(vertical="center")

    wl_fill = PatternFill(start_color="FFF9C4", end_color="FFF9C4", fill_type="solid")
    for m in scan.get("matches", []):
        row = [
            m.get("company_name") or "",
            m.get("scrip_code") or "",
            m.get("nse_symbol") or "",
            m.get("headline") or "",
            m.get("filing_date") or "",
            ", ".join(m.get("matched_keywords") or []),
            ", ".join(m.get("watchlist_names") or []),
            m.get("snippet") or "",
            m.get("pdf_url") or "",
        ]
        ws.append(row)
        if m.get("in_watchlist"):
            for c in ws[ws.max_row]:
                c.fill = wl_fill

    widths = [30, 12, 12, 60, 20, 30, 24, 80, 60]
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i)].width = w

    # Metadata sheet
    meta = wb.create_sheet("Scan Info")
    meta.append(["Scan name", scan.get("name") or ""])
    meta.append(["Source", scan.get("source") or ""])
    meta.append(["From date", scan.get("from_date") or ""])
    meta.append(["To date", scan.get("to_date") or ""])
    meta.append(["Started at", str(scan.get("started_at") or "")])
    meta.append(["Finished at", str(scan.get("finished_at") or "")])
    meta.append(["Total filings", scan.get("total_filings") or 0])
    meta.append(["Matches", scan.get("matches_count") or 0])
    meta.append(["Keywords", ", ".join(scan.get("keywords") or [])])
    meta.column_dimensions["A"].width = 22
    meta.column_dimensions["B"].width = 80

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def build_pdf(scan: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=14 * mm, rightMargin=14 * mm,
        topMargin=14 * mm, bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    title = ParagraphStyle("title", parent=styles["Heading1"], fontSize=16, spaceAfter=6)
    small = ParagraphStyle("small", parent=styles["BodyText"], fontSize=8, leading=10)
    mono = ParagraphStyle("mono", parent=small, fontName="Courier", fontSize=7.5, leading=9)

    story = []
    story.append(Paragraph(scan.get("name") or "Scan report", title))
    story.append(Paragraph(
        f"Source: <b>{scan.get('source')}</b> · Range: {scan.get('from_date')} → "
        f"{scan.get('to_date')} · Matches: <b>{scan.get('matches_count', 0)}</b> "
        f"of {scan.get('total_filings', 0)} filings",
        styles["BodyText"],
    ))
    story.append(Paragraph(
        "Keywords: " + ", ".join(scan.get("keywords") or []),
        small,
    ))
    story.append(Spacer(1, 8))

    data = [["#", "Company", "Code", "Date", "Keywords", "Headline / Snippet"]]
    for i, m in enumerate(scan.get("matches", []), start=1):
        code = m.get("scrip_code") or m.get("nse_symbol") or ""
        wl_marker = " ★" if m.get("in_watchlist") else ""
        headline_snippet = Paragraph(
            (m.get("headline") or "").replace("&", "&amp;").replace("<", "&lt;")[:200]
            + ("<br/><i>" + (m.get("snippet") or "").replace("&", "&amp;")
               .replace("<", "&lt;")[:220] + "</i>" if m.get("snippet") else ""),
            small,
        )
        data.append([
            str(i),
            Paragraph(((m.get("company_name") or "") + wl_marker).replace("&", "&amp;"), small),
            code,
            m.get("filing_date") or "",
            Paragraph(", ".join(m.get("matched_keywords") or []), mono),
            headline_snippet,
        ])

    tbl = Table(
        data,
        colWidths=[10 * mm, 42 * mm, 18 * mm, 26 * mm, 32 * mm, 62 * mm],
        repeatRows=1,
    )
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18181B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D4D4D8")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#FAFAFA")]),
    ]))
    # highlight watchlist rows
    for i, m in enumerate(scan.get("matches", []), start=1):
        if m.get("in_watchlist"):
            tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, i), (-1, i), colors.HexColor("#FEF9C3")),
            ]))
    story.append(tbl)
    story.append(Spacer(1, 10))
    story.append(Paragraph(
        f"Report generated {datetime.utcnow().isoformat(timespec='seconds')} UTC",
        small,
    ))
    doc.build(story)
    return buf.getvalue()
