"""Paper layout engine for the BIR forms (P15D).

A form is drawn once, here, as a list of pages of primitives measured in points (1/72 inch) on an 8.5 x 13 inch sheet, the
size BIR's own forms use. The screen (React, absolutely positioned, CSS `pt` units) and the PDF (reportlab) both draw the
same primitives, so what you see is what prints. Nothing here copies BIR artwork: boxes, ticks and rules are drawn, the seal
and barcode areas are empty boxes. Values are not stored in the layout; a `val` primitive names the field key and how its
value fills the boxes (one character per box, digits right-aligned in an amount, a ticked choice, or plain text).

Primitives (y is measured from the top of the page):
  rect {x,y,w,h,fill?,sw?}   line {x1,y1,x2,y2,sw?}   text {x,y,s,sz,b?,i?,a?,w?}   circle {x,y,r}
  val  {key,st,y,h,sz, slots|choices|x,w, fmt}  st: comb (slots=[[x,w]..]), amt (ints=[..] decs=[..]), pick (choices), txt
"""

from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase.pdfmetrics import stringWidth

W, H, M = 612.0, 936.0, 18.0
CW = W - 2 * M
FONT, BOLD, ITAL = "Helvetica", "Helvetica-Bold", "Helvetica-Oblique"
LEAD = 1.18
GREY, GREY2 = "#e4e4e4", "#cccccc"


def tw(s: str, sz: float, b: bool = False) -> float:
    return stringWidth(s, BOLD if b else FONT, sz)


class Page:
    def __init__(self, label: str = ""):
        self.items: list[dict] = []
        self.label = label
        self.keys: set[str] = set()

    # ----- primitives
    def rect(self, x, y, w, h, fill=None, sw=0.5):
        if fill and not sw:  # a shaded band sits just inside the rules above and below it, so it never paints over them
            x, y, w, h = x + 0.3, y + 0.4, w - 0.6, h - 0.8
        self.items.append({"t": "rect", "x": round(x, 2), "y": round(y, 2), "w": round(w, 2), "h": round(h, 2), "fill": fill, "sw": sw})

    def line(self, x1, y1, x2, y2, sw=0.5):
        self.items.append({"t": "line", "x1": round(x1, 2), "y1": round(y1, 2), "x2": round(x2, 2), "y2": round(y2, 2), "sw": sw})

    def text(self, x, y, s, sz=7, b=False, i=False, a="l", w=None, fill=None):
        if s == "" or s is None:
            return
        self.items.append({"t": "text", "x": round(x, 2), "y": round(y, 2), "s": s, "sz": sz, "b": int(b), "i": int(i), "a": a,
                           "w": round(w, 2) if w is not None else None, "fill": fill})

    def circle(self, x, y, r):
        self.items.append({"t": "circle", "x": round(x, 2), "y": round(y, 2), "r": r})

    def val(self, **kw):
        if kw.get("key"):
            self.keys.add(kw["key"])
        self.items.append({"t": "val", **{k: (round(v, 2) if isinstance(v, float) else v) for k, v in kw.items()}})

    # ----- text helpers
    def para(self, x, y, w, s, sz=7, b=False, i=False, a="l", lh=LEAD) -> float:
        for ln in simpleSplit(s, BOLD if b else (ITAL if i else FONT), sz, w) or [""]:
            self.text(x, y, ln, sz, b, i, a, w)
            y += sz * lh
        return y

    def fit(self, x, y, w, s, sz=7, b=False, a="l"):
        """One line, shrunk (down to 5pt) then clipped so it stays inside its box."""
        s = str(s)
        while sz > 5 and tw(s, sz, b) > w:
            sz -= 0.5
        while len(s) > 1 and tw(s, sz, b) > w:
            s = s[:-1]
        self.text(x, y, s, sz, b, False, a, w)


# ---------------- field boxes ----------------

