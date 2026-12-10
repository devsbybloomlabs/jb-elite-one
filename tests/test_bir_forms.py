"""P14C: BIR forms in Finance (finance/bir_forms.py): auto-fill math against payroll and the withholding register,
overrides with audit, filed status, exports and access."""

import io
import random
import uuid
import zipfile

import requests

from conftest import BASE
from p1_helpers import h, ok

CO = "JBE-PH"
URL = f"{BASE}/accounting/bir"


def fin():
    return h("finance")


def get_form(form, period, subject=None, who="finance"):
    p = {"company_id": CO, "period": period, **({"subject": subject} if subject else {})}
    return requests.get(f"{URL}/forms/{form}", headers=h(who), params=p)


def items(view):
    return {f["key"]: f for part in view["parts"] for f in part["fields"]}


def val(view, key):
    return items(view)[key]["value"]


def new_year():
    """A far-off year with no withholding entries and no drafts, so earlier runs can't leak into this one. Once every
    year up to 2100 is used by earlier runs on this dev database, one is cleared of test rows and reused (it used to
    loop forever)."""
    years = random.sample(range(2040, 2101), 61)
    for y in years:
        reg = ok(requests.get(f"{URL}/ewt", headers=fin(), params={"company_id": CO, "start": f"{y}-01-01", "end": f"{y}-12-31"}))["items"]
        cat = ok(requests.get(f"{URL}/catalog", headers=fin(), params={"company_id": CO, "year": y}))["items"]
        if not reg and all(r["status"] == "not_started" for r in cat):
            return y
    from test_hr import MONGO  # late: only needed on a crowded dev database
    y = years[0]
    MONGO.bir_ewt.delete_many({"company_id": CO, "date": {"$gte": f"{y}-01-01", "$lte": f"{y}-12-31"}})
    MONGO.bir_forms.delete_many({"company_id": CO, "period": {"$regex": f"^{y}"}})
    return y


def ewt(year, month, payee, income, rate=1.0, **kw):
    return ok(requests.post(f"{URL}/ewt", headers=fin(), json={
        "company_id": CO, "date": f"{year}-{month:02d}-15", "payee_name": payee, "payee_code": kw.pop("code", None), "income_payment_minor": income,
        "rate_pct": rate, **kw}))


# ---- payroll forms ----

def test_1601c_matches_the_hr_report_and_foots():
    hr = ok(requests.get(f"{BASE}/hr/statutory/1601c", headers=fin(), params={"period": "2026-10"}))["summary"]
    v = ok(get_form("1601-C", "2026-10"))
    assert val(v, "total_comp") == hr["total_compensation_minor"]
    assert val(v, "tax_required") == hr["tax_withheld_minor"]
    assert val(v, "contrib") == hr["statutory_contributions_minor"]
    assert val(v, "total_nontaxable") == val(v, "contrib") + val(v, "other_nontaxable") + val(v, "smw") + val(v, "mwe_other") + val(v, "thirteenth") + val(v, "de_minimis")
    assert val(v, "taxable") == max(0, val(v, "total_comp") - val(v, "total_nontaxable"))
    assert val(v, "still_due") == val(v, "tax_remit") - val(v, "total_pay")
    assert val(v, "total_due") == val(v, "still_due") + val(v, "penalties")
    assert v["due_date"] == "2026-11-10" and v["status"] == "not_started" and v["period_label"] == "October 2026"
    assert v["sources"] and v["info"]["deadline"]
    assert all(f["no"] for part in v["parts"] for f in part["fields"])


def test_1604c_ties_to_the_alphalist_and_monthly_returns():
    al = ok(requests.get(f"{BASE}/hr/statutory/alphalist", headers=fin(), params={"year": 2026}))["items"]
    v = ok(get_form("1604-C", "2026"))
    sched = {s["key"]: s for s in v["schedules"]}
    assert val(v, "employees") == len(al) == len(sched["alphalist"]["rows"])
    assert val(v, "total_comp") == sum(r["gross_minor"] for r in al)
    assert val(v, "total_tax") == sum(r["tax_withheld_minor"] for r in al)
    assert val(v, "remitted") == sum(m["tax"] for m in sched["monthly"]["rows"])
    assert val(v, "diff") == val(v, "total_tax") - val(v, "remitted")
    assert sched["alphalist"]["totals"]["tax"] == val(v, "total_tax")
    assert len(sched["monthly"]["rows"]) == 12


