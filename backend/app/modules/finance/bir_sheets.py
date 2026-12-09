"""The eight BIR forms drawn on paper (P15D), item for item from the official forms (bir.gov.ph):

  1601-C   January 2018 (ENCS)     1604-C  January 2018        2316   September 2021 (ENCS)
  0619-E   January 2018            1601-EQ January 2018        2307   January 2018 (ENCS)
  2550Q    January 2023 (ENCS)     1702Q   January 2018 (ENCS)

Every function draws one form with `bir_layout`'s primitives and names the field keys that fill it (the keys come from
bir_forms.py, whose item numbers and labels follow the same forms). Parts of the forms that only the taxpayer or BIR fill
in (barcode, stamp, bank details, signature, agent accreditation) are empty boxes. Pages are 8.5 x 13 inch.
"""

from app.modules.finance import bir_layout as L
from app.modules.finance.bir_layout import C, CW, GREY, M, Page, W, amount, comb, head, line_item, part, pick, row, table, txtline

CAPS = "Enter all required information in CAPITAL LETTERS using BLACK ink. Mark all applicable boxes with an \"X\". Two copies MUST be filed with the BIR and one held by the Taxpayer."
DECL = ("I/We declare under the penalties of perjury that this {what}, and all its attachments, have been made in good faith, verified by me/us, and to the best of "
        "my/our knowledge and belief, is true and correct, pursuant to the provisions of the National Internal Revenue Code, as amended, and the regulations issued "
        "under authority thereof. Further, I give my consent to the processing of my information as contemplated under the *Data Privacy Act of 2012 (R.A. No. 10173) "
        "for legitimate and lawful purposes. (If Authorized Representative, attach authorization letter)")
NAME_LBL = "Withholding Agent's Name"
NAME_SUB = "(Last Name, First Name, Middle Name for Individual OR Registered Name for Non-Individual)"
ADDR_SUB = "(Indicate complete address. If branch, indicate the branch address. If the registered address is different from the current address, go to the RDO to update registered address by using BIR Form No. 1905)"
ADDR_SUB2 = "(Indicate complete address. If branch, indicate the branch address. If registered address is different from the current address, go to the RDO to update registered address by using BIR Form No. 1905)"


def _guard(pg: Page, y: float, name: str):
    assert y <= L.H - L.M + 0.5, f"{name} runs past the bottom of the sheet ({y:.0f}pt)"


def _tin_rdo(pg, y, no_tin, no_rdo, h=16.0, tin_label="Taxpayer Identification Number (TIN)"):
    return row(pg, y, h, [C(3.2, no_tin, tin_label, key="tin", st="tin", mode="inline", lw=.4, sz=7.2),
                          C(1, no_rdo, "RDO Code", key="rdo", st="comb", n=3, mode="inline", lw=.5, sz=7.2)])


def _name_addr(pg, y, no_name, no_addr, no_zip, name_lbl=NAME_LBL, name_sub=NAME_SUB, addr_sub=ADDR_SUB):
    y = row(pg, y, 27, [C(1, no_name, name_lbl, sub=name_sub, key="agent_name", st="comb", groups=[52], fillw=True, sz=7.2, bh=12)])
    y = row(pg, y, 43, [C(1, no_addr, "Registered Address", sub=addr_sub, key="address", st="comb", groups=[52], fillw=True, rows=2, sz=7.2, bh=22)])
    return row(pg, y, 16, [C(5.6, None, ""), C(1.5, no_zip, "ZIP Code", key="zip", st="comb", n=4, mode="inline", lw=.5, sz=7.2)])


def _contact(pg, y, no_phone, no_cat, no_email, h=16.0):
    y = row(pg, y, h, [C(1.9, no_phone, "Contact Number", key="phone", st="comb", n=12, mode="inline", lw=.34, sz=7.2),
                       C(1.7, no_cat, "Category of Withholding Agent", key="category", st="opts", opts=["Private", "Government"], mode="inline", lw=.5, sz=7.2)])
    return row(pg, y, h, [C(1, no_email, "Email Address", key="email", st="comb", groups=[44], fillw=True, mode="inline", lw=.14, sz=7.2)])


def _sig_block(pg, y, what):
    y = L.declaration(pg, y, DECL.format(what=what))
    y = L.sig_row(pg, y, key="signatory")
    return L.agent_row(pg, y)


# ------------------------------------------------------------------ 1601-C

def sheet_1601c(v, f):
    p1 = Page("Page 1")
    top = L.head(p1, "1601-C", "January 2018 (ENCS)", ["Monthly Remittance Return", "of Income Taxes Withheld on Compensation"], CAPS, "1601-C 01/18ENCS P1")
    y = row(p1, top, 24, [C(1.25, "1", "For the Month (MM/YYYY)", key="period", st="comb", groups=[2, 4], sep="/", fmt="digits"),
                          C(1.1, "2", "Amended Return?", key="amended", st="yn"), C(1.1, "3", "Any Taxes Withheld?", key="any_tax", st="yn"),
                          C(1.35, "4", "Number of Sheet/s Attached", key="sheets", st="comb", n=3, bw=36),
                          C(.9, "5", "ATC", key="atc", st="box", bw=60)])
    y = part(p1, y, "Part I - Background Information")
    y = _tin_rdo(p1, y, "6", "7")
    y = _name_addr(p1, y, "8", "9", "9A")
    y = _contact(p1, y, "10", "11", "12")
    y = row(p1, y, 20, [C(1.6, "13", "Are there payees availing of tax relief under Special Law or International Tax Treaty?", key="relief", st="yn", mode="inline", lw=.62, sz=6.6),
                        C(1.4, "13A", "If yes, specify", key="relief_spec", st="comb", groups=[26], fillw=True, mode="inline", lw=.3, sz=7)])
    y = part(p1, y, "Part II - Computation of Tax")
    items = [("14", "Total Amount of Compensation", "total_comp", None), None,
             ("15", "Statutory Minimum Wage for Minimum Wage Earners (MWEs)", "smw", None),
             ("16", "Holiday Pay, Overtime Pay, Night Shift Differential Pay, Hazard Pay", "mwe_other", "(for MWEs only)"),
             ("17", "13th Month Pay and Other Benefits", "thirteenth", None), ("18", "De Minimis Benefits", "de_minimis", None),
             ("19", "SSS, GSIS, PHIC, HDMF Mandatory Contributions & Union Dues", "contrib", "(employee's share only)"),
             ("20", "Other Non-Taxable Compensation (specify)", "other_nontaxable", None),
             ("21", "Total Non-Taxable Compensation (Sum of Items 15 to 20)", "total_nontaxable", None),
             ("22", "Total Taxable Compensation (Item 14 Less Item 21)", "taxable", None),
             ("23", "Less: Taxable compensation not subject to withholding tax", "not_subject", "(for employees, other than MWEs, receiving P250,000 & below for the year)"),
             ("24", "Net Taxable Compensation (Item 22 Less Item 23)", "net_taxable", None),
             ("25", "Total Taxes Withheld", "tax_required", None),
             ("26", "Add/(Less): Adjustment of Taxes Withheld from Previous Month/s", "adjustment", "(From Part IV-Schedule 1, Item 4)"),
             ("27", "Taxes Withheld for Remittance (Sum of Items 25 and 26)", "tax_remit", None),
             ("28", "Less: Tax Remitted in Return Previously Filed, if this is an amended return", "prev_remit", None),
             ("29", "Other Remittances Made (specify)", "other_pay", None),
             ("30", "Total Tax Remittances Made (Sum of Items 28 and 29)", "total_pay", None),
             ("31", "Tax Still Due/(Over-remittance) (Item 27 Less Item 30)", "still_due", None)]
    for it in items:
        if it is None:
            p1.text(M + 3, y + 1.8, "Less: Non-Taxable/Exempt Compensation", 6.8)
            y += 11.5
            continue
        y = line_item(p1, y, it[0], it[1], it[2], it[3], h=14.6)
    for no, lab, key, pre in (("32", "Surcharge", "surcharge", "Add: Penalties"), ("33", "Interest", "interest", None), ("34", "Compromise", "compromise", None)):
        y = line_item(p1, y, no, lab, key, pre=pre, h=14.2)
    y = line_item(p1, y, "35", "Total Penalties (Sum of Items 32 to 34)", "penalties", h=14.2)
    y = line_item(p1, y, "36", "TOTAL AMOUNT STILL DUE/(Over-remittance) (Sum of Items 31 and 35)", "total_due", h=14.2)
    y = _sig_block(p1, y, "remittance return")
    y = L.payment(p1, y, 37)
    y = L.validation(p1, y, 44)
    L.footnote(p1, y)
    _guard(p1, y + 10, "1601-C p1")
    L.frame(p1, top, y)

    p2 = Page("Page 2")
    y = L.tin_strip(p2, 0, "1601-C", "January 2018 (ENCS)", ["Monthly Remittance Return", "of Income Taxes Withheld on Compensation"], 2, "1601-C 01/18ENCS P2")
    top2 = L.M + 26
    y = part(p2, y, "Part IV - Schedule")
    p2.text(M + 3, y + 2, "Schedule I - Adjustment of Taxes Withheld on Compensation from Previous Months", 7.2, True)
    p2.text(M + 330, y + 2, "(attach additional sheet/s, if necessary)", 6.4, i=True)
    y += 12
    y = table(p2, y, [(1.3, "Previous Month/s (MM/YYYY) 1", "txt"), (1.3, "Date Paid (MM/DD/YYYY) 2", "txt"), (1.6, "Drawee Bank/Bank Code/Agency 3", "txt"),
                      (1.3, "Number 4", "txt"), (2.4, "Tax Paid (Excluding Penalties for the Month) 5", "amt")], rows=3, hdr_h=22,
              first_labels=["1", "2", "3"])
    y += 6
    y = table(p2, y, [(3, "Should be Tax Due for the Month 6", "amt"), (3, "Adjustments 7 = (6 less 5)", "amt")], rows=3, hdr_h=18, first_labels=None)
    p2.text(M + 3, y + 3.5, "4", 7.2, True)
    p2.text(M + 14, y + 3.5, "Total Adjustment (Sum of Items 1 to 3) (To Part II, Item 26)", 7.2)
    amount(p2, "adjustment", M + CW / 2, y + 1.4, CW / 2 - 2, 11.5)
    y += 15
    p2.line(M, y, M + CW, y)
    L.frame(p2, top2, y)
    _guard(p2, y, "1601-C p2")
    return [p1, p2]


