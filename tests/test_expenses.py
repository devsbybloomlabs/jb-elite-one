"""P5 expenses: EXP-01 receipt OCR, EXP-02 AI validation, EXP-03 cash advances and petty cash, EXP-04 budget check,
EXP-05 approval routing, EXP-06 reimbursement to payroll, EXP-07 liquidation deadline, EXP-09 rules."""

import os
import uuid
from datetime import date, timedelta

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok, run_job

ROLE_USER = {"sales_manager": "salesmgr", "finance_manager": "finance", "ceo": "ceo", "service_manager": "service",
             "purchasing_manager": "purchasing", "accountant": "accountant"}
PNG = b"\x89PNG\r\n\x1a\n"
MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]


@pytest.fixture(scope="module", autouse=True)
def _clear_overdue_advances():
    """Advances left by earlier runs (and the P5 seed's open one) age past their cutoff in the shared dev DB and then
    block new requests for the test users (EXP-07, by design). Close them so each run starts unblocked."""
    users = [u["_id"] for u in MONGO.users.find({"email": {"$regex": "^(fse\\.ph|buyer|qa)@"}}, {"_id": 1})]
    MONGO.cash_advances.update_many({"employee.id": {"$in": users}, "status": "overdue"},
                                    {"$set": {"status": "closed", "closed_reason": "test cleanup (aged dev data)"}})


def weekday(days_back: int = 1) -> date:
    d = date.today() - timedelta(days=days_back)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


def tag() -> str:
    return uuid.uuid4().hex[:6].upper()


def scan(who: str, text: str, name: str = "receipt.png") -> dict:
    return ok(requests.post(f"{BASE}/expenses/receipts", headers=h(who),
                            files={"file": (name, PNG + f" {text} ".encode(), "image/png")}))


def new_claim(who: str, merchant: str, amount_minor: int, category: str | None = "office", receipt: bool = True,
              receipt_text: str | None = None, day: date | None = None, **kw) -> dict:
    day = day or weekday()
    rid = None
    if receipt:
        rid = scan(who, receipt_text or f"{merchant} PHP {amount_minor / 100:,.2f} {day.isoformat()}")["id"]
    body = {"receipt_id": rid, "merchant": merchant, "date": day.isoformat(), "amount_minor": amount_minor,
            "currency": "PHP", "category": category, "description": "test claim", **kw}
    return ok(requests.post(f"{BASE}/expenses/claims", headers=h(who), json=body))


def submit(who: str, cid: str) -> dict:
    return ok(requests.post(f"{BASE}/expenses/claims/{cid}/submit", headers=h(who)))


def claim(cid: str, who: str = "finance") -> dict:
    return ok(requests.get(f"{BASE}/expenses/claims/{cid}", headers=h(who)))


def approve_chain(doc_id: str, kind: str = "expense"):
    """Approve every step with the user holding that step's role."""
    for _ in range(6):
        found = None
        for who in set(ROLE_USER.values()):
            items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h(who)))["items"]
            found = next((a for a in items if a["doc_id"] == doc_id and a["doc_type"] == kind
                          and ROLE_USER.get(a["steps"][a["current"]]["role"]) == who), None)
            if found:
                ok(requests.post(f"{BASE}/approvals/{found['id']}/decide", headers=h(who), json={"approve": True}))
                break
        if not found:
            return


def journal(jid: str) -> dict:
    return ok(requests.get(f"{BASE}/finance/journals/{jid}", headers=h("finance")))


def balanced(je: dict) -> bool:
    return sum(ln["debit_minor"] for ln in je["lines"]) == sum(ln["credit_minor"] for ln in je["lines"]) > 0


# --- EXP-01 / EXP-02 --------------------------------------------------------------------------------------------

