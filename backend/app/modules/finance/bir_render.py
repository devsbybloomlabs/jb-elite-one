"""Downloads for the BIR forms (P14C, P15D): the PDF is the form on its own paper (the same drawing the screen shows, from
bir_sheets.py) with attachment lists after it, an Excel workbook and CSV. Text cells go through the export formula-injection guard."""

import csv
import io
import re
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.styles import Font
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.platypus import BaseDocTemplate, Flowable, Frame, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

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
               f"Status: {view['status']}", "Layout follows the official BIR form"])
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


def _styles():
    ss = getSampleStyleSheet()
    base = dict(parent=ss["Normal"], fontName="Helvetica", fontSize=8, leading=10)
    return {
        "p": ParagraphStyle("p", **base),
        "r": ParagraphStyle("r", **{**base, "fontSize": 9, "leading": 11, "alignment": 2}),
        "t": ParagraphStyle("t", **{**base, "fontName": "Helvetica-Bold", "fontSize": 13, "leading": 16}),
        "h": ParagraphStyle("h", **{**base, "fontName": "Helvetica-Bold", "fontSize": 9, "leading": 11, "textColor": colors.white}),
    }


# ---------- PDF ----------

GREY = colors.HexColor("#555555")
ASC = 0.93  # baseline below the top of a line box, as a share of the font size (the screen uses the same)


def _chars(value, fmt: str) -> str:
    s = "" if value is None else str(value)
    if fmt == "digits":
        return re.sub(r"\D", "", s)
    return s.upper()