# ------------------------------------------------------------------ 1604-C

def sheet_1604c(v, f):
    sch = {s["key"]: s for s in v["schedules"]}
    months = sch.get("monthly", {"rows": []})["rows"]
    p1 = Page("Page 1")
    top = L.head(p1, "1604-C", "January 2018", ["Annual Information Return", "of Income Taxes Withheld on Compensation"],
                 "Enter all required information in CAPITAL LETTERS using BLACK ink. Mark applicable boxes with an \"X\". Two copies MUST be filed with the BIR and one held by the Taxpayer", "1604-C 01/18 P1")
    y = row(p1, top, 24, [C(1.4, "1", "For the Year (20YY)", key="year", st="comb", n=4, fmt="digits", bw=50), C(1.2, "2", "Amended Return?", key="amended", st="yn"),
                          C(1.4, "3", "Number of Sheet/s Attached", key="sheets", st="comb", n=3, bw=36)])
    y = part(p1, y, "Part I - Background Information")
    y = _tin_rdo(p1, y, "4", "5")
    y = _name_addr(p1, y, "6", "7", "7A")
    y = row(p1, y, 17, [C(1.7, "8", "Category of Withholding Agent", key="category", st="opts", opts=["Private", "Government"], mode="inline", lw=.44, sz=7.2),
                        C(1.5, "8A", "If private, top withholding agent?", key="top_agent", st="yn", mode="inline", lw=.6, sz=7.2)])
    y = row(p1, y, 17, [C(1.9, "9", "Contact Number", key="phone", st="comb", n=12, mode="inline", lw=.3, sz=7.2),
                        C(2.3, "10", "Email Address", key="email", st="comb", groups=[22], fillw=True, mode="inline", lw=.3, sz=7.2)])
    y = row(p1, y, 24, [C(1.9, "11", "In case of overwithholding/overremittance after the year-end adjustments on compensation, have you released the refund/s to your employee/s?", key="refunded", st="yn", mode="inline", lw=.7, sz=6.4),
                        C(1.5, "11A", "If Yes, specify the date of refund (MM/DD/YYYY)", key="refund_date", st="date", mode="inline", lw=.5, sz=6.4)])
    y = row(p1, y, 20, [C(1.7, "12", "Total amount of overremittance on Tax withheld under compensation", key="overremit", st="amt", mode="inline", lw=.5, sz=6.8, ni=10),
                        C(1.5, "13", "Month of First Crediting of Overremittance (MM)", key="credit_month", st="comb", n=2, mode="inline", lw=.74, sz=6.8)])
    y = part(p1, y, "Part II - Summary of Remittances per BIR Form No. 1601-C")
    names = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
    d1 = [[names[i], "", "", "", m["tax"]] for i, m in enumerate(months)]
    tot = sum(m["tax"] for m in months)
    d1.append(["TOTAL", "", "", "", tot])
    y = table(p1, y, [(1.1, "Month", "txt"), (1.5, "Date of Remittance (MM/DD/YYYY)", None), (1.6, "Drawee Bank/ Bank Code/ Agency", None), (1.7, "TRA/eROR/eAR Number", None),
                      (2.1, "Taxes Withheld", "amt")], rows=13, hdr_h=21, row_h=12.6, data=d1, first_grey=True)
    p1.text(M + 3, y + 3, "Continuation of Part II", 7, True)
    y += 12
    d2 = [[names[i], 0, 0, m["tax"]] for i, m in enumerate(months)]
    d2.append(["TOTAL", 0, 0, tot])
    y = table(p1, y, [(1.1, "Month", "txt"), (2, "Adjustment", "amt"), (2, "Penalties", "amt"), (2.3, "Total Amount Remitted", "amt")], rows=13, hdr_h=14, row_h=12.6, data=d2, first_grey=True)
    y = _sig_block(p1, y, "return")
    L.footnote(p1, y + 1, "*NOTE: The BIR Data Privacy is in the BIR website (www.bir.gov.ph)")
    _guard(p1, y + 10, "1604-C")
    L.frame(p1, top, y + 11)
    return [p1]


def _money(minor) -> str:
    n = int(minor or 0) / 100
    return f"({abs(n):,.2f})" if n < 0 else f"{n:,.2f}"


# ------------------------------------------------------------------ 0619-E

def sheet_0619e(v, f):
    p = Page("Page 1")
    top = L.head(p, "0619-E", "January 2018", ["Monthly Remittance Form", "of Creditable Income Taxes Withheld (Expanded)"],
                 "Enter all required information in CAPITAL LETTERS using BLACK ink. Mark all applicable boxes with an \"X\". Two copies MUST be filed with the BIR and one held by the Taxpayer.", "0619-E 01/18 P1")
    y = row(p, top, 24, [C(1.25, "1", "For the Month of (MM/YYYY)", key="period", st="comb", groups=[2, 4], sep="/", fmt="digits"),
                         C(1.3, "2", "Due Date (MM/DD/YYYY)", key="due", st="date"), C(1, "3", "Amended Form?", key="amended", st="yn"),
                         C(1, "4", "Any Taxes Withheld?", key="any_tax", st="yn"), C(.8, "5", "ATC", key="atc", st="box", bw=50), C(.8, "6", "Tax Type Code", key="tax_type", st="box", bw=40)])
    y = part(p, y, "Part I - Background Information")
    y = _tin_rdo(p, y, "7", "8")
    y = _name_addr(p, y, "9", "10", "10A")
    y = _contact(p, y, "11", "12", "13")
    y = part(p, y, "Part II - Tax Remittance")
    y = line_item(p, y, "14", "Amount of Remittance", "remittance", h=16)
    y = line_item(p, y, "15", "Less: Amount Remitted from Previously Filed Form, if this is an amended form", "prev", h=16)
    y = line_item(p, y, "16", "Net Amount of Remittance (Item 14 Less Item 15)", "net", h=16)
    p.text(M + 3, y + 3.5, "17", 7.2, True)
    p.text(M + 14, y + 3.5, "Add: Penalties", 7.2)
    y += 14
    for no, lab, key in (("17A", "Surcharge", "surcharge"), ("17B", "Interest", "interest"), ("17C", "Compromise", "compromise"), ("17D", "Total Penalties (Sum of Items 17A to 17C)", "penalties")):
        y = line_item(p, y, no, lab, key, h=16, pre="        ")
    y = line_item(p, y, "18", "Total Amount of Remittance (Sum of Items 16 and 17D)", "total_due", h=16)
    y = _sig_block(p, y, "remittance form")
    y = L.payment(p, y, 19)
    y = L.validation(p, y, 52)
    L.footnote(p, y, "*NOTE: Please read the BIR Data Privacy Policy found in the BIR website (www.bir.gov.ph)")
    _guard(p, y + 10, "0619-E")
    L.frame(p, top, y)
    return [p]


# ------------------------------------------------------------------ 1601-EQ