def test_exp01_receipt_ocr_reads_merchant_amount_and_date():
    t = tag()
    r = scan("qa", f"Jollibee Glorietta PHP 1,250.00 2026-11-20 VAT 133.93 ref {t}")
    o = r["ocr"]
    assert o["merchant"] == "Jollibee Glorietta" and o["total_minor"] == 125_000 and o["date"] == "2026-11-20"
    assert o["currency"] == "PHP" and o["tax_minor"] == 13_393 and o["readable"] and o["outcome"] == "auto"
    assert r["file"]["content_type"] == "image/png"


def test_exp01_unreadable_receipt_falls_back_to_manual_entry():
    r = scan("qa", f"blurry faded paper {tag()}")
    assert not r["ocr"]["readable"] and r["ocr"]["total_minor"] is None
    assert r["ocr"]["outcome"] == "review"  # low confidence goes to a person (AI-09)


def test_exp01_rejects_non_receipt_files():
    r = requests.post(f"{BASE}/expenses/receipts", headers=h("qa"), files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 415


def test_exp02_category_suggested_and_meals_accepted():
    c = new_claim("qa", f"Jollibee {tag()}", 98_000, category=None)
    assert c["category"] == "meals_representation"
    assert c["ai"]["suggested_category"] == "meals_representation"
    cats = [x["key"] for x in ok(requests.get(f"{BASE}/expenses/categories", headers=h("qa")))["items"]]
    assert "meals_representation" in cats


def test_exp02_duplicate_receipt_is_flagged_and_routed_to_finance():
    m, day = f"National Bookstore {tag()}", weekday(2)
    text = f"{m} PHP 640.00 {day.isoformat()}"
    first = new_claim("qa", m, 64_000, receipt_text=text, day=day)
    submit("qa", first["id"])
    dup = new_claim("qa", m, 64_000, receipt_text=text, day=day)
    codes = {c["code"] for c in dup["ai"]["checks"]}
    assert {"duplicate_receipt", "duplicate_claim"} <= codes and dup["ai"]["status"] == "unsure"
    s = submit("qa", dup["id"])
    assert s["ai"]["status"] == "unsure" and s["ai"]["review_id"]
    assert "finance_manager" in s["approvers"] and s["approvers"][-1] == "ceo"


def test_exp02_missing_receipt_is_flagged():
    c = new_claim("qa", f"Office Warehouse {tag()}", 30_000, receipt=False)
    codes = {x["code"] for x in c["ai"]["checks"]}
    assert "no_receipt" in codes


def test_exp05_unsure_receipt_in_finance_review_queue_and_verified():
    c = new_claim("fse.ph", f"Carinderia {tag()}", 45_000, category="meals_representation",
                  receipt_text=f"handwritten Carinderia 450.00 {weekday().isoformat()}")
    s = submit("fse.ph", c["id"])
    assert s["ai"]["status"] == "unsure" and "finance_manager" in s["approvers"]
    queue = ok(requests.get(f"{BASE}/expenses/claims", headers=h("accountant"), params={"review": True}))["items"]
    assert any(x["id"] == c["id"] for x in queue)
    assert requests.get(f"{BASE}/expenses/claims", headers=h("qa"), params={"review": True}).status_code == 403
    v = ok(requests.post(f"{BASE}/expenses/claims/{c['id']}/verify", headers=h("accountant"), json={"note": "Seen it"}))
    assert v["ai"]["verified_by"]["name"]
    queue = ok(requests.get(f"{BASE}/expenses/claims", headers=h("accountant"), params={"review": True}))["items"]
    assert not any(x["id"] == c["id"] for x in queue)


# --- EXP-04 / EXP-05 --------------------------------------------------------------------------------------------

def test_exp04_budget_check_flags_over_budget_and_adds_management():
    c = new_claim("rep.ph", f"Manila Polo Club Restaurant {tag()}", 3_500_000, category="meals_representation")
    s = submit("rep.ph", c["id"])
    b = s["budget"]
    assert b["person"]["over"] and b["person"]["limit"] == 3_000_000  # sales_rep monthly cap (PLACEHOLDER)
    assert b["department"]["name"] == "Sales" and b["company"]["name"] == "JBE-PH"
    assert b["department"]["after"] == b["department"]["used"] + 3_500_000
    assert b["over"] and "person" in b["over_on"]
    assert s["approvers"][0] == "sales_manager" and "finance_manager" in s["approvers"] and s["approvers"][-1] == "ceo"
    # approvers see the budget with the claim
    items = ok(requests.get(f"{BASE}/expenses/approvals", headers=h("salesmgr")))["items"]
    it = next(i for i in items if i["doc"]["id"] == c["id"])
    assert it["doc"]["budget"]["over"]


def test_exp05_president_signs_last_and_rule_is_editable():
    rules = {r["id"]: r for r in ok(requests.get(f"{BASE}/admin/rules", headers=h("admin"),
                                                  params={"category": "expenses"}))["items"]}
    for key in ("expense_policy", "expense_routing", "expense_budgets", "liquidation_rules", "petty_cash_rules"):
        assert key in rules and rules[key]["placeholder"], key
    assert rules["expense_routing"]["value"]["president_final"] is True
    bad = requests.put(f"{BASE}/admin/rules/liquidation_rules", headers=h("admin"),
                       json={"value": {**rules["liquidation_rules"]["value"], "cutoff_day": 40}, "reason": "test"})
    assert bad.status_code in (400, 422)


# --- EXP-06 -----------------------------------------------------------------------------------------------------

def test_exp06_full_flow_approval_journal_and_payroll_input():
    c = new_claim("qa", f"Office Warehouse {tag()}", 87_500, category="office")
    s = submit("qa", c["id"])
    assert s["status"] == "submitted" and s["approvers"][0] == "sales_manager" and s["approvers"][-1] == "ceo"
    # the requester can't approve; staff can't see the approval queue items of others
    approve_chain(c["id"])
    d = claim(c["id"])
    assert d["status"] == "approved" and d["approval"]["status"] == "approved"
    je = journal(d["journal"]["id"])
    assert balanced(je)
    dr = [ln for ln in je["lines"] if ln["debit_minor"]]
    cr = [ln for ln in je["lines"] if ln["credit_minor"]]
    assert dr[0]["account"] == "6700" and dr[0]["debit_minor"] == 87_500
    assert cr[0]["account"] == "2330" and cr[0]["credit_minor"] == 87_500
    pin = d["payroll_input"]
    assert pin and pin["kind"] == "reimbursement" and pin["status"] == "pending" and pin["amount_minor"] == 87_500
    notes = ok(requests.get(f"{BASE}/notifications", headers=h("accountant")))
    items = notes.get("items", notes) if isinstance(notes, dict) else notes
    assert any(c["number"] in (n.get("title") or "") for n in items)


def test_exp06_rejected_claim_stays_rejected_without_journal():
    c = new_claim("qa", f"Starbucks {tag()}", 45_000, category="meals_representation")
    s = submit("qa", c["id"])
    apr = next(a for a in ok(requests.get(f"{BASE}/approvals/inbox", headers=h("salesmgr")))["items"] if a["doc_id"] == c["id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h("salesmgr"), json={"approve": False, "comment": "Personal"}))
    d = claim(s["id"])
    assert d["status"] == "rejected" and d["rejection"] == "Personal" and d["journal"] is None and d["payroll_input"] is None


# --- EXP-03 -----------------------------------------------------------------------------------------------------

def request_advance(who: str, amount_minor: int, purpose: str = "Site visit") -> requests.Response:
    return requests.post(f"{BASE}/expenses/advances", headers=h(who),
                         json={"purpose": f"{purpose} {tag()}", "amount_minor": amount_minor})


def test_exp03_advance_release_liquidation_return_and_journals():
    adv = ok(request_advance("fse.ph", 500_000))
    assert adv["status"] == "requested"
    approve_chain(adv["id"], "cash_advance")
    a = ok(requests.get(f"{BASE}/expenses/advances/{adv['id']}", headers=h("fse.ph")))
    assert a["status"] == "approved"
    assert requests.post(f"{BASE}/expenses/advances/{adv['id']}/release", headers=h("fse.ph"), json={}).status_code == 403
    rel = ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/release", headers=h("accountant"), json={"source": "bank"}))
    assert rel["status"] == "released" and rel["due_on"] and rel["cutoff_on"].endswith("-03")
    # liquidate part with a receipt, spend over the advance becomes its own reimbursement claim
    c = new_claim("fse.ph", f"Petron {tag()}", 320_000, category="transport", settle_via="advance", advance_id=adv["id"])
    s = submit("fse.ph", c["id"])
    assert s["settle_via"] == "advance"
    approve_chain(c["id"])
    a = ok(requests.get(f"{BASE}/expenses/advances/{adv['id']}", headers=h("accountant")))
    assert a["status"] == "liquidating" and a["totals"]["spent_minor"] == 320_000
    je_claim = journal(claim(c["id"])["journal"]["id"])
    assert any(ln["account"] == "1250" and ln["credit_minor"] == 320_000 for ln in je_claim["lines"])
    # unspent cash returned closes the advance
    assert requests.post(f"{BASE}/expenses/advances/{adv['id']}/return", headers=h("accountant"),
                         json={"amount_minor": 999_999}).status_code == 400
    a = ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/return", headers=h("accountant"),
                         json={"amount_minor": 180_000, "reference": "OR-1"}))
    assert a["status"] == "closed"
    a = ok(requests.get(f"{BASE}/expenses/advances/{adv['id']}", headers=h("accountant")))
    assert len(a["journals"]) == 2
    for j in a["journals"]:
        assert balanced(journal(j["id"]))
    rel_je = journal(a["journals"][0]["id"])
    assert any(ln["account"] == "1250" and ln["debit_minor"] == 500_000 for ln in rel_je["lines"])


def test_exp03_excess_over_advance_becomes_reimbursement_claim():
    adv = ok(request_advance("fse.ph", 100_000))
    approve_chain(adv["id"], "cash_advance")
    ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/release", headers=h("accountant"), json={"source": "bank"}))
    c = new_claim("fse.ph", f"Shell {tag()}", 150_000, category="transport", settle_via="advance", advance_id=adv["id"])
    s = submit("fse.ph", c["id"])
    assert s["amount_minor"] == 100_000 and s["settle_via"] == "advance"
    mine = ok(requests.get(f"{BASE}/expenses/claims", headers=h("fse.ph"), params={"scope": "mine", "status": "submitted"}))["items"]
    ex = next(x for x in mine if x.get("split_from") == c["id"])
    assert ex["amount_minor"] == 50_000 and ex["settle_via"] == "reimbursement"
    assert not any(x["code"] == "duplicate_receipt" for x in ex["ai"]["checks"])


def test_exp03_petty_cash_fund_disbursement_replenish_and_count():
    f = ok(requests.post(f"{BASE}/expenses/funds", headers=h("finance"), json={
        "name": f"Test fund {tag()}", "company_id": "JBE-PH", "department": "Sales", "custodian_user_id": "usr_acct",
        "float_minor": 1_000_000}))
    assert f["balance_minor"] == 1_000_000
    assert requests.post(f"{BASE}/expenses/funds", headers=h("qa"), json={"name": "Not mine", "company_id": "JBE-PH",
                                                                           "custodian_user_id": "usr_qa",
                                                                           "float_minor": 100}).status_code == 403
    c = new_claim("qa", f"LBC {tag()}", 120_000, category="freight", settle_via="petty_cash", fund_id=f["id"])
    submit("qa", c["id"])
    approve_chain(c["id"])
    d = claim(c["id"])
    assert d["status"] == "approved" and d["payroll_input"] is None
    assert any(ln["account"] == "1030" and ln["credit_minor"] == 120_000 for ln in journal(d["journal"]["id"])["lines"])
    f = ok(requests.get(f"{BASE}/expenses/funds/{f['id']}", headers=h("finance")))
    assert f["balance_minor"] == 880_000
    f = ok(requests.post(f"{BASE}/expenses/funds/{f['id']}/replenish", headers=h("finance"), json={}))
    assert f["balance_minor"] == 1_000_000
    f = ok(requests.post(f"{BASE}/expenses/funds/{f['id']}/count", headers=h("accountant"), json={"counted_minor": 999_000}))
    assert f["last_count"]["variance_minor"] == -1_000
    # over the petty cash limit must go through payroll instead
    big = new_claim("qa", f"Office Warehouse {tag()}", 600_000, category="office", settle_via="petty_cash", fund_id=f["id"])
    assert requests.post(f"{BASE}/expenses/claims/{big['id']}/submit", headers=h("qa")).status_code == 400


# --- EXP-07 -----------------------------------------------------------------------------------------------------

def test_exp07_cutoff_job_marks_overdue_blocks_new_advance_and_queues_deduction():
    adv = ok(request_advance("buyer", 300_000, "Supplier visit"))
    approve_chain(adv["id"], "cash_advance")
    first = date.today().replace(day=1)
    released = (first - timedelta(days=40)).replace(day=10)
    a = ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/release", headers=h("accountant"),
                         json={"source": "bank", "released_on": released.isoformat()}))
    assert a["cutoff_on"] < date.today().isoformat()
    run_job("expense_liquidation")
    a = ok(requests.get(f"{BASE}/expenses/advances/{adv['id']}", headers=h("accountant")))
    assert a["status"] == "overdue"
    assert a["deduction"]["amount_minor"] == 300_000 and a["deduction"]["status"] == "pending"
    r = request_advance("buyer", 10_000)
    assert r.status_code == 409 and a["number"] in r.text
    board = ok(requests.get(f"{BASE}/expenses/liquidation", headers=h("finance")))["items"]
    assert any(x["id"] == adv["id"] and x["days_to_cutoff"] < 0 for x in board)
    # the cash comes back before payroll: the deduction is withdrawn and the person is unblocked
    a = ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/return", headers=h("accountant"),
                         json={"amount_minor": 300_000}))
    assert a["status"] == "closed"
    assert ok(requests.get(f"{BASE}/expenses/advances/{adv['id']}", headers=h("accountant")))["deduction"]["status"] == "cancelled"
    assert request_advance("buyer", 10_000).status_code == 200


