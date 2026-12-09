"""Quotation PDF (SALES-4, P21 F): the quotation as the customer receives it, drawn with reportlab like the BIR exports
(finance/bir_render.py). The logo lives in backend/app/assets because Emergent deploys only backend/ and frontend/."""

import io
from datetime import datetime, timezone
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.dates import TZ, day_label
from app.core.money import from_minor

LOGO = Path(__file__).resolve().parents[2] / "assets" / "jb-logo.png"
BLUE = colors.HexColor("#1F99DD")
INK = colors.HexColor("#1A1A1A")
GREY = colors.HexColor("#6B6B6B")
RULE = colors.HexColor("#D9D9D9")
ZEBRA = colors.HexColor("#F4F8FB")
SENT = ("sent", "accepted")


def _st():
    base = dict(fontName="Helvetica", fontSize=9, leading=12, textColor=INK)
    return {
        "p": ParagraphStyle("p", **base),
        "small": ParagraphStyle("small", **{**base, "fontSize": 8, "leading": 10.5, "textColor": GREY}),
        "label": ParagraphStyle("label", **{**base, "fontSize": 7.5, "leading": 10, "textColor": GREY}),
        "r": ParagraphStyle("r", **{**base, "alignment": TA_RIGHT}),
        "rsmall": ParagraphStyle("rsmall", **{**base, "fontSize": 8, "leading": 10.5, "textColor": GREY, "alignment": TA_RIGHT}),
        "co": ParagraphStyle("co", **{**base, "fontName": "Helvetica-Bold", "fontSize": 12, "leading": 15}),
        "title": ParagraphStyle("title", **{**base, "fontName": "Helvetica-Bold", "fontSize": 20, "leading": 24, "alignment": TA_RIGHT}),
        "h": ParagraphStyle("h", **{**base, "fontName": "Helvetica-Bold", "fontSize": 8, "leading": 10, "textColor": colors.white}),
        "hr": ParagraphStyle("hr", **{**base, "fontName": "Helvetica-Bold", "fontSize": 8, "leading": 10, "textColor": colors.white, "alignment": TA_RIGHT}),
        "sec": ParagraphStyle("sec", **{**base, "fontName": "Helvetica-Bold", "fontSize": 9.5, "leading": 13, "spaceBefore": 2}),
    }


def _e(v) -> str:
    return escape("" if v is None else str(v))


def _amt(minor: int | None, cur: str) -> str:
    return f"{from_minor(int(minor or 0), cur):,.2f}"


def _day(v) -> str:
    """A stored UTC time or a date as the company's local calendar day, in the app's words ("Dec 9, 2026")."""
    if not v:
        return ""
    if isinstance(v, datetime):
        v = (v if v.tzinfo else v.replace(tzinfo=timezone.utc)).astimezone(TZ).date()
    return day_label(v)


def _lead(days: int | None) -> str:
    return "Ex-stock" if not days else f"About {days} days"