def test_2316_matches_the_hr_certificate_figures():
    people = ok(requests.get(f"{URL}/subjects", headers=fin(), params={"company_id": CO, "form": "2316", "period": "2026"}))["items"]
    assert people
    emp = people[0]
    hr = ok(requests.get(f"{BASE}/hr/statutory/2316/{emp['subject']}", headers=fin(), params={"year": 2026}))
    v = ok(get_form("2316", "2026", emp["subject"]))
    assert v["subject_label"] == emp["name"]
    assert val(v, "gross") == hr["gross_minor"] and val(v, "tax_withheld") == hr["tax_withheld_minor"]
    assert val(v, "contrib") == hr["contrib_minor"]
    assert val(v, "taxable") == max(0, val(v, "gross") - val(v, "total_nt"))
    assert get_form("2316", "2026").status_code == 422  # needs an employee


# ---- expanded withholding ----

def test_ewt_forms_from_the_register():
    y = new_year()
    a, b = f"Acme {uuid.uuid4().hex[:6]}", f"Beta {uuid.uuid4().hex[:6]}"
    ca = f"sup-{uuid.uuid4().hex[:6]}"
    ewt(y, 1, a, 100_000_00, 1.0, code=ca, tin="111-222-333-000", atc="WC158")           # 1,000.00
    ewt(y, 2, a, 50_000_00, 2.0, code=ca, tin="111-222-333-000", atc="WC160")             # 1,000.00
    ewt(y, 3, a, 200_000_00, 1.0, code=ca, tin="111-222-333-000", atc="WC158")           # 2,000.00
    ewt(y, 3, b, 10_000_00, 5.0, tax_withheld_minor=51_000, atc="WI010")                   # explicit amount 510.00
    jan = ok(get_form("0619-E", f"{y}-01"))
    assert val(jan, "remittance") == 100_000 and val(jan, "net") == 100_000 and val(jan, "any_tax") == "Yes"
    assert get_form("0619-E", f"{y}-03").status_code == 422  # the quarter's last month goes on the 1601-EQ
    eq = ok(get_form("1601-EQ", f"{y}-Q1"))
    assert val(eq, "withheld") == 100_000 + 100_000 + 200_000 + 51_000
    assert val(eq, "month1") == 100_000 and val(eq, "month2") == 100_000
    assert val(eq, "still_due") == 200_000 + 51_000
    qap = {s["key"]: s for s in eq["schedules"]}["qap"]
    assert len(qap["rows"]) == 3  # Acme WC158 (two months merged), Acme WC160, Beta
    assert qap["totals"]["tax"] == val(eq, "withheld")
    assert any("no TIN" in g["message"] and b in g["message"] for g in eq["gaps"])
    cert = ok(get_form("2307", f"{y}-Q1", ca))
    assert cert["subject_label"] == a
    assert val(cert, "income") == 350_000_00 and val(cert, "tax") == 400_000
    rows = cert["schedules"][0]["rows"]
    assert {r["atc"] for r in rows} == {"WC158", "WC160"}
    assert next(r for r in rows if r["atc"] == "WC158")["m1"] == 100_000_00
    assert get_form("2307", f"{y}-Q1", "nobody").status_code == 404
    subj = ok(requests.get(f"{URL}/subjects", headers=fin(), params={"company_id": CO, "form": "2307", "period": f"{y}-Q1"}))["items"]
    assert {s["name"] for s in subj} == {a, b}


def test_ewt_register_validation_and_access():
    y = new_year()
    bad = requests.post(f"{URL}/ewt", headers=fin(), json={"company_id": CO, "date": f"{y}-01-05", "payee_name": "X", "income_payment_minor": 0, "rate_pct": 1})
    assert bad.status_code == 422
    assert requests.post(f"{URL}/ewt", headers=h("rep.ph"), json={"company_id": CO, "date": f"{y}-01-05", "payee_name": "X", "income_payment_minor": 100, "rate_pct": 1}).status_code == 403
    e = ewt(y, 1, "Gamma", 100_00, 2.0)
    assert e["tax_withheld_minor"] == 200 and e["atc"] == "WC158"
    assert requests.delete(f"{URL}/ewt/{e['id']}", headers=fin()).status_code == 200
    assert requests.delete(f"{URL}/ewt/{e['id']}", headers=fin()).status_code == 404