def comb(pg: Page, key, x, y, w, h, groups, sep="", sw=None, fill=False, fmt="upper", sz=8, rows=1, st="comb"):
    """Boxes ticked one character apart. `groups` are runs of boxes (TIN: 3,3,3,5), `sep` is drawn between runs."""
    total, gaps = sum(groups), len(groups) - 1
    sepw = 6.0 if sep else 0.0
    sw = sw or min(11.0, (w - gaps * sepw) / total)
    if fill:
        sw = (w - gaps * sepw) / total
    used = total * sw + gaps * sepw
    rh = h / rows
    slots = []
    for r in range(rows):
        top, cx = y + r * rh, x
        pg.rect(x, top, used, rh, fill="#ffffff")
        for gi, g in enumerate(groups):
            for k in range(g):
                slots.append([round(cx, 2), round(sw, 2)])
                if k:
                    pg.line(cx, top + rh * 0.55, cx, top + rh)
                cx += sw
            if gi < gaps:
                if sep:
                    pg.line(cx, top, cx, top + rh)
                    pg.text(cx, top + (rh - 7) / 2, sep, 7, a="c", w=sepw)
                    pg.line(cx + sepw, top, cx + sepw, top + rh)
                cx += sepw
    if key:
        pg.val(key=key, st="comb", slots=slots, y=round(y, 2), h=round(h, 2), rows=rows, per=total, fmt=fmt, sz=sz)
    return used