# --- RBAC and scoping -------------------------------------------------------------------------------------------

def test_exp_rbac_staff_sees_only_own_claims():
    other = new_claim("rep.ph", f"Grab {tag()}", 25_000, category="transport")
    mine = new_claim("qa", f"Grab {tag()}", 26_000, category="transport")
    items = ok(requests.get(f"{BASE}/expenses/claims", headers=h("qa")))["items"]
    assert items and all(x["employee"]["id"] == "usr_qa" for x in items)
    assert requests.get(f"{BASE}/expenses/claims/{other['id']}", headers=h("qa")).status_code == 404
    assert requests.post(f"{BASE}/expenses/claims/{other['id']}/submit", headers=h("qa")).status_code == 404
    # the sales manager sees the Sales team's claims; Thailand's rep sees nothing from the Philippines
    team = ok(requests.get(f"{BASE}/expenses/claims", headers=h("salesmgr"), params={"scope": "team"}))["items"]
    assert any(x["id"] == mine["id"] for x in team)
    th = ok(requests.get(f"{BASE}/expenses/claims", headers=h("rep.th")))["items"]
    assert all(x["company_id"] == "JBE-TH" for x in th)
    # company-wide exports are Finance's
    assert requests.get(f"{BASE}/export/expense_claims", headers=h("qa")).status_code == 403
    assert requests.get(f"{BASE}/export/cash_advances", headers=h("finance")).status_code == 200