# ---- VAT and income tax ----

def test_2550q_and_1702q_foot():
    v = ok(get_form("2550Q", "2026-Q4"))
    assert val(v, "total_sales") == sum(val(v, k) for k in ("vatable", "govt", "zero", "exempt"))
    assert val(v, "output") == val(v, "out_private") + val(v, "out_govt")
    assert val(v, "net_vat") == val(v, "output") - val(v, "allowable")
    assert val(v, "still_due") == val(v, "net_vat") - val(v, "credits")
    sales = {s["key"]: s for s in v["schedules"]}["sales"]
    assert sales["totals"]["tax"] == val(v, "output")
    assert v["due_date"] == "2027-01-25"
    q = ok(get_form("1702Q", "2026-Q3"))
    assert val(q, "gross") == val(q, "revenue") - val(q, "cogs")
    assert val(q, "taxable_q") == val(q, "total_gross") - val(q, "deductions")
    assert val(q, "taxable") == max(0, val(q, "taxable_q") + val(q, "taxable_prev"))
    assert val(q, "tax_due") == max(val(q, "rcit"), val(q, "mcit"))
    assert abs(val(q, "rcit") - val(q, "taxable") * 0.25) <= 1
    assert val(q, "still_due") == val(q, "tax_due") - val(q, "credits")
    assert q["due_date"] == "2026-11-29"
    # an empty far-off quarter is all zeros
    z = ok(get_form("2550Q", f"{new_year()}-Q2"))
    assert val(z, "total_sales") == 0 and val(z, "still_due") == 0
    assert get_form("2550Q", "2026-Q5").status_code == 422 and get_form("1601-C", "2026-13").status_code == 422
    assert get_form("9999-X", "2026").status_code == 404


# ---- settings, overrides, filing ----

def test_company_details_fill_the_header_and_clear_gaps():
    before = ok(requests.get(f"{URL}/settings", headers=fin(), params={"company_id": CO}))
    assert before["settings"]["income_tax_rate_pct"] == 25.0
    put = ok(requests.put(f"{URL}/settings", headers=fin(), json={
        "company_id": CO, "tin": "123-456-789", "rdo_code": "044", "address": "1 Test St, Makati", "zip_code": "1200",
        "signatory_name": "Test Signer", "signatory_title": "Finance Manager", "details_confirmed": True}))
    assert put["missing"] == [] and put["placeholder"] is False
    v = ok(get_form("1601-C", "2026-10"))
    assert val(v, "tin") == "123-456-789-00000" and val(v, "rdo") == "044" and val(v, "address") == "1 Test St, Makati"
    assert not any("missing" in g["message"] or "PLACEHOLDERS" in g["message"] for g in v["gaps"])
    assert requests.put(f"{URL}/settings", headers=h("rep.ph"), json={"company_id": CO, "tin": "x"}).status_code == 403
    assert requests.put(f"{URL}/settings", headers=fin(), json={"company_id": CO, "agent_category": "other"}).status_code == 422
    # restore the unconfirmed state so other runs still see the gaps
    ok(requests.put(f"{URL}/settings", headers=fin(), json={"company_id": CO, "details_confirmed": False, "tin": "", "rdo_code": "", "address": "",
                                                             "zip_code": "", "signatory_name": "", "signatory_title": ""}))


