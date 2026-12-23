"""PDF and Excel output shared by every report."""
import io
from xml.sax.saxutils import escape
from flask import current_app, send_file
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from . import services


def _safe_cell(v):
    if v is None:
        return ""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v  # prevent spreadsheet formula injection
    return v


def excel(title, headers, rows, filename):
    wb = Workbook()
    ws = wb.active
    ws.title = title[:31].replace("/", "-").replace(":", "")
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="4F46E5")
    for row in rows:
        ws.append([_safe_cell(v) for v in row])
    for i, col in enumerate(ws.columns):
        ws.column_dimensions[col[0].column_letter].width = min(45, max(12, max(len(str(c.value or "")) for c in col) + 2))
        for c in col[1:]:
            c.alignment = Alignment(vertical="top")
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=filename + ".xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


def pdf(title, headers, rows, filename, meta=(), wide=None):
    buf = io.BytesIO()
    wide = len(headers) > 5 if wide is None else wide
    size = landscape(A4) if wide else A4
    doc = SimpleDocTemplate(buf, pagesize=size, leftMargin=32, rightMargin=32, topMargin=32, bottomMargin=32, title=title)
    st = getSampleStyleSheet()
    cell = st["BodyText"].clone("cell", fontSize=8.5, leading=11)
    head = cell.clone("head", textColor=colors.white, fontName="Helvetica-Bold")
    p = lambda v, s=cell: Paragraph(escape("" if v is None else str(v)).replace("₹", "Rs. "), s)
    story = [p(current_app.config["COLLEGE_NAME"], st["Title"]), p(title, st["Heading2"])]
    story += [p(line, st["Normal"]) for line in meta]
    story.append(Spacer(1, 10))
    if rows:
        t = Table([[p(h, head) for h in headers]] + [[p(v) for v in r] for r in rows], repeatRows=1,
                  colWidths=[(size[0] - 64) / len(headers)] * len(headers))
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#4F46E5")),
                               ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")])]))
        story.append(t)
    else:
        story.append(p("No records.", st["Normal"]))
    story += [Spacer(1, 14), p(f"Generated on {services.now():%d %b %Y %H:%M}", st["Italic"])]
    doc.build(story)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=filename + ".pdf", mimetype="application/pdf")


def export(fmt, title, headers, rows, filename, meta=()):
    return excel(title, headers, rows, filename) if fmt == "xlsx" else pdf(title, headers, rows, filename, meta)