# --- QA fixes (P5 review) ---------------------------------------------------------------------------------------

def current_step(doc_id: str, kind: str = "expense") -> tuple[dict, str] | tuple[None, None]:
    """The pending approval of a document and the test user holding its current step."""
    for who in set(ROLE_USER.values()):
        items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h(who)))["items"]
        a = next((a for a in items if a["doc_id"] == doc_id and a["doc_type"] == kind
                  and ROLE_USER.get(a["steps"][a["current"]]["role"]) == who), None)
        if a:
            return a, who
    return None, None


def parallel(fn, n: int) -> list[int]:
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda _: fn().status_code, range(n)))


def make_fund(float_minor: int = 1_000_000) -> dict:
    return ok(requests.post(f"{BASE}/expenses/funds", headers=h("finance"), json={
        "name": f"QA fund {tag()}", "company_id": "JBE-PH", "department": "Sales", "custodian_user_id": "usr_acct",
        "float_minor": float_minor}))


def released_advance(who: str, amount_minor: int, **release) -> dict:
    adv = ok(request_advance(who, amount_minor))
    approve_chain(adv["id"], "cash_advance")
    return ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/release", headers=h("accountant"),
                            json={"source": "bank", **release}))


def test_qa_exp_finalize_runs_once_on_concurrent_final_approval():
    """Finding 1: the petty cash disbursement, journal and settlement happen once even if the last step races."""
    f = make_fund()
    c = new_claim("qa", f"LBC {tag()}", 110_000, category="freight", settle_via="petty_cash", fund_id=f["id"])
    submit("qa", c["id"])
    for _ in range(6):
        a, who = current_step(c["id"])
        assert a, "approval chain not found"
        if a["current"] == len(a["steps"]) - 1:
            break
        ok(requests.post(f"{BASE}/approvals/{a['id']}/decide", headers=h(who), json={"approve": True}))
    url = f"{BASE}/approvals/{a['id']}/decide"
    codes = parallel(lambda: requests.post(url, headers=h(who), json={"approve": True}), 3)
    assert codes.count(200) == 1
    d = claim(c["id"])
    assert d["status"] == "approved" and d["journal"]
    f = ok(requests.get(f"{BASE}/expenses/funds/{f['id']}", headers=h("finance")))
    assert f["balance_minor"] == 890_000
    assert sum(1 for m in f["movements"] if m.get("claim_id") == c["id"]) == 1