def render(qt: dict, doc: dict) -> bytes:
    """One A4 quotation: seller and logo, customer, lines, totals with VAT, terms, validity and signature lines."""
    st, cur = _st(), qt["currency"]
    co, cust, terms, tot = doc["company"], doc["customer"], doc["terms"], doc["totals"]
    sent = qt.get("status") in SENT
    issued = qt.get("sent_at") if sent and qt.get("sent_at") else qt.get("created_at")
    buf = io.BytesIO()
    width = A4[0] - 36 * mm - 12  # the frame keeps 6 pt padding on each side

    def foot(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GREY)
        x0, x1 = 18 * mm + 6, A4[0] - 18 * mm - 6  # the content's edges
        canvas.drawString(x0, 10 * mm, f"{co['name']}  |  Quotation {qt['number']}"
                          + ("" if sent else "  |  Draft: not yet sent to the customer"))
        canvas.drawRightString(x1, 10 * mm, f"Page {d.page}")
        canvas.setStrokeColor(BLUE)
        canvas.setLineWidth(2)
        canvas.line(x0, A4[1] - 10 * mm, x1, A4[1] - 10 * mm)
        canvas.restoreState()

    pdf = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                            title=f"Quotation {qt['number']}", author=co["name"], subject=f"Quotation for {cust['name']}")
    story: list = []

    # header: logo and seller on the left, title and the quote's numbers on the right
    seller = [Paragraph(_e(co["name"]), st["co"])]
    for line in (co.get("address"), " | ".join(x for x in (co.get("phone"), co.get("email"), co.get("website")) if x),
                 f"TIN {co['tin']}" if co.get("tin") else None):
        if line:
            seller.append(Paragraph(_e(line), st["small"]))
    logo = Image(str(LOGO), width=20 * mm, height=20 * mm) if LOGO.exists() else Spacer(20 * mm, 20 * mm)
    facts = [("Quotation no.", qt["number"]), ("Date", _day(issued)), ("Valid", doc["validity"]),
             ("Prepared by", (qt.get("created_by") or {}).get("name"))]
    right = [Paragraph("QUOTATION" if sent else "QUOTATION (DRAFT)", st["title"]), Spacer(1, 2 * mm)]
    right.append(Table([[Paragraph(_e(k), st["rsmall"]), Paragraph(f"<b>{_e(v)}</b>", st["r"])] for k, v in facts if v],
                       colWidths=[28 * mm, 46 * mm], style=[("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                                                            ("TOPPADDING", (0, 0), (-1, -1), 0.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 0.6)]))
    head = Table([[logo, seller, right]], colWidths=[24 * mm, width - 24 * mm - 76 * mm, 76 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story += [head, Spacer(1, 8 * mm)]

    # customer and the deal's basics
    contact = qt.get("contact") or {}
    to = [Paragraph("QUOTATION FOR", st["label"]), Paragraph(f"<b>{_e(cust['name'])}</b>", st["p"])]
    if cust.get("address"):
        to.append(Paragraph(_e(cust["address"]), st["small"]))
    to.append(Paragraph(f"Customer code {_e(cust['code'])}", st["small"]))
    if contact.get("name"):
        to += [Spacer(1, 2 * mm), Paragraph("ATTENTION", st["label"]),
               Paragraph(_e(contact["name"]) + (f" &lt;{_e(contact['email'])}&gt;" if contact.get("email") else ""), st["p"])]
    basics = [Paragraph("CURRENCY", st["label"]), Paragraph(_e(cur), st["p"]), Spacer(1, 2 * mm),
              Paragraph("DELIVERY", st["label"]), Paragraph(_e(_lead(qt.get("lead_time_days"))), st["p"]), Spacer(1, 2 * mm),
              Paragraph("PAYMENT TERMS", st["label"]), Paragraph(_e(terms["payment_terms"]), st["p"])]
    who = Table([[to, basics]], colWidths=[width * 0.6, width * 0.4])
    who.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                             ("BACKGROUND", (0, 0), (-1, -1), colors.white)]))
    story += [who, Spacer(1, 7 * mm)]

    # line items
    disc = any(ln.get("discount_pct") for ln in qt["lines"])
    cols = [("#", 7 * mm, "h"), ("Item", None, "h"), ("Qty", 13 * mm, "hr"), ("Unit price", 27 * mm, "hr")]
    cols += [("Disc.", 14 * mm, "hr")] if disc else []
    cols += [("Delivery", 24 * mm, "h"), ("Amount", 29 * mm, "hr")]
    fixed = sum(w for _, w, _ in cols if w)
    widths = [w if w else width - fixed for _, w, _ in cols]
    rows = [[Paragraph(label, st[s]) for label, _, s in cols]]
    for i, ln in enumerate(qt["lines"], 1):
        item = f"<b>{_e(ln.get('description') or ln['sku'])}</b><br/><font size=7.5 color='#6B6B6B'>{_e(ln['sku'])}</font>"
        row = [Paragraph(str(i), st["p"]), Paragraph(item, st["p"]), Paragraph(f"{ln['qty']:,}", st["r"]),
               Paragraph(_amt(ln["unit_price_minor"], cur), st["r"])]
        if disc:
            row.append(Paragraph(f"{ln['discount_pct']:g}%" if ln.get("discount_pct") else "", st["r"]))
        row += [Paragraph(_e(_lead(ln.get("lead_time_days"))), st["small"]), Paragraph(_amt(ln["line_total_minor"], cur), st["r"])]
        rows.append(row)
    lines = Table(rows, colWidths=widths, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), BLUE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
             ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
             ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE)]
    style += [("BACKGROUND", (0, r), (-1, r), ZEBRA) for r in range(2, len(rows), 2)]
    lines.setStyle(TableStyle(style))
    story += [lines, Spacer(1, 4 * mm)]

    # totals in the quote currency
    vat_label = f"VAT {terms['vat_rate_pct']:g}%" + (" (included)" if terms["vat_inclusive"] else "")
    if terms.get("vat_note"):
        vat_label = f"VAT ({terms['vat_note'].lower()})"
    trows = []
    if tot["discount_minor"]:
        trows += [("List price total", _amt(tot["list_total_minor"], cur)), ("Discount", f"({_amt(tot['discount_minor'], cur)})")]
    trows += [("Subtotal before VAT", _amt(tot["subtotal_minor"], cur)), (vat_label, _amt(tot["vat_minor"], cur))]
    tt = Table([[Paragraph(_e(k), st["rsmall"]), Paragraph(v, st["r"])] for k, v in trows]
               + [[Paragraph(f"<b>Total {cur}</b>", st["r"]), Paragraph(f"<b>{_amt(tot['total_minor'], cur)}</b>", st["r"])]],
               colWidths=[48 * mm, 32 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([("LINEABOVE", (0, -1), (-1, -1), 1.2, INK), ("TOPPADDING", (0, 0), (-1, -1), 2),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, -1), (-1, -1), 5),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 6)]))
    story += [tt, Spacer(1, 7 * mm)]

    if qt.get("notes"):
        story += [Paragraph("Notes", st["sec"]), Paragraph(_e(qt["notes"]).replace("\n", "<br/>"), st["p"]), Spacer(1, 4 * mm)]
    block = [Paragraph("Terms and conditions", st["sec"]), Paragraph(_e(terms["terms"]).replace("\n", "<br/>"), st["p"]),
             Spacer(1, 3 * mm),
             Paragraph(f"<b>Payment:</b> {_e(terms['payment_terms'])}", st["p"]),
             Paragraph(f"<b>Validity:</b> {_e(doc['validity'])}", st["p"])]
    story += [KeepTogether(block), Spacer(1, 14 * mm)]

    # signature lines: ours and the customer's conforme
    def sign(label: str, name: str | None) -> list:
        return [Spacer(1, 10 * mm), Table([[""]], colWidths=[70 * mm], rowHeights=[1],
                                          style=[("LINEABOVE", (0, 0), (-1, -1), 0.8, INK)]),
                Paragraph(f"<b>{_e(name)}</b>" if name else "Signature over printed name", st["p"]),
                Paragraph(_e(label), st["small"])]
    sig = Table([[sign(f"Prepared for {co['name']}", (qt.get("created_by") or {}).get("name")),
                  sign(f"Conforme: {cust['name']}, date", None)]], colWidths=[width / 2, width / 2])
    sig.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(KeepTogether([Paragraph("Accepted and agreed", st["sec"]), sig]))

    pdf.build(story, onFirstPage=foot, onLaterPages=foot)
    return buf.getvalue()
