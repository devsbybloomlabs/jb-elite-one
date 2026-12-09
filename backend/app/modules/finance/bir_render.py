"""Downloads for the BIR forms (P14C): a BIR-style PDF (header with form number, period and TIN, boxed items with item
numbers, the schedules after), an Excel workbook and CSV. Text cells go through the export formula-injection guard.
The layout is a PLACEHOLDER until JB Elite's accountant confirms it against the current BIR forms."""

import csv
import io
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.export import safe_text


def _num(v) -> float:
    return round(int(v or 0) / 100, 2)


def _text(kind: str, v) -> str:
    if v is None or v == "":
        return ""
    if kind == "money":
        n = int(v) / 100
        return f"({abs(n):,.2f})" if n < 0 else f"{n:,.2f}"
    if kind == "pct":
        return f"{float(v):g}%"
    return str(v)


def _xl(kind: str, v):
    if v is None:
        return ""
    if kind == "money":
        return _num(v)
    if kind == "pct":
        return float(v or 0)
    return safe_text(v) if isinstance(v, str) else v


def _total_cells(s: dict) -> list:
    return [("Total" if i == 0 else (_num(s["totals"][c["key"]]) if c["kind"] == "money" and c["key"] in s["totals"] else None))
            for i, c in enumerate(s["columns"])]


# ---------- CSV and Excel ----------

def render_csv(view: dict, schedule: str | None = None) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    if schedule:
        s = next(x for x in view["schedules"] if x["key"] == schedule)
        w.writerow([c["label"] for c in s["columns"]])
        for r in s["rows"]:
            w.writerow([_xl(c["kind"], r.get(c["key"])) for c in s["columns"]])
        if s.get("totals"):
            w.writerow(_total_cells(s))
    else:
        w.writerow(["Item no.", "Item", "Value", "Source"])
        for p in view["parts"]:
            for f in p["fields"]:
                w.writerow([f["no"], safe_text(f["label"]), _xl(f["kind"], f["value"]), "Edited by hand" if f["overridden"] else "Computed"])
    return ("﻿" + buf.getvalue()).encode()