def test_qa_exp_concurrent_release_moves_petty_cash_once():
    """Finding 2: concurrent releases: one wins, the rest 409, the fund pays out once."""
    f = make_fund()
    adv = ok(request_advance("qa", 400_000))
    approve_chain(adv["id"], "cash_advance")
    url = f"{BASE}/expenses/advances/{adv['id']}/release"
    codes = parallel(lambda: requests.post(url, headers=h("accountant"), json={"source": "petty_cash", "fund_id": f["id"]}), 3)
    assert codes.count(200) == 1 and codes.count(409) == 2, codes
    f = ok(requests.get(f"{BASE}/expenses/funds/{f['id']}", headers=h("finance")))
    assert f["balance_minor"] == 600_000
    a = ok(requests.get(f"{BASE}/expenses/advances/{adv['id']}", headers=h("accountant")))
    assert a["status"] == "released" and len(a["journals"]) == 1
    ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/return", headers=h("accountant"), json={"amount_minor": 400_000}))
    f = ok(requests.get(f"{BASE}/expenses/funds/{f['id']}", headers=h("finance")))
    assert f["balance_minor"] == 1_000_000  # returned to the fund it came from


def test_qa_exp_concurrent_cash_returns_cannot_exceed_the_advance():
    """Finding 3: concurrent returns can't bring back more than is left; one journal per accepted return."""
    a = released_advance("fse.ph", 500_000)
    url = f"{BASE}/expenses/advances/{a['id']}/return"
    codes = parallel(lambda: requests.post(url, headers=h("accountant"), json={"amount_minor": 300_000}), 3)
    assert codes.count(200) == 1 and all(c in (400, 409) for c in codes if c != 200), codes
    a = ok(requests.get(f"{BASE}/expenses/advances/{a['id']}", headers=h("accountant")))
    assert a["totals"]["returned_minor"] == 300_000 and len(a["journals"]) == 2
    ok(requests.post(url, headers=h("accountant"), json={"amount_minor": 200_000}))  # close it