def amount(pg: Page, key, x, y, w, h, ni=12, nd=2, sz=7.5, static=None):
    """An amount box: whole-peso boxes, a dot, two centavo boxes. `w` is the room; the box sits at the right of it."""
    sw = min(11.0, (w - 6) / (ni + nd))
    used = (ni + nd) * sw + 6
    x0 = x + w - used
    pg.rect(x0, y, used, h, fill="#ffffff")
    ints, decs, cx = [], [], x0
    for k in range(ni):
        ints.append([round(cx, 2), round(sw, 2)])
        if k:
            pg.line(cx, y + h * 0.55, cx, y + h)
        cx += sw
    pg.line(cx, y, cx, y + h)
    pg.items.append({"t": "rect", "x": round(cx + 2, 2), "y": round(y + h * 0.62, 2), "w": 2.2, "h": 2.2, "fill": "#000000", "sw": 0})
    cx += 6
    pg.line(cx, y, cx, y + h)
    for k in range(nd):
        decs.append([round(cx, 2), round(sw, 2)])
        if k:
            pg.line(cx, y + h * 0.55, cx, y + h)
        cx += sw
    if key:
        pg.val(key=key, st="amt", ints=ints, decs=decs, y=round(y, 2), h=round(h, 2), sz=sz)
    if static not in (None, ""):  # a figure printed in the boxes (schedule tables), not a field
        n = int(static)
        whole, dec = str(abs(n) // 100), f"{abs(n) % 100:02d}"
        for k, ch in enumerate(reversed(whole[-ni:])):
            pg.text(ints[-1 - k][0], y + h / 2 - 0.57 * sz, ch, sz, True, a="c", w=sw)
        if n < 0 and len(whole) < ni:
            pg.text(ints[-1 - len(whole)][0], y + h / 2 - 0.57 * sz, "-", sz, True, a="c", w=sw)
        for k, ch in enumerate(dec):
            pg.text(decs[k][0], y + h / 2 - 0.57 * sz, ch, sz, True, a="c", w=sw)


def pick(pg: Page, key, x, y, h, choices, sz=7, box=7.5, gap=9):
    """Labelled tick boxes in a row ("Yes [ ]  No [ ]"). The chosen one gets an X."""
    cx, out = x, []
    for lab in choices:
        if lab:
            pg.text(cx, y + (h - sz) / 2 - 0.3, lab, sz)
            cx += tw(lab, sz) + 3
        by = y + (h - box) / 2
        pg.rect(cx, by, box, box, fill="#ffffff")
        out.append({"label": lab, "x": round(cx, 2), "y": round(by, 2), "s": box})
        cx += box + gap
    if key:
        pg.val(key=key, st="pick", choices=out)
    return cx - gap - x


def txtline(pg: Page, key, x, y, w, h, sz=8, a="l"):
    pg.line(x, y + h, x + w, y + h, 0.4)
    if key:
        pg.val(key=key, st="txt", x=round(x, 2), w=round(w, 2), y=round(y, 2), h=round(h, 2), sz=sz, a=a)


# ---------------- cells and rows ----------------

def C(w=1, no=None, label="", key=None, st=None, mode="top", sub=None, lw=0.5, sz=7, **kw):
    return {"w": w, "no": no, "label": label, "key": key, "st": st, "mode": mode, "sub": sub, "lw": lw, "sz": sz, **kw}


def _label(pg: Page, x, y, w, c, h) -> float:
    """Number in bold, label beside it (wrapping under itself), small print after. Returns the label block's height."""
    sz, no, label, sub = c["sz"], c.get("no"), c.get("label") or "", c.get("sub")
    nw = tw(str(no), sz, True) + 3 if no else 0
    avail = w - nw
    lines = simpleSplit(label, FONT, sz, avail) if label else []
    if no:
        pg.text(x, y, str(no), sz, True)
    cy = y
    for k, ln in enumerate(lines):
        pg.text(x + nw, cy, ln, sz)
        cy += sz * LEAD
    if sub:
        ssz = max(5.0, sz - 1.5)
        if lines and tw(lines[-1], sz) + 3 + tw(sub, ssz) <= avail:
            pg.text(x + nw + tw(lines[-1], sz) + 3, cy - sz * LEAD + (sz - ssz) * 0.6, sub, ssz, i=True)
        else:
            for ln in simpleSplit(sub, ITAL, ssz, avail):
                pg.text(x + nw, cy, ln, ssz, i=True)
                cy += ssz * LEAD
    return max(cy - y, sz * LEAD)


def cell(pg: Page, x, y, w, h, c):
    pad = 2.5
    if c.get("fill"):
        pg.rect(x, y, w, h, fill=c["fill"], sw=0)
    if c.get("hdr"):  # a heading cell: centred bold text
        pg.para(x + pad, y + (h - c["sz"] * LEAD * len(simpleSplit(c["hdr"], BOLD, c["sz"], w - 2 * pad))) / 2, w - 2 * pad, c["hdr"], c["sz"], b=True, a="c")
        return
    mode, st = c["mode"], c.get("st")
    if mode == "inline":
        lw = c["lw"] * w
        bh = _label_height(c, lw - pad)
        _label(pg, x + pad, y + max(1.5, (h - bh) / 2), lw - pad, c, h)
        bx, bw, by, bh2 = x + lw, w - lw - pad, y + 1.8, h - 3.6
    else:
        _label(pg, x + pad, y + 1.6, w - 2 * pad, c, h)
        bh2 = c.get("bh", 11.0)
        bx, bw, by = x + pad, c.get("bw") or (w - 2 * pad), y + h - bh2 - 2
    if not st:
        return
    k = c.get("key")
    if st == "comb":
        groups = c.get("groups") or [c.get("n", 10)]
        comb(pg, k, bx, by, bw, bh2, groups, c.get("sep", ""), fill=bool(c.get("fillw")), fmt=c.get("fmt", "upper"), rows=c.get("rows", 1))
    elif st == "tin":
        comb(pg, k, bx, by, bw, bh2, [3, 3, 3, 5], "-", fmt="digits")
    elif st == "date":
        comb(pg, k, bx, by, bw, bh2, [2, 2, 4], "/", fmt="digits")
    elif st == "yn":
        pick(pg, k, bx, by, bh2, ["Yes", "No"])
    elif st == "opts":
        pick(pg, k, bx, by, bh2, c["opts"])
    elif st == "amt":
        amount(pg, k, bx, by, bw, bh2, ni=c.get("ni", 12))
    elif st == "box":  # one wide box with the text in it
        pg.rect(bx, by, bw, bh2, fill="#ffffff")
        if k:
            pg.val(key=k, st="txt", x=bx + 2, w=bw - 4, y=by, h=bh2, sz=8, a=c.get("a", "l"), upper=1)
    elif st == "blank":
        pg.rect(bx, by, bw, bh2, fill="#ffffff")


def _label_height(c, w) -> float:
    sz, no, label, sub = c["sz"], c.get("no"), c.get("label") or "", c.get("sub")
    nw = tw(str(no), sz, True) + 3 if no else 0
    n = len(simpleSplit(label, FONT, sz, w - nw)) if label else 1
    h = n * sz * LEAD
    if sub:
        ssz = max(5.0, sz - 1.5)
        h += 0 if (label and tw(simpleSplit(label, FONT, sz, w - nw)[-1], sz) + 3 + tw(sub, ssz) <= w - nw) else ssz * LEAD
    return h


def row(pg: Page, y, h, cells, x=M, w=CW, rule=True) -> float:
    tot = sum(c["w"] for c in cells)
    cx = x
    for i, c in enumerate(cells):
        cwid = w * c["w"] / tot
        cell(pg, cx, y, cwid, h, c)
        cx += cwid
        if i < len(cells) - 1:
            pg.line(cx, y, cx, y + h)
    if rule:
        pg.line(x, y + h, x + w, y + h)
    return y + h


def part(pg: Page, y, title, x=M, w=CW, h=11.0, sz=7.2) -> float:
    pg.rect(x, y, w, h, fill=GREY, sw=0)
    pg.text(x, y + 1.9 + (7.2 - sz) / 2, title, sz, True, a="c", w=w)
    pg.line(x, y + h, x + w, y + h)
    return y + h


def bar(pg: Page, y, title, x=M, w=CW, h=11.0, fill=GREY) -> float:
    return part(pg, y, title, x, w, h) if fill == GREY else y


def line_item(pg: Page, y, no, label, key, sub=None, h=14.5, pre=None, x=M, w=CW, aw=188.0, ni=12, shade=True, sz=7.2) -> float:
    """A computation line: shaded label on the left, an amount box on the right."""
    lw = w - aw
    if shade:
        pg.rect(x, y, lw, h, fill=GREY, sw=0)
    tx = x + 2.5
    if pre:
        pg.text(tx, y + (h - sz) / 2 - 0.3, pre, sz)
        tx += tw(pre, sz) + 6
    nw = 0
    if no:
        pg.text(tx, y + (h - sz) / 2 - 0.3, str(no), sz, True)
        nw = tw(str(no), sz, True) + 4
    lab_w = lw - (tx - x) - nw - 3
    lines = simpleSplit(label, FONT, sz, lab_w)
    ssz = max(5.0, sz - 1.7)
    last = lines[-1] if lines else ""
    inline = bool(sub) and tw(last, sz) + 3 + tw(sub, ssz) <= lab_w
    block = len(lines) * sz * LEAD + (ssz * LEAD if sub and not inline else 0)
    cy = y + (h - block) / 2
    for ln in lines:
        pg.text(tx + nw, cy, ln, sz)
        cy += sz * LEAD
    if sub and inline:
        pg.text(tx + nw + tw(last, sz) + 3, cy - sz * LEAD + (sz - ssz) * 0.6, sub, ssz, i=True)
    elif sub:
        pg.text(tx + nw, cy, sub, ssz, i=True)
    amount(pg, key, x + lw, y + 1.4, aw - 2, h - 2.8, ni=ni)
    pg.line(x + lw, y, x + lw, y + h)
    pg.line(x, y + h, x + w, y + h)
    return y + h


def table(pg: Page, y, cols, rows=0, hdr_h=16.0, row_h=14.5, data=None, x=M, w=CW, first_labels=None, sz=6.6, hsz=6.6, first_grey=False) -> float:
    """cols: [(weight, header, kind)] kind: txt, amt, date, comb:n or None. `data` rows are lists of strings drawn right/left aligned."""
    tot = sum(c[0] for c in cols)
    xs = [x]
    for c in cols:
        xs.append(xs[-1] + w * c[0] / tot)
    if hdr_h:
        pg.rect(x, y, w, hdr_h, fill=GREY, sw=0)
        for i, c in enumerate(cols):
            pg.para(xs[i] + 2, y + max(1.2, (hdr_h - hsz * LEAD * len(simpleSplit(c[1], FONT, hsz, xs[i + 1] - xs[i] - 4))) / 2), xs[i + 1] - xs[i] - 4, c[1], hsz, a="c")
        pg.line(x, y + hdr_h, x + w, y + hdr_h)
    for xx in xs[1:-1]:
        pg.line(xx, y, xx, y + hdr_h + rows * row_h)
    pg.line(x, y + hdr_h + rows * row_h, x + w, y + hdr_h + rows * row_h)
    for r in range(rows):
        ry = y + hdr_h + r * row_h
        if first_grey:
            pg.rect(xs[0], ry, xs[1] - xs[0], row_h, fill=GREY, sw=0)
        if r:
            pg.line(x, ry, x + w, ry)
        if first_labels and r < len(first_labels) and first_labels[r]:
            fl = first_labels[r]
            pg.text(xs[0] + 3, ry + (row_h - 7) / 2 - 0.3, fl[0] if isinstance(fl, tuple) else fl, 7, isinstance(fl, tuple))
        for i, c in enumerate(cols):
            if c[2] == "amt" and not (data and r < len(data)):
                comb_amt_blank(pg, xs[i], ry, xs[i + 1] - xs[i], row_h)
            elif c[2] == "date" and not (data and r < len(data)):
                pass
        if data and r < len(data):
            for i, c in enumerate(cols):
                s = data[r][i] if i < len(data[r]) else ""
                if c[2] == "amt" and isinstance(s, int):
                    amount(pg, None, xs[i] + 3, ry + 1.4, xs[i + 1] - xs[i] - 6, row_h - 2.8, static=s, sz=6.8)
                elif s != "" and s is not None:
                    right = c[2] in ("amt", "num")
                    pg.fit(xs[i] + (2 if not right else 2), ry + (row_h - sz) / 2 - 0.3, xs[i + 1] - xs[i] - 4, s, sz, a="r" if right else "l")
    return y + hdr_h + rows * row_h


def comb_amt_blank(pg: Page, x, y, w, h):
    sw = (w - 6) / 14.0
    if sw < 4:
        return
    cx = x + 1
    for k in range(14):
        if k and k not in (12, 13):
            pg.line(cx, y + h * 0.6, cx, y + h)
        cx += sw
    pg.rect(x + 1 + sw * 12 + sw / 2 - 1, y + h * 0.66, 2, 2, fill="#000000", sw=0)


# ---------------- page furniture ----------------

def head(pg: Page, form, version, title, instr, code, page_no=1, small=False) -> float:
    """Top strip (For BIR use only, seal area, agency), then the band: form number, title, barcode box. Returns y below it."""
    y0 = M
    pg.text(M, y0 + 1, "For BIR", 6.2)
    pg.text(M, y0 + 8, "Use Only", 6.2)
    pg.text(M + 38, y0 + 1, "BCS/", 6.2)
    pg.text(M + 38, y0 + 8, "Item:", 6.2)
    cx = W / 2 - 32
    pg.circle(cx, y0 + 12, 11.5)
    for k, s in enumerate(("Republic of the Philippines", "Department of Finance", "Bureau of Internal Revenue")):
        pg.text(cx + 17, y0 + 1 + k * 8, s, 6.6)
    by = y0 + 26
    bh = 52 if not small else 40
    pg.rect(M, by, CW, bh, sw=0.9)
    pg.line(M + 86, by, M + 86, by + bh, 0.9)
    pg.text(M, by + 2.5, "BIR Form No.", 6.2, a="c", w=86)
    pg.text(M, by + (10 if not small else 8.5), form, (21 if len(form) < 8 else 17) if not small else (15 if len(form) < 8 else 13), True, a="c", w=86)
    pg.text(M, by + (35 if not small else 26.5), version, 6.2, a="c", w=86)
    pg.text(M, by + (43 if not small else 34), f"Page {page_no}", 6.2, a="c", w=86)
    tx0, tx1 = M + 90, W - M - 118
    ty = by + 4
    for k, s in enumerate(title):
        ty = pg.para(tx0, ty, tx1 - tx0, s, 13.5 if k == 0 else 10.5, a="c", lh=1.15)
    if instr:
        pg.para(tx0, by + bh - 15.5, tx1 - tx0, instr, 5.4, a="c", lh=1.1)
    pg.rect(W - M - 112, by + 3, 108, bh - 15)
    pg.text(W - M - 112, by + bh - 9.5, code, 5.6, a="r", w=108)
    return by + bh


def frame(pg: Page, y_top, y_bot):
    pg.rect(M, y_top, CW, y_bot - y_top, sw=0.9)


def declaration(pg: Page, y, text, h=None, sz=6.2) -> float:
    ey = pg.para(M + 3, y + 1.5, CW - 6, text, sz, i=False, lh=1.14)
    ey += 1.5
    pg.line(M, ey, M + CW, ey)
    return ey


def agent_row(pg: Page, y, h=22.0, x=M, w=CW, sizes=(2.4, 1.2, 1.2)) -> float:
    return row(pg, y, h, [C(sizes[0], None, "Tax Agent Accreditation No./ Attorney's Roll No. (if applicable)", st="box", mode="inline", lw=.42, sz=6.4),
                          C(sizes[1], None, "Date of Issue", sub="(MM/DD/YYYY)", st="date", mode="top", sz=6.4, bh=9),
                          C(sizes[2], None, "Date of Expiry", sub="(MM/DD/YYYY)", st="date", mode="top", sz=6.4, bh=9)], x=x, w=w)


def sig_row(pg: Page, y, key=None, title_key=None, h=46.0) -> float:
    """For Individual | For Non-Individual signature blocks."""
    half = CW / 2
    pg.text(M + 3, y + 2, "For Individual:", 6.6)
    pg.text(M + half + 3, y + 2, "For Non-Individual:", 6.6)
    if key:
        txtline(pg, key, M + half + 20, y + 17, half - 40, 11, sz=8, a="c")
    pg.line(M + 20, y + 28, M + half - 20, y + 28, 0.4)
    pg.line(M + half + 20, y + 28, M + CW - 20, y + 28, 0.4)
    pg.para(M + 8, y + 30, half - 16, "Signature over Printed Name of Taxpayer/Authorized Representative/Tax Agent (Indicate Title/Designation and TIN)", 6, a="c", lh=1.1)
    pg.para(M + half + 8, y + 30, half - 16, "Signature over Printed Name of President/Vice President/ Authorized Officer or Representative/Tax Agent (Indicate Title/Designation and TIN)", 6, a="c", lh=1.1)
    pg.line(M + half, y, M + half, y + h)
    pg.line(M, y + h, M + CW, y + h)
    return y + h


def payment(pg: Page, y, first_no, labels=("Cash/Bank Debit Memo", "Check", "Tax Debit Memo", "Others (specify below)")) -> float:
    y = part(pg, y, "Part III - Details of Payment")
    cols = [(2.1, "Particulars", None), (1.6, "Drawee Bank/Agency", None), (1.5, "Number", None), (1.6, "Date (MM/DD/YYYY)", None), (2.6, "Amount", None)]
    tot = sum(c[0] for c in cols)
    xs = [M]
    for c in cols:
        xs.append(xs[-1] + CW * c[0] / tot)
    hh = 13.0
    pg.rect(M, y, CW, hh, fill=GREY, sw=0)
    for i, c in enumerate(cols):
        pg.text(xs[i], y + 3, c[1], 6.6, a="c", w=xs[i + 1] - xs[i])
    pg.line(M, y + hh, M + CW, y + hh)
    y += hh
    rh = 15.0
    for k, lab in enumerate(labels):
        ry = y + k * rh
        pg.text(M + 3, ry + 4, f"{first_no + k}", 7.2, True)
        pg.text(M + 15, ry + 4, lab, 7.2)
        comb(pg, None, xs[2] + 3, ry + 2, xs[3] - xs[2] - 6, rh - 4, [8], fill=True)
        comb(pg, None, xs[3] + 3, ry + 2, min(xs[4] - xs[3] - 6, 88), rh - 4, [2, 2, 4], "/")
        amount(pg, None, xs[4], ry + 1.5, xs[5] - xs[4] - 3, rh - 3)
        pg.line(M, ry + rh, M + CW, ry + rh)
    for xx in xs[1:-1]:
        pg.line(xx, y - hh, xx, y + len(labels) * rh)
    return y + len(labels) * rh


def validation(pg: Page, y, h=46.0) -> float:
    half = CW * 0.62
    pg.text(M + 3, y + 2.5, "Machine Validation/Revenue Official Receipt Details (if not filed with an Authorized Agent Bank)", 6.4)
    pg.text(M + half + 3, y + 2.5, "Stamp of Receiving Office/AAB and Date of Receipt", 6.4)
    pg.text(M + half + 3, y + 10, "(RO's Signature/Bank Teller's Initial)", 6.2, i=True)
    pg.line(M + half, y, M + half, y + h)
    return y + h


def footnote(pg: Page, y, s="* NOTE: Please read the BIR Data Privacy Policy found in the BIR website (www.bir.gov.ph)"):
    pg.text(M + 3, y + 2, s, 6)


def tin_strip(pg: Page, y, form, version, title, page_no, code, tin_key="tin", name_key="agent_name", name_label="Withholding Agent's Name (Last Name for Individual OR Registered Name for Non-Individual)") -> float:
    """Pages after the first: a slim form band, then TIN and name."""
    y = head(pg, form, version, title, None, code, page_no, small=True)
    return row(pg, y, 20, [C(1.1, None, "TIN", key=tin_key, st="tin", mode="inline", lw=.2), C(1.5, None, name_label, key=name_key, st="box", mode="top", sz=6, bh=9)], x=M, w=CW)