def sheet_1601eq(v, f):
    sch = {s["key"]: s for s in v["schedules"]}
    atc_rows = sch.get("by_atc", {"rows": []})["rows"]
    p = Page("Page 1")
    top = L.head(p, "1601-EQ", "January 2018", ["Quarterly Remittance Return", "of Creditable Income Taxes Withheld (Expanded)"], CAPS, "1601-EQ 01/18ENCS P1")
    y = row(p, top, 24, [C(1.1, "1", "For the Year", key="year", st="comb", n=4, fmt="digits", bw=48),
                         C(1.9, "2", "Quarter", key="quarter", st="opts", opts=["1st", "2nd", "3rd", "4th"]),
                         C(1.2, "3", "Amended Return?", key="amended", st="yn"), C(1.2, "4", "Any Taxes Withheld?", key="any_tax", st="yn"),
                         C(1.3, "5", "No. of Sheet/s Attached", key="sheets", st="comb", n=3, bw=36)])
    y = part(p, y, "Part I - Background Information")
    y = _tin_rdo(p, y, "6", "7", tin_label="Taxpayer Identification Number (TIN)")
    y = _name_addr(p, y, "8", "9", "9A", addr_sub=ADDR_SUB2)
    y = _contact(p, y, "10", "11", "12")
    y = part(p, y, "Part II - Computation of Tax")
    cw = [(.75, "ATC", None), (1.9, "Tax Base (Consolidated for the Quarter)", None), (.8, "Tax Rate", None), (2.1, "Tax Withheld (Consolidated for the Quarter)", None)]
    # six ATC rows, each: number, ATC, tax base, rate, tax withheld
    xs = [M]
    tot = sum(c[0] for c in cw)
    for c in cw:
        xs.append(xs[-1] + CW * c[0] / tot)
    xs[0] = M + 22
    p.rect(M, y, CW, 15, fill=GREY, sw=0)
    for i, c in enumerate(cw):
        p.text(xs[i], y + 4, c[1], 6.8, a="c", w=xs[i + 1] - xs[i])
    p.line(M, y + 15, M + CW, y + 15)
    y += 15
    for k in range(6):
        ry = y + k * 15
        r = atc_rows[k] if k < len(atc_rows) else None
        p.text(M + 3, ry + 4, str(13 + k), 7.2, True)
        p.rect(xs[0] + 1, ry + 1.6, xs[1] - xs[0] - 2, 11.8)
        p.rect(xs[1] + 1, ry + 1.6, xs[2] - xs[1] - 2, 11.8)
        p.rect(xs[2] + 1, ry + 1.6, xs[3] - xs[2] - 2, 11.8)
        p.rect(xs[3] + 1, ry + 1.6, xs[4] - xs[3] - 3, 11.8)
        if r:
            p.fit(xs[0] + 4, ry + 4, xs[1] - xs[0] - 8, r["atc"], 7.5, True)
            p.fit(xs[1] + 4, ry + 4, xs[2] - xs[1] - 8, _money(r["income"]), 7.5, a="r")
            p.fit(xs[2] + 4, ry + 4, xs[3] - xs[2] - 8, f"{r['rate']:g}", 7.5, a="r")
            p.fit(xs[3] + 4, ry + 4, xs[4] - xs[3] - 9, _money(r["tax"]), 7.5, a="r")
        p.line(M, ry + 15, M + CW, ry + 15)
    y += 90
    if len(atc_rows) > 6:
        p.text(M + 3, y + 1, f"{len(atc_rows) - 6} more ATC(s) are on the attached schedule.", 6.2, i=True)
        y += 8
    y = line_item(p, y, "19", "Total Taxes Withheld for the Quarter (Sum of Items 13 to 18)", "withheld", h=14.4)
    y = line_item(p, y, "20", "1st Month of the Quarter", "month1", pre="Less: Remittances Made:", h=14.4)
    y = line_item(p, y, "21", "2nd Month of the Quarter", "month2", pre="                              ", h=14.4)
    y = line_item(p, y, "22", "Tax Remitted in Return Previously Filed, if this is an amended return", "prev", pre="      ", h=14.4)
    y = line_item(p, y, "23", "Over-remittance from Previous Quarter of the same taxable year", "overrem_prev", pre="      ", h=14.4)
    y = line_item(p, y, "24", "Total Remittances Made (Sum of Items 20 to 23)", "total_pay", h=14.4)
    y = line_item(p, y, "25", "Tax Still Due/(Over-remittance) (Item 19 Less Item 24)", "still_due", h=14.4)
    for no, lab, key, pre in (("26", "Surcharge", "surcharge", "Add: Penalties"), ("27", "Interest", "interest", None), ("28", "Compromise", "compromise", None)):
        y = line_item(p, y, no, lab, key, pre=pre, h=14.4)
    y = line_item(p, y, "29", "Total Penalties (Sum of Items 26 to 28)", "penalties", h=14.4)
    y = line_item(p, y, "30", "TOTAL AMOUNT STILL DUE/(Over-remittance) (Sum of Items 25 and 29)", "total_due", h=14.4)
    p.text(M + 3, y + 3.5, "If over-remittance, mark one (1) box only", 6.6)
    pick(p, "overrem_action", M + 122, y + 1, 12, ["To be refunded", "To be issued Tax Credit Certificate", "To be carried over to the next quarter within the same calendar year (not applicable for succeeding year)"], sz=5.2, box=7, gap=5)
    y += 14
    p.line(M, y, M + CW, y)
    y = L.declaration(p, y, "I/We declare under the penalties of perjury that this remittance form, and all its attachments, has been made in good faith, verified by me/us, and to the best of my/our knowledge and belief, is true and correct, pursuant to the provisions of the National Internal Revenue Code, as amended, and the regulations issued under authority thereof. (If Authorized Representative, attach authorization letter)")
    y = L.sig_row(p, y, key="signatory", h=44)
    y = L.agent_row(p, y, h=20)
    y = L.payment(p, y, 31)
    y = L.validation(p, y, 40)
    L.footnote(p, y, "*NOTE: Please read the BIR Data Privacy Policy found in the BIR website (www.bir.gov.ph)")
    _guard(p, y + 10, "1601-EQ")
    L.frame(p, top, y)
    return [p]


# ------------------------------------------------------------------ 2307

def sheet_2307(v, f):
    sch = {s["key"]: s for s in v["schedules"]}
    rows = sch.get("income_payments", {"rows": [], "totals": {}})
    p = Page("Page 1")
    top = L.head(p, "2307", "January 2018 (ENCS)", ["Certificate of Creditable Tax", "Withheld at Source"], "Fill in all applicable spaces. Mark all appropriate boxes with an \"X\".", "2307 01/18ENCS")
    y = row(p, top, 18, [C(1.15, "1", "For the Period", mode="inline", lw=.8, sz=7.2),
                         C(1.5, None, "From", key="from", st="date", mode="inline", lw=.3, sz=7), C(1.5, None, "To", key="to", st="date", mode="inline", lw=.3, sz=7)])
    y = part(p, y, "Part I - Payee Information")
    y = row(p, y, 17, [C(1, "2", "Taxpayer Identification Number (TIN)", key="payee_tin", st="tin", mode="inline", lw=.42, sz=7.2)])
    y = row(p, y, 27, [C(1, "3", "Payee's Name", sub="(Last Name, First Name, Middle Name for Individual OR Registered Name for Non-Individual)", key="payee_name", st="comb", groups=[52], fillw=True, bh=12, sz=7.2)])
    y = row(p, y, 27, [C(5.6, "4", "Registered Address", key="payee_address", st="comb", groups=[46], fillw=True, bh=12, sz=7.2),
                       C(1, "4A", "ZIP Code", key="payee_zip", st="comb", n=4, sz=7.2, bw=44)])
    y = row(p, y, 27, [C(1, "5", "Foreign Address, if applicable", key="payee_foreign", st="comb", groups=[52], fillw=True, bh=12, sz=7.2)])
    y = part(p, y, "Part II - Payor Information")
    y = row(p, y, 17, [C(1, "6", "Taxpayer Identification Number (TIN)", key="tin", st="tin", mode="inline", lw=.42, sz=7.2)])
    y = row(p, y, 27, [C(1, "7", "Payor's Name", sub="(Last Name, First Name, Middle Name for Individual OR Registered Name for Non-Individual)", key="agent_name", st="comb", groups=[52], fillw=True, bh=12, sz=7.2)])
    y = row(p, y, 27, [C(5.6, "8", "Registered Address", key="address", st="comb", groups=[46], fillw=True, bh=12, sz=7.2),
                       C(1, "8A", "ZIP Code", key="zip", st="comb", n=4, sz=7.2, bw=44)])
    y = part(p, y, "Part III - Details of Monthly Income Payments and Taxes Withheld")
    kinds = ["txt", "txt", "num", "num", "num", "num", "num"]
    w7 = [2.6, .8, 1.25, 1.25, 1.25, 1.25, 1.5]
    heads = ["Income Payments Subject to Expanded Withholding Tax", "ATC", "1st Month of the Quarter", "2nd Month of the Quarter", "3rd Month of the Quarter", "Total", "Tax Withheld for the Quarter"]
    data = [[r["nature"] or r["atc"], r["atc"], _money(r["m1"]), _money(r["m2"]), _money(r["m3"]), _money(r["m1"] + r["m2"] + r["m3"]), _money(r["tax"])] for r in rows["rows"][:10]]
    y = table(p, y, [(w7[i], heads[i], kinds[i]) for i in range(7)], rows=10, hdr_h=24, row_h=13.6, data=data)
    t = rows.get("totals") or {}
    tot = [["Total", "", _money(t.get("m1", 0)), _money(t.get("m2", 0)), _money(t.get("m3", 0)), _money(t.get("income", 0)), _money(t.get("tax", 0))]]
    y = table(p, y, [(w7[i], "", kinds[i]) for i in range(7)], rows=1, hdr_h=0, row_h=14, data=tot)
    y = table(p, y, [(w7[0], "Money Payments Subject to Withholding of Business Tax (Government & Private)", "txt")] + [(w7[i], "", kinds[i]) for i in range(1, 7)], rows=8, hdr_h=22, row_h=13.6)
    y = table(p, y, [(w7[i], "", kinds[i]) for i in range(7)], rows=1, hdr_h=0, row_h=14, data=[["Total", "", "", "", "", "", ""]])
    y = L.declaration(p, y, "We declare under the penalties of perjury that this certificate has been made in good faith, verified by us, and to the best of our knowledge and belief, is true and correct, pursuant to the provisions of the National Internal Revenue Code, as amended, and the regulations issued under authority thereof. Further, we give our consent to the processing of our information as contemplated under the *Data Privacy Act of 2012 (R.A. No. 10173) for legitimate and lawful purposes.")
    txtline(p, "signatory", M + 90, y + 14, CW - 180, 12, sz=8, a="c")
    p.line(M + 90, y + 30, M + CW - 90, y + 30, 0.4)
    p.para(M, y + 31, CW, "Signature over Printed Name of Payor/Payor's Authorized Representative/Tax Agent (Indicate Title/Designation and TIN)", 6.4, a="c", lh=1.1)
    y += 46
    y = L.agent_row(p, y, h=20)
    p.rect(M, y, CW, 11, fill=GREY, sw=0)
    p.text(M, y + 2, "CONFORME:", 6.8, a="c", w=CW)
    y += 11
    p.line(M + 90, y + 30, M + CW - 90, y + 30, 0.4)
    p.para(M, y + 31, CW, "Signature over Printed Name of Payee/Payee's Authorized Representative/Tax Agent (Indicate Title/Designation and TIN)", 6.4, a="c", lh=1.1)
    y += 46
    y = L.agent_row(p, y, h=20)
    L.footnote(p, y, "*NOTE: The BIR Data Privacy is in the BIR website (www.bir.gov.ph)")
    _guard(p, y + 10, "2307")
    L.frame(p, top, y)
    return [p]