def test_overrides_flow_into_totals_and_are_audited():
    y = new_year()
    ewt(y, 1, "Delta", 100_000_00, 1.0)
    period = f"{y}-01"
    base = ok(get_form("0619-E", period))
    assert base["status"] == "not_started" and base["draft_id"] is None
    saved = ok(requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={"company_id": CO, "period": period, "overrides": {"prev": 20_000}}))
    assert saved["status"] == "draft" and saved["draft_id"]
    it = items(saved)
    assert it["prev"]["overridden"] and it["prev"]["computed"] == 0 and it["net"]["value"] == 100_000 - 20_000
    assert it["total_due"]["value"] == 80_000
    # draft survives; recalculate keeps overrides, clearing removes them
    again = ok(requests.post(f"{URL}/forms/0619-E/recalculate", headers=fin(), json={"company_id": CO, "period": period}))
    assert val(again, "net") == 80_000
    assert requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={"company_id": CO, "period": period, "overrides": {"nope": 1}}).status_code == 422
    assert requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={"company_id": CO, "period": period, "overrides": {"prev": "lots"}}).status_code == 422
    assert requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={"company_id": CO, "period": period, "overrides": {"prev": 1.5}}).status_code == 422
    cleared = ok(requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={"company_id": CO, "period": period, "overrides": {"prev": None}}))
    assert val(cleared, "net") == 100_000 and not items(cleared)["prev"]["overridden"]
    ok(requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={"company_id": CO, "period": period, "overrides": {"prev": 5_000}}))
    wiped = ok(requests.post(f"{URL}/forms/0619-E/recalculate", headers=fin(), params={"clear_overrides": "true"}, json={"company_id": CO, "period": period}))
    assert val(wiped, "net") == 100_000
    log = ok(requests.get(f"{BASE}/admin/audit", headers=h("admin"), params={"entity": "bir_form", "entity_id": saved["draft_id"], "limit": 50}))["items"]
    actions = [e["action"] for e in log]
    assert "bir.overrides" in actions and "bir.overrides_cleared" in actions
    ov = next(e for e in log if e["action"] == "bir.overrides")
    assert ov["actor"]["id"] and ov["at"] and ov["meta"]["changed"]
    cat = ok(requests.get(f"{URL}/catalog", headers=fin(), params={"company_id": CO, "year": y}))["items"]
    row = next(r for r in cat if r["form"] == "0619-E" and r["period"] == period)
    assert row["status"] == "draft" and row["draft_id"] == saved["draft_id"]
    other = next(r for r in cat if r["form"] == "0619-E" and r["period"] == f"{y}-02")
    assert other["status"] == "not_started"


def test_filing_freezes_the_figures_and_reopen_unlocks():
    y = new_year()
    ewt(y, 1, "Epsilon", 100_000_00, 1.0)
    period = f"{y}-01"
    body = {"company_id": CO, "period": period}
    assert requests.post(f"{URL}/forms/0619-E/file", headers=fin(), json={**body, "filed_on": "2999-01-01", "reference_no": "R1"}).status_code == 422
    assert requests.post(f"{URL}/forms/0619-E/file", headers=fin(), json={**body, "filed_on": "2026-02-10"}).status_code == 422  # reference required
    assert requests.post(f"{URL}/forms/0619-E/file", headers=h("accountant"), json={**body, "filed_on": "2026-02-10", "reference_no": "R1"}).status_code == 403
    f = ok(requests.post(f"{URL}/forms/0619-E/file", headers=fin(), json={**body, "filed_on": "2026-02-10", "reference_no": "ABC-123"}))
    assert f["status"] == "filed" and f["filing"]["reference_no"] == "ABC-123" and f["filing"]["filed_on"] == "2026-02-10" and f["frozen"]
    assert requests.post(f"{URL}/forms/0619-E/file", headers=fin(), json={**body, "filed_on": "2026-02-10", "reference_no": "X"}).status_code == 409
    assert requests.post(f"{URL}/forms/0619-E/draft", headers=fin(), json={**body, "overrides": {"prev": 1}}).status_code == 409
    assert requests.post(f"{URL}/forms/0619-E/recalculate", headers=fin(), json=body).status_code == 409
    # the register can't change under a filed return
    assert requests.post(f"{URL}/ewt", headers=fin(), json={"company_id": CO, "date": f"{y}-01-20", "payee_name": "Late", "income_payment_minor": 100, "rate_pct": 1}).status_code == 409
    cat = ok(requests.get(f"{URL}/catalog", headers=fin(), params={"company_id": CO, "year": y}))["items"]
    row = next(r for r in cat if r["form"] == "0619-E" and r["period"] == period)
    assert row["status"] == "filed" and row["reference_no"] == "ABC-123" and row["overdue"] is False
    assert requests.post(f"{URL}/forms/0619-E/reopen", headers=fin(), json={**body, "reason": "x"}).status_code == 422
    r = ok(requests.post(f"{URL}/forms/0619-E/reopen", headers=fin(), json={**body, "reason": "Amended return"}))
    assert r["status"] == "draft" and not r["frozen"]
    assert requests.post(f"{URL}/forms/0619-E/reopen", headers=fin(), json={**body, "reason": "again"}).status_code == 409
    # 1702Q: tax paid in earlier quarters comes from filed returns
    q1 = f"{y}-Q1"
    assert ok(get_form("1702Q", f"{y}-Q2"))["status"] == "not_started"
    assert items(ok(get_form("1702Q", q1)))["prior_paid"]["value"] == 0