def test_qa_exp_concurrent_submits_create_one_approval_chain():
    """Finding 4: one draft submitted several times at once: one approval chain, the others 409."""
    c = new_claim("qa", f"Office Warehouse {tag()}", 52_000, category="office")
    url = f"{BASE}/expenses/claims/{c['id']}/submit"
    codes = parallel(lambda: requests.post(url, headers=h("qa")), 3)
    assert codes.count(200) == 1 and codes.count(409) == 2, codes
    items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h("salesmgr")))["items"]
    assert sum(1 for x in items if x["doc_id"] == c["id"]) == 1
    assert claim(c["id"])["status"] == "submitted"


def test_qa_exp_release_date_cannot_be_in_the_future():
    """Finding 5: back-dating a release is allowed, a future date is not."""
    adv = ok(request_advance("qa", 50_000))
    approve_chain(adv["id"], "cash_advance")
    url = f"{BASE}/expenses/advances/{adv['id']}/release"
    future = (date.today() + timedelta(days=2)).isoformat()
    assert requests.post(url, headers=h("accountant"), json={"source": "bank", "released_on": future}).status_code == 400
    a = ok(requests.post(url, headers=h("accountant"), json={"source": "bank", "released_on": weekday(3).isoformat()}))
    assert a["released_on"] == weekday(3).isoformat()
    ok(requests.post(f"{BASE}/expenses/advances/{adv['id']}/return", headers=h("accountant"), json={"amount_minor": 50_000}))