def render_xlsx(view: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = f"BIR {view['form']}"[:31]
    ws.append([f"BIR Form {view['form']}: {view['title']}"])
    ws.append([f"{view['period_label']}" + (f" | {view['subject_label']}" if view.get("subject_label") else ""),
               f"Status: {view['status']}", "Layout is a PLACEHOLDER until confirmed by the accountant"])
    ws["A1"].font = Font(bold=True, size=13)
    ws.append([])
    ws.append(["Item no.", "Item", "Value", "Source"])
    for c in ws[4]:
        c.font = Font(bold=True)
    for p in view["parts"]:
        ws.append([safe_text(p["title"])])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        for f in p["fields"]:
            ws.append([f["no"], safe_text(f["label"]), _xl(f["kind"], f["value"]), "Edited by hand" if f["overridden"] else "Computed"])
            if f["kind"] == "money":
                ws.cell(ws.max_row, 3).number_format = '#,##0.00;(#,##0.00)'
    for col, width in (("A", 10), ("B", 78), ("C", 26), ("D", 16)):
        ws.column_dimensions[col].width = width
    if view["gaps"]:
        g = wb.create_sheet("Gaps")
        g.append(["Open gaps"])
        for x in view["gaps"]:
            g.append([safe_text(x["message"])])
        g.column_dimensions["A"].width = 120
    for s in view["schedules"]:
        sh = wb.create_sheet(s["title"][:31].replace(":", "").replace("/", " "))
        sh.append([c["label"] for c in s["columns"]])
        for c in sh[1]:
            c.font = Font(bold=True)
        for r in s["rows"]:
            sh.append([_xl(c["kind"], r.get(c["key"])) for c in s["columns"]])
        if s.get("totals"):
            sh.append(_total_cells(s))
            for c in sh[sh.max_row]:
                c.font = Font(bold=True)
        for i, c in enumerate(s["columns"], 1):
            if c["kind"] == "money":
                for row in sh.iter_rows(min_row=2, min_col=i, max_col=i):
                    row[0].number_format = '#,##0.00;(#,##0.00)'
            sh.column_dimensions[sh.cell(1, i).column_letter].width = 34 if c["kind"] == "text" else 18
        sh.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------- PDF ----------

BLUE = colors.HexColor("#1F99DD")
GREY = colors.HexColor("#555555")


def _styles():
    ss = getSampleStyleSheet()
    base = dict(parent=ss["Normal"], fontName="Helvetica", fontSize=8, leading=10)
    return {
        "p": ParagraphStyle("p", **base),
        "b": ParagraphStyle("b", **{**base, "fontName": "Helvetica-Bold"}),
        "r": ParagraphStyle("r", **{**base, "fontSize": 9, "leading": 11, "alignment": 2}),
        "t": ParagraphStyle("t", **{**base, "fontName": "Helvetica-Bold", "fontSize": 13, "leading": 16}),
        "s": ParagraphStyle("s", **{**base, "textColor": GREY}),
        "h": ParagraphStyle("h", **{**base, "fontName": "Helvetica-Bold", "fontSize": 9, "leading": 11, "textColor": colors.white}),
        "n": ParagraphStyle("n", **{**base, "fontName": "Helvetica-Oblique", "fontSize": 7, "leading": 9, "textColor": GREY}),
    }


def render_pdf(view: dict, cfg: dict) -> bytes:
    st = _styles()
    vals = {f["key"]: f["value"] for p in view["parts"] for f in p["fields"]}
    buf = io.BytesIO()
    tin = vals.get("tin") or cfg.get("tin") or "not set"
    label = f"BIR Form No. {view['form']}"

    def page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        canvas.drawString(15 * mm, 9 * mm, f"{label}  |  {view['period_label']}  |  TIN {tin}  |  {view['status'].replace('_', ' ').upper()}")
        canvas.drawRightString(195 * mm, 9 * mm, f"Page {doc.page}")
        if view["status"] != "filed":
            canvas.setFont("Helvetica-Bold", 7)
            canvas.setFillColor(colors.HexColor("#B45309"))
            canvas.drawString(15 * mm, 5.5 * mm, "Draft. Layout and item numbers are a PLACEHOLDER until the accountant confirms them against the current BIR form.")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"{label} {view['period_label']}", author=cfg.get("registered_name") or "")
    head = Table([[Paragraph(label, st["t"]), Paragraph(f"TIN<br/><b>{escape(str(tin))}</b>", st["p"]),
                   Paragraph(f"Period<br/><b>{escape(view['period_label'])}</b>", st["p"]),
                   Paragraph(f"Due<br/><b>{view['due_date']}</b>", st["p"])],
                  [Paragraph(escape(view["title"]), st["s"]), "", "", ""]], colWidths=[84 * mm, 38 * mm, 30 * mm, 28 * mm])
    head.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1, colors.black), ("LINEAFTER", (0, 0), (-2, 0), 0.5, colors.black),
                              ("SPAN", (0, 1), (-1, 1)), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EAF5FC"))]))
    story = [head, Spacer(1, 3 * mm)]
    if view.get("subject_label"):
        story += [Paragraph(f"For: <b>{escape(view['subject_label'])}</b>", st["p"]), Spacer(1, 2 * mm)]
    for part in view["parts"]:
        rows = [[Paragraph(escape(part["title"]), st["h"]), "", ""]]
        for f in part["fields"]:
            val = Paragraph(escape(_text(f["kind"], f["value"])) + (" *" if f["overridden"] else ""), st["r"])
            rows.append([Paragraph(escape(f["no"]), st["b"]), Paragraph(escape(f["label"]), st["p"]), val])
        t = Table(rows, colWidths=[12 * mm, 120 * mm, 48 * mm], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), BLUE), ("SPAN", (0, 0), (-1, 0)), ("GRID", (0, 1), (-1, -1), 0.5, colors.black),
                               ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#F3F4F6")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        story += [t, Spacer(1, 3 * mm)]
    if any(f["overridden"] for p in view["parts"] for f in p["fields"]):
        story.append(Paragraph("* Edited by hand; the computed value differs.", st["n"]))
    sig = Table([[Paragraph("I declare, under the penalties of perjury, that this return has been made in good faith, verified by me, and to the best of my "
                            "knowledge and belief is true and correct.", st["p"]), ""],
                 [Paragraph(f"<br/><br/>{escape(cfg.get('signatory_name') or '')}<br/>Signature over printed name<br/>{escape(cfg.get('signatory_title') or '')}", st["p"]),
                  Paragraph("<br/><br/>Date: ____________________<br/>Reference no.: " + escape((view.get("filing") or {}).get("reference_no") or "____________"), st["p"])]],
                colWidths=[110 * mm, 70 * mm])
    sig.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.5, colors.black), ("SPAN", (0, 0), (-1, 0)), ("LINEABOVE", (0, 1), (-1, 1), 0.5, colors.black)]))
    story += [Spacer(1, 2 * mm), KeepTogether([sig])]
    for s in view["schedules"]:
        cols = s["columns"]
        rows = [[Paragraph(escape(c["label"]), st["h"]) for c in cols]]
        for r in s["rows"]:
            rows.append([Paragraph(escape(_text(c["kind"], r.get(c["key"]))), st["r"] if c["kind"] == "money" else st["p"]) for c in cols])
        if s.get("totals"):
            rows.append([Paragraph("<b>Total</b>" if i == 0 else (f"<b>{escape(_text('money', s['totals'][c['key']]))}</b>"
                                                                   if c["key"] in s["totals"] and c["kind"] == "money" else ""),
                                   st["r"] if i else st["p"]) for i, c in enumerate(cols)])
        t = Table(rows, colWidths=[180 * mm / len(cols)] * len(cols), repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), BLUE), ("GRID", (0, 0), (-1, -1), 0.4, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                               ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
        story += [Spacer(1, 6 * mm), Paragraph(f"<b>{escape(s['title'])}</b>", st["p"]), Spacer(1, 1.5 * mm), t]
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()