# ---- exports and access ----

def test_exports_pdf_excel_csv():
    y = new_year()
    ewt(y, 1, "=HYPERLINK(evil)", 100_000_00, 1.0, code="inj", tin="1")
    p = {"company_id": CO, "period": f"{y}-Q1"}
    pdf = requests.get(f"{URL}/forms/1601-EQ/export", headers=fin(), params={**p, "format": "pdf"})
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and "pdf" in pdf.headers["content-type"] and ".pdf" in pdf.headers["content-disposition"]
    xl = requests.get(f"{URL}/forms/1601-EQ/export", headers=fin(), params={**p, "format": "xlsx"})
    assert xl.status_code == 200 and zipfile.is_zipfile(io.BytesIO(xl.content))
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(xl.content))
    assert wb.sheetnames[0] == "BIR 1601-EQ" and any("QAP" in n for n in wb.sheetnames)
    sheet = next(wb[n] for n in wb.sheetnames if "QAP" in n)
    assert any(str(c.value).startswith("'=HYPERLINK") for row in sheet.iter_rows() for c in row)  # formula guard
    csv_form = requests.get(f"{URL}/forms/1601-EQ/export", headers=fin(), params={**p, "format": "csv"})
    assert csv_form.status_code == 200 and "Item no." in csv_form.text and "Total Taxes Withheld" in csv_form.text
    qap = requests.get(f"{URL}/forms/1601-EQ/export", headers=fin(), params={**p, "format": "csv", "schedule": "qap"})
    assert qap.status_code == 200 and "'=HYPERLINK(evil)" in qap.text and "Tax withheld" in qap.text
    assert requests.get(f"{URL}/forms/1601-EQ/export", headers=fin(), params={**p, "format": "csv", "schedule": "nope"}).status_code == 404
    assert requests.get(f"{URL}/forms/1601-EQ/export", headers=fin(), params={**p, "format": "doc"}).status_code == 422
    al = requests.get(f"{URL}/forms/1604-C/export", headers=fin(), params={"company_id": CO, "period": "2026", "format": "csv", "schedule": "alphalist"})
    assert al.status_code == 200 and "Gross compensation" in al.text


def test_catalog_and_access():
    cat = ok(requests.get(f"{URL}/catalog", headers=fin(), params={"company_id": CO, "year": 2026}))
    by = {}
    for r in cat["items"]:
        by.setdefault(r["form"], []).append(r["period"])
    assert len(by["1601-C"]) == 12 and len(by["0619-E"]) == 8 and len(by["1601-EQ"]) == 4 and len(by["2550Q"]) == 4 and len(by["1702Q"]) == 3
    assert by["1604-C"] == ["2026"] and by["2316"] == ["2026"] and len(by["2307"]) == 4
    assert {f["form"] for f in cat["forms"]} == set(by) and all(f["what"] and f["who"] and f["deadline"] for f in cat["forms"])
    jan = next(r for r in cat["items"] if r["form"] == "1601-C" and r["period"] == "2026-01")
    assert jan["due_date"] == "2026-02-10" and jan["status"] in ("not_started", "draft", "filed")
    assert next(r for r in cat["items"] if r["form"] == "1604-C")["due_date"] == "2027-01-31"
    for who in ("rep.ph", "buyer"):
        assert requests.get(f"{URL}/catalog", headers=h(who), params={"company_id": CO}).status_code == 403
        assert get_form("1601-C", "2026-10", who=who).status_code == 403
        assert requests.get(f"{URL}/forms/1601-C/export", headers=h(who), params={"company_id": CO, "period": "2026-10"}).status_code == 403
    # an accountant works on forms but a manager files them
    acc = get_form("1601-C", "2026-10", who="accountant")
    assert acc.status_code == 200
    assert requests.get(f"{URL}/catalog", headers=fin(), params={"company_id": "JBE-XX"}).status_code in (403, 404)