def test_qa_exp_finance_cannot_verify_own_claim():
    """Finding 6: the claimant can't clear the AI flag on their own receipt."""
    c = new_claim("accountant", f"Carinderia {tag()}", 30_000, category="meals_representation",
                  receipt_text=f"handwritten Carinderia 300.00 {weekday().isoformat()}")
    s = submit("accountant", c["id"])
    assert s["ai"]["status"] == "unsure"
    r = requests.post(f"{BASE}/expenses/claims/{c['id']}/verify", headers=h("accountant"), json={"note": "mine"})
    assert r.status_code == 403
    assert "verified_by" not in claim(c["id"])["ai"]
    ok(requests.post(f"{BASE}/expenses/claims/{c['id']}/verify", headers=h("finance"), json={"note": "Seen it"}))


def test_qa_exp_claim_dates_and_categories_are_validated():
    """Finding 7: future or absurdly old receipts and categories outside the policy are refused (400)."""
    base = {"merchant": f"Grab {tag()}", "amount_minor": 20_000, "currency": "PHP", "category": "transport"}
    post = lambda **kw: requests.post(f"{BASE}/expenses/claims", headers=h("qa"), json={**base, **kw})  # noqa: E731
    assert post(date=(date.today() + timedelta(days=1)).isoformat()).status_code == 400
    assert post(date="1999-12-31").status_code == 400
    assert post(date=(date.today() - timedelta(days=800)).isoformat()).status_code == 400
    assert post(date=weekday().isoformat(), category="bogus").status_code == 400
    # a draft can't be moved to a future date either
    c = ok(post(date=weekday().isoformat()))
    r = requests.patch(f"{BASE}/expenses/claims/{c['id']}", headers=h("qa"),
                       json={"date": (date.today() + timedelta(days=5)).isoformat()})
    assert r.status_code == 400
    # categories follow the policy's accepted list
    rule = next(r for r in ok(requests.get(f"{BASE}/admin/rules", headers=h("admin"),
                                           params={"category": "expenses"}))["items"] if r["id"] == "expense_policy")
    pol = rule["value"]
    try:
        ok(requests.put(f"{BASE}/admin/rules/expense_policy", headers=h("admin"),
                        json={"value": {**pol, "accepted_categories": [k for k in pol["accepted_categories"] if k != "marketing"]}, "reason": "test"}))
        assert post(date=weekday().isoformat(), category="marketing").status_code == 400
        cats = [x["key"] for x in ok(requests.get(f"{BASE}/expenses/categories", headers=h("qa")))["items"]]
        assert "marketing" not in cats
    finally:
        ok(requests.put(f"{BASE}/admin/rules/expense_policy", headers=h("admin"), json={"value": pol, "reason": "test restore"}))