# ------------------------------------------------------------------ 2550Q

def sheet_2550q(v, f):
    p1 = Page("Page 1")
    top = L.head(p1, "2550Q", "January 2023 (ENCS)", ["Quarterly Value-Added Tax (VAT) Return"],
                 "Enter all required information in CAPITAL LETTERS using BLACK ink. Mark applicable boxes with an \"X\". Two copies MUST be filed with the BIR and one held by the Taxpayer.", "2550Q 01/23ENCS P1")
    y = row(p1, top, 30, [C(1.2, "1", "For the", key="basis", st="opts", opts=["Calendar", "Fiscal"], sz=7), C(1.1, "2", "Year Ended (MM/YYYY)", key="year_end", st="comb", groups=[2, 4], sep="/", fmt="digits"),
                          C(1.5, "3", "Quarter", key="quarter", st="opts", opts=["1st", "2nd", "3rd", "4th"]),
                          C(1.7, "4", "Return Period (MM/DD/YY)", sz=7)])
    x4 = M + CW * 3.8 / 5.5
    p1.text(x4 + 4, y - 17, "From", 6.4)
    comb(p1, "from", x4 + 24, y - 18, 64, 11, [2, 2, 2], "/", fmt="digits")
    p1.text(x4 + 98, y - 17, "To", 6.4)
    comb(p1, "to", x4 + 108, y - 18, 64, 11, [2, 2, 2], "/", fmt="digits")
    y = row(p1, y, 20, [C(1.2, "5", "Amended Return?", key="amended", st="yn", mode="inline", lw=.5, sz=7), C(1.3, "6", "Short Period Return?", key="short", st="yn", mode="inline", lw=.56, sz=7),
                        C(1.2, "7", "Number of Sheet/s Attached", key="sheets", st="comb", n=3, mode="inline", lw=.6, sz=7)])
    y = part(p1, y, "Part I - Background Information")
    y = _tin_rdo(p1, y, "8", "9")
    y = _name_addr(p1, y, "10", "11", "11A", name_lbl="Taxpayer's Name", addr_sub=ADDR_SUB)
    y = row(p1, y, 17, [C(1.6, "12", "Contact Number (Landline/Cellphone No.)", key="phone", st="comb", n=12, mode="inline", lw=.42, sz=6.8),
                        C(2.2, "13", "Email Address", key="email", st="comb", groups=[24], fillw=True, mode="inline", lw=.2, sz=7)])
    y = row(p1, y, 20, [C(1.6, "14", "Are you availing of tax relief under Special Law or International Tax Treaty?", key="relief", st="yn", mode="inline", lw=.66, sz=6.6),
                        C(1.4, "14A", "If yes, specify", key="relief_spec", st="comb", groups=[26], fillw=True, mode="inline", lw=.3, sz=7)])
    y = part(p1, y, "Part II - Total Tax Payable")
    y = line_item(p1, y, "15", "Net VAT Payable/(Excess Input Tax)", "net15", sub="(From Part IV, Item 56)", h=15.5)
    p1.text(M + 3, y + 1.6, "Less: Total Tax Credits/Payments", 6.8)
    y += 11.5
    y = line_item(p1, y, "16", "Creditable VAT Withheld", "cwv", sub="(From Part V - Schedule 3, Column D)", h=15.5)
    y = line_item(p1, y, "17", "Advance VAT Payments", "advance", sub="(From Part V - Schedule 4)", h=15.5)
    y = line_item(p1, y, "18", "VAT paid in return previously filed, if this is an amended return", "prev", h=15.5)
    y = line_item(p1, y, "19", "Other Credits/Payment (Specify)", "other_credit", h=15.5)
    y = line_item(p1, y, "20", "Total Tax Credits/Payment (Sum of Items 16 to 19)", "credits", h=15.5)
    y = line_item(p1, y, "21", "Tax Still Payable/(Excess Credits) (Item 15 Less Item 20)", "still_due", h=15.5)
    for no, lab, key, pre in (("22", "Surcharge", "surcharge", "Add: Penalties"), ("23", "Interest", "interest", None), ("24", "Compromise", "compromise", None)):
        y = line_item(p1, y, no, lab, key, pre=pre, h=15.5)
    y = line_item(p1, y, "25", "Total Penalties (Sum of Items 22 to 24)", "penalties", h=15.5)
    y = line_item(p1, y, "26", "TOTAL AMOUNT PAYABLE/(Excess Credits) (Sum of Items 21 and 25)", "total_due", h=15.5)
    y = L.declaration(p1, y, DECL.format(what="return"))
    y = L.sig_row(p1, y, key="signatory", h=46)
    y = L.agent_row(p1, y)
    y = L.payment(p1, y, 27)
    y = L.validation(p1, y, 48)
    L.footnote(p1, y, "*NOTE: The BIR Data Privacy Policy is in the BIR website (www.bir.gov.ph)")
    _guard(p1, y + 10, "2550Q p1")
    L.frame(p1, top, y)

    p2 = Page("Page 2")
    y = L.tin_strip(p2, 0, "2550Q", "January 2023 (ENCS)", ["Quarterly Value-Added Tax (VAT) Return"], 2, "2550Q 01/23ENCS P2", name_label="Taxpayer's Last Name (if Individual)/ Registered Name (if Non-Individual)", name_key="agent_name")
    top2 = M + 26
    y = part(p2, y, "Part IV - Details of VAT Computation")
    aw = 150.0

    def two(y, no, label, ka, kb, h=15.0, hdr=False, sub=None):
        lw = CW - 2 * aw
        p2.rect(M, y, lw, h, fill=GREY, sw=0)
        p2.text(M + 2.5, y + 2.6 if h < 20 else y + 3, no, 7, True)
        lines = L.simpleSplit(label, L.FONT, 6.8, lw - 24)
        cy = y + (h - len(lines) * 6.8 * L.LEAD) / 2
        for ln in lines:
            p2.text(M + 18, cy, ln, 6.8)
            cy += 6.8 * L.LEAD
        for key, xx in ((ka, M + lw), (kb, M + lw + aw)):
            if key:
                amount(p2, key, xx, y + 1.4, aw - 2, h - 2.8, ni=10)
            else:
                p2.rect(xx + 1, y + 1.4, aw - 2, h - 2.8, fill="#d8d8d8", sw=0.4)
        p2.line(M + lw, y, M + lw, y + h)
        p2.line(M + lw + aw, y, M + lw + aw, y + h)
        p2.line(M, y + h, M + CW, y + h)
        return y + h

    def sub(y, left, a, b):
        lw = CW - 2 * aw
        p2.rect(M, y, CW, 12, fill="#efefef", sw=0)
        p2.text(M + 3, y + 2.6, left, 6.8, True)
        p2.text(M + lw, y + 2.6, a, 6.8, True, a="c", w=aw)
        p2.text(M + lw + aw, y + 2.6, b, 6.8, True, a="c", w=aw)
        p2.line(M + lw, y, M + lw, y + 12)
        p2.line(M + lw + aw, y, M + lw + aw, y + 12)
        p2.line(M, y + 12, M + CW, y + 12)
        return y + 12

    y = sub(y, "Total Sales and Output Tax", "A. Sales for the Quarter (Exclusive of VAT)", "B. Output Tax for the Quarter")
    y = two(y, "31", "VATable-Sales to Private Individuals/ Corporations", "vatable", "out_private")
    y = two(y, "32", "VATable-Sales to Government", "govt", "out_govt")
    y = two(y, "33", "Zero-Rated Sales", "zero", None)
    y = two(y, "34", "Exempt Sales", "exempt", None)
    y = two(y, "35", "Total Sales & Output Tax Due (Sum of Items 31A to 34A)/(Sum of Items 31B and 32B)", "total_sales", "output", h=22)
    y = sub(y, "Less: Allowable Input Tax", "", "B. Input Tax")
    y = two(y, "36", "Input Tax Carried Over from Previous Quarter", None, "carry")
    y = two(y, "37", "Input Tax Deferred on Capital Goods Exceeding P1 Million from Previous Quarter (From Part V - Schedule 1 Col E)", None, "capital", h=22)
    y = two(y, "38", "Transitional Input Tax", None, "other_begin")
    y = two(y, "39", "Presumptive Input Tax", None, "presumptive")
    y = two(y, "40", "Others (Specify)", None, "other_in")
    y = two(y, "41", "Total (Sum of Items 36B to 40B)", None, "total_prev")
    y = sub(y, "Current Transactions", "A. Purchases", "B. Input Tax")
    y = two(y, "42", "Domestic Purchases", "dom_purch", "current")
    y = two(y, "43", "Services Rendered by Non-residents", "nr_purch", "nr_input")
    y = two(y, "44", "Importations", "imp_purch", "imp_input")
    y = two(y, "45", "Others (Specify)", "oth_purch", "oth_input")
    y = two(y, "46", "Domestic Purchases with No Input Tax", "no_input_purch", None)
    y = two(y, "47", "VAT- Exempt Importations", "exempt_imp", None)
    y = two(y, "48", "Total Current Purchases/Input Tax (Sum of Items 42A to 47A)/(Sum of Items 42B to 45B)", "total_purch", "total_cur_input", h=22)
    y = two(y, "49", "Total Available Input Tax (Sum of Items 41B and 48B)", None, "available")
    y = sub(y, "Less: Deductions from Input Tax", "", "B. Input Tax")
    y = two(y, "50", "Input Tax on Purchases/Importation of Capital Goods exceeding P1 Million deferred for the succeeding period (From Schedule 1, Column I)", None, "defer_cap", h=22)
    y = two(y, "51", "Input Tax Attributable to VAT Exempt Sales (From Part V - Schedule 2)", None, "deductions")
    y = two(y, "52", "VAT Refund/TCC claimed", None, "refund_tcc")
    y = two(y, "53", "Others (Specify)", None, "other_ded")
    y = two(y, "54", "Total Deductions from Input Tax (Sum of Items 50B to 53B)", None, "total_deductions")
    y = two(y, "55", "Total Allowable Input Tax (Item 49B Less Item 54B)", None, "allowable")
    y = two(y, "56", "Net VAT Payable/(Excess Input Tax) (Item 35B Less Item 55B) (To Part II, Item 15)", None, "net_vat")
    y = part(p2, y, "Part V - Schedules")
    p2.text(M + 3, y + 2, "Schedule 1 - Amortized Input Tax from Capital Goods (Attach additional sheet/s, if necessary)", 6.6, True)
    y += 11
    y = table(p2, y, [(1.1, "Date Purchased/ Imported (A)", None), (.5, "Source Code* (B)", None), (1.3, "Description (C)", None), (1.2, "Amount of Purchases/ Importation of Capital Goods Exceeding P 1 M (D)", None),
                      (1.2, "Balance of Input Tax from Previous Period (E)", None), (.9, "Estimated Life (in months) (F)", None), (1.0, "Recognized Life (in Months) Remaining Life (G)", None),
                      (1.1, "Allowable Input Tax for the Period** (H)", None), (1.3, "Balance of Input Tax to be carried to Next Period (E) Less (H) (I)", None)], rows=2, hdr_h=40, row_h=12)
    p2.text(M + 3, y + 2, "Total (Column E - To Part IV, Item 37B)/(Column I - To Part IV, Item 50B)", 6.4)
    p2.line(M, y + 11, M + CW, y + 11)
    p2.text(M + 3, y + 12, "* D for Domestic Purchase; I for Importation   **E divided by G multiplied by the Number of months in use during the quarter", 5.6, i=True)
    y += 20
    p2.text(M + 3, y + 1, "Schedule 2 - Input Tax Attributable to VAT Exempt Sales", 6.6, True)
    y += 10
    p2.text(M + 3, y, "Input Tax directly attributable to VAT Exempt Sale", 6.4)
    p2.text(M + 3, y + 8, "Add: Ratable portion of Input Tax not directly attributable to any activity: VAT Exempt Sale / Total Sales x Amount of Input Tax not directly attributable", 6.4)
    p2.text(M + 3, y + 16, "Total Input Tax attributable to Exempt Sale (To Part IV, Item 51)", 6.4)
    y += 24
    p2.text(M + 3, y + 1, "Schedule 3 - Creditable VAT Withheld (Attach additional sheet/s, if necessary)", 6.6, True)
    y += 10
    y = table(p2, y, [(1.2, "(A) Period Covered", None), (2.6, "(B) Name of Withholding Agent", None), (1.5, "(C) Income Payment", None), (1.5, "(D) Total Tax Withheld", None)], rows=2, hdr_h=13, row_h=11)
    p2.text(M + 3, y + 2, "Total (Column D - To Part II, Item 16)", 6.4)
    y += 13
    p2.line(M, y, M + CW, y)
    p2.text(M + 3, y + 1, "Schedule 4 - Advance VAT Payment (Attach additional sheet/s, if necessary)", 6.6, True)
    y += 10
    y = table(p2, y, [(1, "(A) Period Covered", None), (1.4, "(B) Name of Miller", None), (1.4, "(C) Name of Taxpayer", None), (1.3, "(D) Official Receipt Number", None), (1.2, "(E) Amount Paid", None)], rows=2, hdr_h=13, row_h=11)
    p2.text(M + 3, y + 2, "Total (To Part II, Item 17)", 6.4)
    y += 13
    p2.line(M, y, M + CW, y)
    _guard(p2, y, "2550Q p2")
    L.frame(p2, top2, y)
    return [p1, p2]