def _amount_digits(value, kind: str) -> tuple[str, str, bool]:
    """(whole part, centavos, negative) for an amount box. A percentage has no centavos unless it has a fraction."""
    if value in (None, ""):
        return "", "", False
    if kind == "pct":
        x = float(value)
        whole = int(abs(x))
        frac = round((abs(x) - whole) * 100)
        return str(whole), (f"{frac:02d}" if frac else ""), x < 0
    n = int(value)
    return str(abs(n) // 100), f"{abs(n) % 100:02d}", n < 0


class SheetPage(Flowable):
    """One page of a BIR form drawn from the layout primitives (bir_layout), filled from the form's values."""

    def __init__(self, page: dict, size: tuple, vals: dict, kinds: dict):
        super().__init__()
        self.page, self.size, self.vals, self.kinds = page, size, vals, kinds

    def wrap(self, aw, ah):
        return self.size[0], self.size[1] - 1

    def draw(self):
        c, (w, h) = self.canv, self.size
        c.translate(0, -1)
        y = lambda v: h - v  # noqa: E731
        for it in self.page["items"]:
            t = it["t"]
            if t == "rect":
                c.setLineWidth(it["sw"] or 0.1)
                if it["fill"]:
                    c.setFillColor(colors.HexColor(it["fill"]))
                c.rect(it["x"], y(it["y"] + it["h"]), it["w"], it["h"], stroke=1 if it["sw"] else 0, fill=1 if it["fill"] else 0)
                c.setFillColor(colors.black)
            elif t == "line":
                c.setLineWidth(it["sw"])
                c.line(it["x1"], y(it["y1"]), it["x2"], y(it["y2"]))
            elif t == "circle":
                c.setLineWidth(0.6)
                c.circle(it["x"], y(it["y"]), it["r"], stroke=1, fill=0)
            elif t == "text":
                self._text(it)
            elif t == "val":
                self._val(it)

    def _font(self, bold=False, ital=False):
        return "Helvetica-Bold" if bold else ("Helvetica-Oblique" if ital else "Helvetica")

    def _text(self, it, s=None, x=None, w=None, a=None):
        c, h = self.canv, self.size[1]
        s = it["s"] if s is None else s
        sz = it["sz"]
        f = self._font(it.get("b"), it.get("i"))
        c.setFont(f, sz)
        c.setFillColor(colors.HexColor(it["fill"]) if it.get("fill") else colors.black)
        x = it["x"] if x is None else x
        w = it.get("w") if w is None else w
        a = a or it.get("a", "l")
        by = h - (it["y"] + sz * ASC)
        if a == "c" and w:
            c.drawCentredString(x + w / 2, by, s)
        elif a == "r" and w:
            c.drawRightString(x + w, by, s)
        else:
            c.drawString(x, by, s)
        c.setFillColor(colors.black)

    def _put(self, ch: str, cx: float, top: float, hh: float, sz: float, bold=True):
        c, h = self.canv, self.size[1]
        c.setFont("Helvetica-Bold" if bold else "Helvetica", sz)
        c.drawCentredString(cx, h - (top + hh / 2 + sz * 0.36), ch)

    def _val(self, it):
        c, h = self.canv, self.size[1]
        key, st = it["key"], it["st"]
        v = self.vals.get(key)
        if st == "comb":
            text, per, rows = _chars(v, it["fmt"]), it["per"], it.get("rows", 1)
            rh = it["h"] / rows
            for i, ch in enumerate(text[: per * rows]):
                x, w = it["slots"][i]
                self._put(ch, x + w / 2, it["y"] + (i // per) * rh, rh, it["sz"])
        elif st == "amt":
            whole, dec, neg = _amount_digits(v, self.kinds.get(key, "money"))
            ints, decs = it["ints"], it["decs"]
            for k, ch in enumerate(reversed(whole[-len(ints):])):
                x, w = ints[-1 - k]
                self._put(ch, x + w / 2, it["y"], it["h"], it["sz"])
            if neg and len(whole) < len(ints):
                x, w = ints[-1 - len(whole)]
                self._put("-", x + w / 2, it["y"], it["h"], it["sz"])
            for k, ch in enumerate(dec[:2]):
                x, w = decs[k]
                self._put(ch, x + w / 2, it["y"], it["h"], it["sz"])
        elif st == "pick":
            for ch in it["choices"]:
                lab = ch["label"]
                hit = bool(v) if lab == "" else (str(v or "").strip().lower() == lab.lower())
                if hit:
                    s = ch["s"]
                    c.setLineWidth(0.9)
                    c.line(ch["x"] + 1.2, h - (ch["y"] + 1.2), ch["x"] + s - 1.2, h - (ch["y"] + s - 1.2))
                    c.line(ch["x"] + 1.2, h - (ch["y"] + s - 1.2), ch["x"] + s - 1.2, h - (ch["y"] + 1.2))
        elif st == "txt":
            s = "" if v in (None, "") else str(v)
            s = s.upper() if it.get("upper") else s
            sz = it["sz"]
            while sz > 5 and stringWidth(s, "Helvetica", sz) > it["w"]:
                sz -= 0.5
            c.setFont("Helvetica", sz)
            by = h - (it["y"] + it["h"] / 2 + sz * 0.36)
            if it.get("a") == "c":
                c.drawCentredString(it["x"] + it["w"] / 2, by, s)
            else:
                c.drawString(it["x"], by, s)


def _attachment(s: dict, st) -> list:
    cols = s["columns"]
    rows = [[Paragraph(escape(c["label"]), st["h"]) for c in cols]]
    for r in s["rows"]:
        rows.append([Paragraph(escape(_text(c["kind"], r.get(c["key"]))), st["r"] if c["kind"] == "money" else st["p"]) for c in cols])
    if s.get("totals"):
        rows.append([Paragraph("<b>Total</b>" if i == 0 else (f"<b>{escape(_text('money', s['totals'][c['key']]))}</b>"
                                                               if c["key"] in s["totals"] and c["kind"] == "money" else ""),
                               st["r"] if i else st["p"]) for i, c in enumerate(cols)])
    t = Table(rows, colWidths=[180 * mm / len(cols)] * len(cols), repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#555555")), ("GRID", (0, 0), (-1, -1), 0.4, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                           ("TOPPADDING", (0, 0), (-1, -1), 1.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5)]))
    return [Paragraph(f"<b>{escape(s['title'])}</b>", st["p"]), Spacer(1, 1.5 * mm), t, Spacer(1, 6 * mm)]


def render_pdf(view: dict, cfg: dict) -> bytes:
    """The form on its own paper (8.5 x 13 inch, like BIR's forms), then any attachment lists (alphalist, QAP, sales listing)."""
    st = _styles()
    sheet = view["sheet"]
    size = (sheet["w"], sheet["h"])
    vals = {f["key"]: f["value"] for p in view["parts"] for f in p["fields"]}
    kinds = {f["key"]: f["kind"] for p in view["parts"] for f in p["fields"]}
    buf = io.BytesIO()
    label = f"BIR Form No. {view['form']}"
    note = "" if view["status"] == "filed" else "Draft prepared by JB Elite One from payroll and the books. Check every item before filing."

    def foot(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 5.5)
        canvas.setFillColor(GREY)
        canvas.drawString(18, 6, f"{label}  |  {view['period_label']}" + (f"  |  {view['subject_label']}" if view.get("subject_label") else "") + f"  |  {note}")
        canvas.restoreState()

    doc = BaseDocTemplate(buf, pagesize=size, title=f"{label} {view['period_label']}", author=cfg.get("registered_name") or "", leftMargin=0, rightMargin=0, topMargin=0, bottomMargin=0)
    doc.addPageTemplates([
        PageTemplate(id="sheet", frames=[Frame(0, 0, size[0], size[1], leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0, id="s")], onPage=foot, pagesize=size),
        PageTemplate(id="attach", frames=[Frame(15 * mm, 16 * mm, size[0] - 30 * mm, size[1] - 30 * mm, id="a")], onPage=foot, pagesize=size)])
    story: list = []
    for i, pg in enumerate(sheet["pages"]):
        if i:
            story.append(PageBreak())
        story.append(SheetPage(pg, size, vals, kinds))
    extra = [s for s in view["schedules"] if not s.get("on_sheet")]
    if extra:
        story += [NextPageTemplate("attach"), PageBreak(), Paragraph(f"{label}: attachments", st["t"]), Spacer(1, 4 * mm)]
        for s in extra:
            story += _attachment(s, st)
    doc.build(story)
    return buf.getvalue()