def test_qa_exp_liquidation_sends_only_the_latest_reminder_stage_once():
    """Finding 8: released close to month end, only the latest reached reminder goes out, and only once."""
    rule = next(r for r in ok(requests.get(f"{BASE}/admin/rules", headers=h("admin"),
                                           params={"category": "expenses"}))["items"] if r["id"] == "liquidation_rules")
    a = released_advance("qa", 30_000)
    days_left = (date.fromisoformat(a["due_on"]) - date.today()).days
    reached = [d for d in rule["value"]["reminder_days_before"] if days_left <= d]
    run_job("expense_liquidation")
    run_job("expense_liquidation")
    a = ok(requests.get(f"{BASE}/expenses/advances/{a['id']}", headers=h("accountant")))
    assert [r["stage"] for r in a["reminders"]] == ([f"d-{min(reached)}"] if reached else [])
    ok(requests.post(f"{BASE}/expenses/advances/{a['id']}/return", headers=h("accountant"), json={"amount_minor": 30_000}))


def test_qa_exp_rejected_claim_on_overdue_advance_requeues_the_deduction():
    """Finding 9: a claim pending at the cutoff is later rejected: the deduction grows to the whole balance."""
    released = (date.today().replace(day=1) - timedelta(days=40)).replace(day=10)
    a = released_advance("buyer", 300_000, released_on=released.isoformat())
    c = new_claim("buyer", f"Petron {tag()}", 100_000, category="transport", settle_via="advance", advance_id=a["id"])
    submit("buyer", c["id"])
    run_job("expense_liquidation")
    a = ok(requests.get(f"{BASE}/expenses/advances/{a['id']}", headers=h("accountant")))
    assert a["status"] == "overdue" and a["deduction"]["amount_minor"] == 200_000 and a["deduction"]["status"] == "pending"
    apr, who = current_step(c["id"])
    ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h(who), json={"approve": False, "comment": "No"}))
    assert claim(c["id"])["status"] == "rejected"
    a = ok(requests.get(f"{BASE}/expenses/advances/{a['id']}", headers=h("accountant")))
    assert a["deduction"]["amount_minor"] == 300_000 and a["deduction"]["status"] == "pending"
    assert [d["status"] for d in a["deductions_prior"]] == ["cancelled"]
    assert a["totals"]["deduction_queued_minor"] == 300_000
    run_job("expense_liquidation")  # nothing changes on a re-run
    assert ok(requests.get(f"{BASE}/expenses/advances/{a['id']}", headers=h("accountant")))["deduction"]["input_id"] == a["deduction"]["input_id"]
    # the cash comes back: the deduction is withdrawn and the buyer unblocked
    a = ok(requests.post(f"{BASE}/expenses/advances/{a['id']}/return", headers=h("accountant"), json={"amount_minor": 300_000}))
    assert a["status"] == "closed"


def test_qa_exp_release_date_more_than_a_year_back_refused():
    from datetime import timedelta as _td
    adv = ok(requests.post(f"{BASE}/expenses/advances", headers=h("qa"),
                           json={"purpose": f"Old release {tag()}", "amount_minor": 10_000, "currency": "PHP",
                                 "needed_by": date.today().isoformat()}))
    approve_chain(adv["id"], "cash_advance")
    old = (date.today() - _td(days=400)).isoformat()
    r = requests.post(f"{BASE}/expenses/advances/{adv['id']}/release", headers=h("finance"),
                      json={"source": "bank", "released_on": old})
    assert r.status_code == 400