# ------------------------------------------------------------------ 1702Q

def sheet_1702q(v, f):
    p1 = Page("Page 1")
    top = L.head(p1, "1702Q", "January 2018 (ENCS)", ["Quarterly Income Tax Return", "For Corporations, Partnerships and Other Non-Individual Taxpayers"],
                 "Enter all required information in CAPITAL LETTERS. Mark applicable boxes with an \"X\". Two copies MUST be filed with the BIR and one held by the taxpayer.", "1702Q 01/18ENCS P1")
    y = row(p1, top, 28, [C(1.2, "1", "For", key="basis", st="opts", opts=["Calendar", "Fiscal"], sz=7), C(1.3, "2", "Year Ended (MM/20YY)", key="year_end", st="comb", groups=[2, 4], sep="/", fmt="digits"),
                          C(1.5, "3", "Quarter", key="quarter", st="opts", opts=["1st", "2nd", "3rd"]), C(1.1, "4", "Amended Return?", key="amended", st="yn"),
                          C(2.2, "5", "Alphanumeric Tax Code (ATC)", key="atc", st="box", sz=6.6, bw=108)])
    y = part(p1, y, "Part I - Background Information")
    y = _tin_rdo(p1, y, "6", "7")
    y = row(p1, y, 27, [C(1, "8", "Registered Name", sub="(Enter only 1 letter per box using CAPITAL LETTERS)", key="agent_name", st="comb", groups=[52], fillw=True, bh=12, sz=7.2)])
    y = row(p1, y, 43, [C(1, "9", "Registered Address", sub="(Indicate complete address. If the registered address is different from the current address, go to the RDO to update registered address by using BIR Form No. 1905)", key="address", st="comb", groups=[52], fillw=True, rows=2, bh=22, sz=7.2)])
    y = row(p1, y, 16, [C(5.6, None, ""), C(1.5, "9A", "ZIP Code", key="zip", st="comb", n=4, mode="inline", lw=.5, sz=7.2)])
    y = row(p1, y, 16, [C(1.7, "10", "Contact Number (Landline/Cellphone No.)", key="phone", st="comb", n=12, mode="inline", lw=.4, sz=6.8),
                        C(1.7, "11", "Email Address", key="email", st="comb", groups=[24], fillw=True, mode="inline", lw=.25, sz=7)])
    y = row(p1, y, 17, [C(1, "12", "Method of Deductions", key="method", st="opts", opts=["Itemized Deductions [Section 34 (A-J), NIRC]", "Optional Standard Deduction (OSD) - 40% of Gross Income [Section 34(L) NIRC, as amended]"], mode="inline", lw=.19, sz=6.8)])
    y = row(p1, y, 20, [C(1.6, "13", "Are you availing of tax relief under Special Law/International Tax Treaty?", key="relief", st="yn", mode="inline", lw=.66, sz=6.6),
                        C(1.4, "13A", "If yes, specify", key="relief_spec", st="comb", groups=[26], fillw=True, mode="inline", lw=.3, sz=7)])
    y = part(p1, y, "Part II - Total Tax Payable")
    p1.text(M + CW - 270, y + 1.5, "(DO NOT enter Centavos; 49 Centavos or Less drop down; 50 or more round up)", 6, i=True)
    y += 8
    y = line_item(p1, y, "14", "Income Tax Due - Regular/Normal Rate", "tax_due", sub="(From Part IV - Schedule 2, Item 13)", h=15)
    y = line_item(p1, y, "15", "Unexpired Excess of Prior Year's MCIT over Regular/Normal Income Tax Rate", "mcit_excess", sub="(deductible only if the quarterly's tax due is the regular/normal rate)", pre="Less:", h=19, sz=6.8)
    y = line_item(p1, y, "16", "Balance/Income Tax Still Due - Regular/Normal Rate (Item 14 Less item 15)", "balance_regular", h=15)
    y = line_item(p1, y, "17", "Add: Income Tax Due - Special Rate", "special_tax", sub="(From Part IV - Schedule 1, Item 13)", h=15)
    y = line_item(p1, y, "18", "Aggregate Income Tax Due (Sum of Items 16 and 17)", "aggregate", h=15)
    y = line_item(p1, y, "19", "Less: Total Tax Credits/Payments", "credits", sub="(From Part IV - Schedule 4, Item 7)", h=15)
    y = line_item(p1, y, "20", "Net Tax Payable / (Overpayment) (Item 18 Less Item 19)", "still_due", h=15)
    for no, lab, key, pre in (("21", "Surcharge", "surcharge", "Add: Penalties"), ("22", "Interest", "interest", None), ("23", "Compromise", "compromise", None)):
        y = line_item(p1, y, no, lab, key, pre=pre, h=15)
    y = line_item(p1, y, "24", "Total Penalties (Sum of Items 21 to 23)", "penalties", h=15)
    y = line_item(p1, y, "25", "TOTAL AMOUNT PAYABLE / (Overpayment) (Sum of Items 20 and 24)", "total_due", h=15)
    y = L.declaration(p1, y, "We declare under the penalties of perjury that this return, and all its attachments, have been made in good faith, verified by us, and to the best of our knowledge and belief, are true and correct, pursuant to the provisions of the National Internal Revenue Code, as amended, and the regulations issued under authority thereof. (If signed by an Authorized Representative, indicate TIN and attach authorization letter)")
    half = CW * 0.4
    y0 = y
    txtline(p1, "signatory", M + 14, y + 16, CW / 2 - 100, 11, sz=8, a="c")
    p1.line(M + 14, y + 29, M + CW / 2 - 84, y + 29, 0.4)
    p1.line(M + CW / 2 + 6, y + 29, M + CW - 84, y + 29, 0.4)
    p1.para(M + 6, y + 30, CW / 2 - 90, "Signature over Printed Name of President/Principal Officer/ Authorized Representative", 6, a="c", lh=1.1)
    p1.para(M + CW / 2 + 2, y + 30, CW / 2 - 90, "Signature over Printed Name of Treasurer/ Assistant Treasurer", 6, a="c", lh=1.1)
    p1.text(M + CW - 82, y + 4, "26", 7.2, True)
    p1.text(M + CW - 70, y + 3, "Number of", 6.4)
    p1.text(M + CW - 70, y + 10, "Attachments", 6.4)
    comb(p1, "attachments", M + CW - 76, y + 20, 70, 11, [4], fill=True)
    p1.line(M + CW - 84, y, M + CW - 84, y + 44)
    y += 44
    p1.line(M, y, M + CW, y)
    y = row(p1, y, 20, [C(1, None, "Title of Signatory", key="signatory_title", st="box", sz=6.4, bh=9), C(1, None, "TIN", key="signatory_tin", st="tin", sz=6.4, bh=9),
                        C(1, None, "Title of Signatory", st="box", sz=6.4, bh=9), C(1, None, "TIN", st="tin", sz=6.4, bh=9)])
    y = L.payment(p1, y, 27)
    y = L.validation(p1, y, 42)
    L.footnote(p1, y, "*NOTE: Please read the BIR Data Privacy Policy found in the BIR website (www.bir.gov.ph)")
    _guard(p1, y + 10, "1702Q p1")
    L.frame(p1, top, y)

    p2 = Page("Page 2")
    y = L.tin_strip(p2, 0, "1702Q", "January 2018 (ENCS)", ["Quarterly Income Tax Return"], 2, "1702Q 01/18ENCS P2", name_label="Registered Name", name_key="agent_name")
    top2 = M + 26
    y = part(p2, y, "Part IV - Schedules")
    p2.text(M + CW - 240, y - 8.6, "(DO NOT enter Centavos; 49 Centavos or Less drop down; 50 or more round up)", 5.6, i=True)

    def sched_line(y, no, label, key, h=13.6):
        return line_item(p2, y, no, label, key, h=h, aw=168, ni=11, sz=6.8)

    def two_col(y, no, label, h=13.6):
        # Schedule 1 (exempt / special): the two columns are left blank, this company files under the regular rate
        lw = CW - 2 * 130
        p2.rect(M, y, lw, h, fill=GREY, sw=0)
        p2.text(M + 2.5, y + (h - 6.8) / 2 - 0.3, no, 6.8, True)
        p2.fit(M + 14, y + (h - 6.8) / 2 - 0.3, lw - 18, label, 6.8)
        for xx in (M + lw, M + lw + 130):
            p2.line(xx, y, xx, y + h)
        for xx in (M + lw, M + lw + 130):
            amount(p2, None, xx, y + 1.4, 128, h - 2.8, ni=9)
        p2.line(M, y + h, M + CW, y + h)
        return y + h

    p2.rect(M, y, CW, 12, fill="#efefef", sw=0)
    p2.text(M + 3, y + 2.4, "Schedule 1 - Declaration this Quarter", 6.8, True)
    p2.text(M + CW - 260, y + 2.4, "A. EXEMPT", 6.8, True, a="c", w=130)
    p2.text(M + CW - 130, y + 2.4, "B. SPECIAL", 6.8, True, a="c", w=130)
    y += 12
    for no, lab in (("1", "Sales/Receipts/Revenues/Fees"), ("2", "Less: Cost of Sales/Services"), ("3", "Gross Income from Operation (Item 1 Less Item 2)"),
                    ("4", "Add: Non-Operating and Other Taxable Income"), ("5", "Total Gross Income (Sum of Items 3 and 4)"), ("6", "Less: Deductions"),
                    ("7", "Taxable Income this Quarter (Item 5 less Item 6)"), ("8", "Add: Taxable Income Previous Quarter/s"), ("9", "Total Taxable Income to Date (Sum of Items 7 & 8)"),
                    ("10", "Applicable Income Tax Rate [except minimum corporate income tax (MCIT) rate]"), ("11", "Income Tax Due Other than MCIT (Item 9 x Item 10)"),
                    ("12", "Less: Share of Other Agencies, if remitted directly"), ("13", "Net Income Tax Due to National Government (Item 11 Less Item 12) (To Part II Item 17)")):
        y = two_col(y, no, lab, 12.6)
    p2.rect(M, y, CW, 12, fill="#efefef", sw=0)
    p2.text(M + 3, y + 2.4, "Schedule 2 - Declaration this Quarter - REGULAR/NORMAL RATE", 6.8, True)
    p2.line(M, y + 12, M + CW, y + 12)
    y += 12
    for no, lab, key in (("1", "Sales/Receipts/Revenues/Fees", "revenue"), ("2", "Less: Cost of Sales/Services", "cogs"), ("3", "Gross Income from Operation (Item 1 Less Item 2)", "gross"),
                         ("4", "Add: Non-Operating and Other Taxable Income", "other_income"), ("5", "Total Gross Income (Sum of Items 3 and 4)", "total_gross"),
                         ("6", "Less: Deductions", "deductions"), ("7", "Taxable Income this Quarter (Item 5 less Item 6)", "taxable_q"),
                         ("8", "Add: Taxable Income Previous Quarter/s", "taxable_prev"), ("9", "Total Taxable Income to Date (Sum of Items 7 and 8)", "taxable"),
                         ("10", "Applicable Income Tax Rate (except MCIT rate)", "rate"), ("11", "Income Tax Due Other than MCIT (Item 9 multiply by Item 10)", "rcit"),
                         ("12", "Minimum Corporate Income Tax (MCIT) (From Schedule 3 Item 6)", "mcit"),
                         ("13", "Income Tax Due (Normal Income Tax in Item 11 or MCIT in Item 12 whichever is higher) (To Part II Item 14)", "sched_due")):
        y = sched_line(y, no, lab, key, 12.6)
    p2.rect(M, y, CW, 12, fill="#efefef", sw=0)
    p2.text(M + 3, y + 2.4, "Schedule 3 - Computation of Minimum Corporate Income (MCIT) Tax for the Quarter/s", 6.8, True)
    p2.line(M, y + 12, M + CW, y + 12)
    y += 12
    for no, lab, key in (("1", "Gross Income Regular/Normal Rate - 1st Quarter", "gi_q1"), ("2", "Gross Income Regular/Normal Rate - 2nd Quarter", "gi_q2"),
                         ("3", "Gross Income Regular/Normal Rate - 3rd Quarter", "gi_q3"), ("4", "Total Gross Income (Sum of Items 1 to 3)", "gi_total"),
                         ("5", "MCIT Rate", "mcit_rate"), ("6", "Minimum Corporate Income Tax (To Schedule 2 Item 12)", "mcit")):
        y = sched_line(y, no, lab, key, 12.6)
    p2.rect(M, y, CW, 12, fill="#efefef", sw=0)
    p2.text(M + 3, y + 2.4, "Schedule 4 - Tax Credits/Payments (attach additional sheet/s, if necessary)", 6.8, True)
    p2.line(M, y + 12, M + CW, y + 12)
    y += 12
    for no, lab, key in (("1", "Prior Year's Excess Credits", "prior_excess"), ("2", "Tax payment/s for the previous quarter/s of the same taxable year other than MCIT", "prior_paid"),
                         ("3", "MCIT payment/s for the previous quarter/s of the same taxable year", "prior_mcit"), ("4", "Creditable Tax Withheld for the previous quarter/s", "prior_cwt"),
                         ("5", "Creditable Tax Withheld per BIR Form No. 2307 for this quarter", "cwt"), ("6", "Tax paid in return previously filed if this is an amended return", "prev_return"),
                         ("6a", "Other Tax Credits/Payments (specify below) a", "other_credits"), ("6b", "b", "other_b"),
                         ("7", "Total Tax Credits/Payments (Sum of Items 1 to 6b) (To Part II Item 19)", "credits")):
        y = sched_line(y, no, lab, key, 12.6)
    _guard(p2, y, "1702Q p2")
    L.frame(p2, top2, y)
    return [p1, p2]


# ------------------------------------------------------------------ 2316

def sheet_2316(v, f):
    p = Page("Page 1")
    top = L.head(p, "2316", "September 2021 (ENCS)", ["Certificate of Compensation", "Payment/Tax Withheld"], "For Compensation Payment With or Without Tax Withheld", "2316 9/21ENCS")
    LW = 300.0
    y = row(p, top, 24, [C(1, "1", "For the Year", sub="(YYYY)", key="year", st="comb", n=4, fmt="digits", bw=50),
                         C(1.1, "2", "For the Period", sz=7)], w=CW)
    x2 = M + CW / 2.1
    p.text(x2 + 8, y - 12.5, "From (MM/DD)", 6.2)
    comb(p, "from", x2 + 60, y - 13.5, 44, 11, [2, 2], "/", fmt="digits")
    p.text(x2 + 118, y - 12.5, "To (MM/DD)", 6.2)
    comb(p, "to", x2 + 164, y - 13.5, 44, 11, [2, 2], "/", fmt="digits")
    y0 = y
    # ---- left column
    xL, wL = M, LW
    yl = part(p, y0, "Part I - Employee Information", x=xL, w=wL)
    yl = row(p, yl, 17, [C(1, "3", "TIN", key="emp_tin", st="tin", mode="inline", lw=.14, sz=7.2)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(2.3, "4", "Employee's Name", sub="(Last Name, First Name, Middle Name)", key="emp_name", st="comb", groups=[28], fillw=True, bh=12, sz=6.6),
                         C(.8, "5", "RDO Code", key="emp_rdo", st="comb", n=3, bw=36, sz=6.6)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(2.3, "6", "Registered Address", key="emp_address", st="comb", groups=[28], fillw=True, bh=12, sz=6.6), C(.8, "6A", "ZIP Code", key="emp_zip", st="comb", n=4, bw=44, sz=6.6)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(2.3, "6B", "Local Home Address", key="emp_home", st="comb", groups=[28], fillw=True, bh=12, sz=6.6), C(.8, "6C", "ZIP Code", key="emp_home_zip", st="comb", n=4, bw=44, sz=6.6)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(1, "6D", "Foreign Address", key="emp_foreign", st="comb", groups=[34], fillw=True, bh=12, sz=6.6)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(1.2, "7", "Date of Birth (MM/DD/YYYY)", key="emp_dob", st="date", sz=6.4, bh=11), C(1.3, "8", "Contact Number", key="emp_phone", st="comb", n=11, sz=6.4, bh=11)], x=xL, w=wL)
    yl = row(p, yl, 17, [C(1, "9", "Statutory Minimum Wage rate per day", key="smw_day", st="amt", mode="inline", lw=.5, sz=6.8, ni=7)], x=xL, w=wL)
    yl = row(p, yl, 17, [C(1, "10", "Statutory Minimum Wage rate per month", key="smw_month", st="amt", mode="inline", lw=.5, sz=6.8, ni=7)], x=xL, w=wL)
    yl = row(p, yl, 24, [C(1, "11", "Minimum Wage Earner (MWE) whose compensation is exempt from withholding tax and not subject to income tax", key="mwe", st="opts", opts=[""], mode="inline", lw=.9, sz=6.4)], x=xL, w=wL)
    yl = part(p, yl, "Part II - Employer Information (Present)", x=xL, w=wL)
    yl = row(p, yl, 17, [C(1, "12", "TIN", key="tin", st="tin", mode="inline", lw=.14, sz=7.2)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(1, "13", "Employer's Name", key="agent_name", st="comb", groups=[34], fillw=True, bh=12, sz=6.8)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(2.3, "14", "Registered Address", key="address", st="comb", groups=[28], fillw=True, bh=12, sz=6.6), C(.8, "14A", "ZIP Code", key="zip", st="comb", n=4, bw=44, sz=6.6)], x=xL, w=wL)
    yl = row(p, yl, 19, [C(1, "15", "Type of Employer", key="employer_type", st="opts", opts=["Main Employer", "Secondary Employer"], mode="inline", lw=.3, sz=6.8)], x=xL, w=wL)
    yl = part(p, yl, "Part III - Employer Information (Previous)", x=xL, w=wL)
    yl = row(p, yl, 17, [C(1, "16", "TIN", st="tin", mode="inline", lw=.14, sz=7.2)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(1, "17", "Employer's Name", st="comb", groups=[34], fillw=True, bh=12, sz=6.8)], x=xL, w=wL)
    yl = row(p, yl, 23, [C(2.3, "18", "Registered Address", st="comb", groups=[28], fillw=True, bh=12, sz=6.6), C(.8, "18A", "ZIP Code", st="comb", n=4, bw=44, sz=6.6)], x=xL, w=wL)
    yl = part(p, yl, "Part IVA - Summary", x=xL, w=wL)

    def sl(y, no, label, key, sub=None, h=21.0, indent=0):
        return line_item(p, y, no, label, key, sub=sub, h=h, x=xL, w=wL, aw=112, ni=8, sz=6.6)

    yl = sl(yl, "19", "Gross Compensation Income from Present Employer (Sum of Items 38 and 52)", "gross")
    yl = sl(yl, "20", "Less: Total Non-Taxable/Exempt Compensation Income from Present Employer (From Item 38)", "total_nt_s")
    yl = sl(yl, "21", "Taxable Compensation Income from Present Employer (Item 19 Less Item 20) (From Item 52)", "taxable")
    yl = sl(yl, "22", "Add: Taxable Compensation Income from Previous Employer, if applicable", "prev_taxable")
    yl = sl(yl, "23", "Gross Taxable Compensation Income (Sum of Items 21 and 22)", "gross_taxable")
    yl = sl(yl, "24", "Tax Due", "tax_due", h=15)
    p.text(xL + 3, yl + 2, "25", 6.6, True)
    p.text(xL + 14, yl + 2, "Amount of Taxes Withheld", 6.6)
    yl += 11
    yl = sl(yl, "25A", "Present Employer", "tax_withheld", h=14)
    yl = sl(yl, "25B", "Previous Employer, if applicable", "tax_prev", h=14)
    yl = sl(yl, "26", "Total Amount of Taxes Withheld as adjusted (Sum of Items 25A and 25B)", "tax_adjusted")
    yl = sl(yl, "27", "5% Tax Credit (PERA Act of 2008)", "pera", h=15)
    yl = sl(yl, "28", "Total Taxes Withheld (Sum of Items 26 and 27)", "total_withheld", h=15)

    # ---- right column
    xR, wR = M + LW, CW - LW
    yr = part(p, y0, "Part IV-B Details of Compensation Income & Tax Withheld from Present Employer", x=xR, w=wR, sz=5.9)
    p.rect(xR, yr, wR, 12, fill="#efefef", sw=0)
    p.text(xR + 3, yr + 2.4, "A. NON-TAXABLE/EXEMPT COMPENSATION INCOME", 6.6, True)
    p.text(xR + wR - 100, yr + 2.4, "Amount", 6.4, a="c", w=100)
    p.line(xR, yr + 12, xR + wR, yr + 12)
    yr += 12

    def rl(y, no, label, key, sub=None, h=14.5):
        return line_item(p, y, no, label, key, sub=sub, h=h * 1.19, x=xR, w=wR, aw=112, ni=8, shade=False, sz=6.6)

    for no, lab, key, sub, h in (("29", "Basic Salary (including the exempt P250,000 & below) or the Statutory Minimum Wage of the MWE", "b_basic", None, 23),
                                 ("30", "Holiday Pay (MWE)", "b_holiday", None, 15), ("31", "Overtime Pay (MWE)", "b_ot", None, 15), ("32", "Night Shift Differential (MWE)", "b_nsd", None, 15),
                                 ("33", "Hazard Pay (MWE)", "b_hazard", None, 15), ("34", "13th Month Pay and Other Benefits (maximum of P90,000)", "other_nt", None, 23),
                                 ("35", "De Minimis Benefits", "b_deminimis", None, 15), ("36", "SSS, GSIS, PHIC & PAG-IBIG Contributions and Union Dues (Employee share only)", "contrib", None, 23),
                                 ("37", "Salaries and Other Forms of Compensation", "b_other", None, 15), ("38", "Total Non-Taxable/Exempt Compensation Income (Sum of Items 29 to 37)", "total_nt", None, 23)):
        yr = rl(yr, no, lab, key, sub, h)
    p.rect(xR, yr, wR, 12, fill="#efefef", sw=0)
    p.text(xR + 3, yr + 2.4, "B. TAXABLE COMPENSATION INCOME REGULAR", 6.6, True)
    p.line(xR, yr + 12, xR + wR, yr + 12)
    yr += 12
    for no, lab, key, h in (("39", "Basic Salary", "t_basic", 15), ("40", "Representation", "t_repr", 15), ("41", "Transportation", "t_transp", 15), ("42", "Cost of Living Allowance (COLA)", "t_cola", 15),
                            ("43", "Fixed Housing Allowance", "t_housing", 15), ("44", "Others (specify)", "t_other_hdr", 11), ("44A", "", "t_other_a", 14), ("44B", "", "t_other_b", 14)):
        yr = rl(yr, no, lab, key if key != "t_other_hdr" else None, None, h) if key != "t_other_hdr" else _lab_only(p, yr, xR, wR, no, lab, h * 1.19)
    p.rect(xR, yr, wR, 12, fill="#efefef", sw=0)
    p.text(xR + 3, yr + 2.4, "SUPPLEMENTARY", 6.6, True, a="c", w=wR)
    p.line(xR, yr + 12, xR + wR, yr + 12)
    yr += 12
    for no, lab, key, h in (("45", "Commission", "t_commission", 15), ("46", "Profit Sharing", "t_profit", 15), ("47", "Fees Including Director's Fees", "t_fees", 15),
                            ("48", "Taxable 13th Month Benefits", "t_13th", 15), ("49", "Hazard Pay", "t_hazard", 15), ("50", "Overtime Pay", "t_ot", 15), ("51", "Others (specify)", None, 11),
                            ("51A", "", "t_other2_a", 14), ("51B", "", "t_other2_b", 14), ("52", "Total Taxable Compensation Income (Sum of Items 39 to 51B)", "total_taxable", 23)):
        yr = rl(yr, no, lab, key, None, h) if key else _lab_only(p, yr, xR, wR, no, lab, h * 1.19)
    y = max(yl, yr)
    # the certificate's body is grey paper with white boxes
    p.items.insert(0, {"t": "rect", "x": M, "y": round(y0, 2), "w": CW, "h": round(y - y0, 2), "fill": "#d9d9d9", "sw": 0})
    p.line(M, y, M + CW, y)
    p.line(xR, y0, xR, y)
    y = L.declaration(p, y, "I/We declare, under the penalties of perjury that this certificate has been made in good faith, verified by me/us, and to the best of my/our knowledge and belief, is true and correct, pursuant to the provisions of the National Internal Revenue Code, as amended, and the regulations issued under authority thereof. Further, I/we give my/our consent to the processing of my/our information as contemplated under the *Data Privacy Act of 2012 (R.A. No. 10173) for legitimate and lawful purposes.", sz=5.8)
    p.text(M + 8, y + 5, "53", 7, True)
    txtline(p, "signatory", M + 40, y + 6, 250, 11, sz=8, a="c")
    p.line(M + 40, y + 19, M + 290, y + 19, 0.4)
    p.text(M + 40, y + 20, "Present Employer/Authorized Agent Signature over Printed Name", 6.2, a="c", w=250)
    p.text(M + 330, y + 15, "Date Signed", 6.4)
    comb(p, None, M + 380, y + 8, 80, 11, [2, 2, 4], "/", fmt="digits")
    y += 30
    p.text(M + 3, y, "CONFORME:", 6.4, True)
    p.text(M + 8, y + 7, "54", 7, True)
    p.line(M + 40, y + 19, M + 290, y + 19, 0.4)
    p.text(M + 40, y + 20, "Employee Signature over Printed Name", 6.2, a="c", w=250)
    p.text(M + 330, y + 15, "Date Signed", 6.4)
    comb(p, None, M + 380, y + 8, 80, 11, [2, 2, 4], "/", fmt="digits")
    y += 30
    p.line(M, y, M + CW, y)
    p.text(M + 3, y + 3, "CTC/Valid ID No.", 6, a="l")
    p.text(M + 3, y + 10, "of Employee", 6)
    p.rect(M + 66, y + 3, 150, 12)
    p.text(M + 224, y + 3, "Place of", 6)
    p.text(M + 224, y + 10, "Issue", 6)
    p.rect(M + 256, y + 3, 80, 12)
    p.text(M + 344, y + 6, "Date Issued", 6.2)
    comb(p, None, M + 390, y + 3, 84, 12, [2, 2, 4], "/", fmt="digits")
    p.text(M + 482, y + 1, "Amount paid, if CTC", 5.6, a="c", w=90)
    p.rect(M + 494, y + 10, 70, 11)
    y += 25
    p.rect(M, y, CW, 11, fill=GREY, sw=0)
    p.text(M, y + 2, "To be accomplished under substituted filing", 7, a="c", w=CW)
    y += 11
    p.para(M + 4, y + 3, CW / 2 - 12, "I declare, under the penalties of perjury that the information herein stated are reported under BIR Form No. 1604-C which has been filed with the Bureau of Internal Revenue.", 5.8, lh=1.12)
    p.para(M + CW / 2 + 4, y + 3, CW / 2 - 8, "I declare, under the penalties of perjury that I am qualified under substituted filing of Income Tax Return (BIR Form No. 1700), since I received purely compensation income from only one employer in the Philippines for the calendar year; that taxes have been correctly withheld by my employer (tax due equals tax withheld); that the BIR Form No. 1604-C filed by my employer to the BIR shall constitute as my income tax return; and that BIR Form No. 2316 shall serve the same purpose as if BIR Form No. 1700 had been filed pursuant to the provisions of Revenue Regulations (RR) No. 3-2002, as amended.", 5.8, lh=1.12)
    y += 40
    p.text(M + 8, y + 8, "55", 7, True)
    p.line(M + 40, y + 12, M + 280, y + 12, 0.4)
    p.text(M + 4, y + 13, "Present Employer/Authorized Agent Signature over Printed Name", 6, a="c", w=290)
    p.text(M + 4, y + 20, "(Head of Accounting/Human Resource or Authorized Representative)", 6, a="c", w=290)
    p.text(M + 306, y + 8, "56", 7, True)
    p.line(M + 330, y + 12, M + CW - 10, y + 12, 0.4)
    p.text(M + CW / 2 + 4, y + 13, "Employee Signature over Printed Name", 6, a="c", w=CW / 2 - 8)
    y += 32
    L.footnote(p, y, "*NOTE: The BIR Data Privacy is in the BIR website (www.bir.gov.ph)")
    _guard(p, y + 10, "2316")
    L.frame(p, top, y)
    return [p]


def _lab_only(p, y, x, w, no, label, h):
    p.text(x + 2.5, y + (h - 6.6) / 2 - 0.3, no, 6.6, True)
    p.text(x + 2.5 + L.tw(no, 6.6, True) + 4, y + (h - 6.6) / 2 - 0.3, label, 6.6)
    p.line(x, y + h, x + w, y + h)
    return y + h


ON_SHEET = {"1604-C": {"monthly"}, "2307": {"income_payments"}, "1601-EQ": {"by_atc"}}
SHEETS = {"1601-C": sheet_1601c, "1604-C": sheet_1604c, "2316": sheet_2316, "0619-E": sheet_0619e, "1601-EQ": sheet_1601eq, "2307": sheet_2307,
          "2550Q": sheet_2550q, "1702Q": sheet_1702q}


def build_sheet(form: str, view: dict) -> dict:
    """The form's pages as primitives, with the field keys each one fills. Schedules the paper form already shows are marked `on_sheet`."""
    for s in view["schedules"]:
        s["on_sheet"] = s["key"] in ON_SHEET.get(form, ())
    pages = SHEETS[form](view, None)
    return {"w": W, "h": L.H, "pages": [{"label": pg.label, "items": pg.items} for pg in pages]}

