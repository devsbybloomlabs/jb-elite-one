"""Regressions for the Dec 2026 codebase audit: races and scope leaks found by reading the code.

Race cases run the two competing calls in-process with asyncio.gather against the dev DB."""
import asyncio
import uuid

import pytest

from conftest import BASE  # noqa: F401  (also puts backend/ on sys.path)


def uniq(p="t"):
    return f"{p}-{uuid.uuid4().hex[:8]}"


# ---------- INV-03: a reservation is released or consumed once, even when two callers race ----------

def _stock_fixture(run, qty=5, reserved=5, expired=False):
    from datetime import timedelta
    from app.core.db import db
    from app.core.ids import now
    sku, loc, ref = uniq("SKU"), uniq("LOC"), uniq("QT")
    run(db.inventory_items.insert_one({"_id": uniq("itm"), "sku": sku, "location": loc, "company_id": "JBE-PH",
                                       "qty_on_hand": qty, "qty_reserved": reserved}))
    rid = uniq("rsv")
    run(db.stock_reservations.insert_one({
        "_id": rid, "sku": sku, "location": loc, "company_id": "JBE-PH", "qty": reserved, "ref_type": "quotation",
        "ref_id": ref, "status": "active", "created_at": now(),
        "expires_at": now() - timedelta(days=1) if expired else None}))
    return sku, loc, ref, rid


def _item(run, sku):
    from app.core.db import db
    return run(db.inventory_items.find_one({"sku": sku}))


def test_inv03_parallel_release_returns_units_once(run):
    from app.modules.inventory import stock
    sku, _, ref, _ = _stock_fixture(run)

    async def both():
        return await asyncio.gather(stock.release(ref, by=None), stock.release(ref, by=None, reason="expired"))
    a, b = run(both())
    assert a + b == 5
    assert _item(run, sku)["qty_reserved"] == 0


def test_inv03_release_racing_consume_never_goes_negative(run):
    from app.modules.inventory import stock
    for qty in (5, 3, 5, 2, 5, 4, 5, 1):  # several interleavings, including a partial shipment
        sku, _, ref, _ = _stock_fixture(run)

        async def both():
            return await asyncio.gather(stock.release(ref, by=None),
                                        stock.consume(ref, sku, qty, by=None, ref_type="shipment", ship_ref=uniq("shp")))
        released, issued = run(both())
        assert released + issued == 5, (qty, released, issued)
        assert _item(run, sku)["qty_reserved"] == 0
        assert _item(run, sku)["qty_on_hand"] == 5 - issued


def test_inv03_expiry_releases_only_expired_rows(run):
    from app.core.db import db
    from app.core.ids import now
    from app.modules.inventory import stock
    sku, loc, ref, _ = _stock_fixture(run, qty=10, reserved=5, expired=True)
    held = uniq("rsv")  # a sibling for the same quotation and SKU that is held with no expiry
    run(db.stock_reservations.insert_one({"_id": held, "sku": sku, "location": loc, "company_id": "JBE-PH", "qty": 3,
                                          "ref_type": "quotation", "ref_id": ref, "status": "active",
                                          "created_at": now(), "expires_at": None}))
    run(db.inventory_items.update_one({"sku": sku}, {"$inc": {"qty_reserved": 3}}))
    run(stock.expire_reservations())
    assert run(db.stock_reservations.find_one({"_id": held}))["status"] == "active"
    assert _item(run, sku)["qty_reserved"] == 3


# ---------- PLT: a job never runs twice at once, even when "run now" hits the same process ----------

def test_plt_job_lock_is_not_reentrant(run):
    from app.core import jobs
    name = uniq("job")
    started = []

    async def slow():
        started.append(1)
        await asyncio.sleep(0.3)
        return {"ok": True}
    jobs.register(name, slow, description="test", ttl=60, hour=3)
    try:
        async def both():
            return await asyncio.gather(jobs.run_job(name), jobs.run_job(name, triggered_by="admin"))
        a, b = run(both())
        assert len(started) == 1
        assert sorted([a["status"], b["status"]]) == ["ok", "skipped"]
        assert run(jobs.run_job(name))["status"] == "ok", "the lock is released after the run"
    finally:
        jobs.JOBS.pop(name, None)


# ---------- PLT-04: an explicit company_id can't widen a user's company scope ----------

@pytest.mark.parametrize("who,path", [
    ("salesmgr", "/kpi/commissions/runs"),
    ("rep.ph", "/field/map"),
    ("rep.ph", "/expenses/funds/options"),
])
def test_plt04_company_param_cannot_escape_scope(who, path):
    import requests
    from p1_helpers import h
    r = requests.get(f"{BASE}{path}", headers=h(who), params={"company_id": "JBE-TH"})
    assert r.status_code == 403, (path, r.status_code, r.text[:200])


# ---------- EXP-01: editing a draft can't undo a submit that landed during the (slow) AI check ----------

def test_exp01_patch_does_not_overwrite_a_claim_submitted_meanwhile(run, monkeypatch):
    from app.core.db import db
    from app.core.ids import now
    from app.modules.expenses import claims
    cid = uniq("exp")
    user = {"_id": "usr_qa", "name": "QA", "company_ids": ["*"], "roles": ["admin"]}
    run(db.expense_claims.insert_one({
        "_id": cid, "status": "draft", "company_id": "JBE-PH", "employee": {"id": "usr_qa", "name": "QA"},
        "merchant": "Test", "date": "2026-11-02", "original": {"amount_minor": 100_00, "currency": "PHP"},
        "currency": "PHP", "amount_minor": 100_00, "settle_via": "reimbursement", "category": "office",
        "updated_at": now()}))

    async def _ok(*a, **k):
        return None

    async def slow_assess(c, **k):  # a submit lands while the AI looks at the edit
        await db.expense_claims.update_one({"_id": cid}, {"$set": {"status": "submitted"}})
        return {}
    monkeypatch.setattr(claims, "_own_draft", lambda cid_, user_: db.expense_claims.find_one({"_id": cid_}))
    monkeypatch.setattr(claims, "_amounts", lambda c: _dict({}))
    monkeypatch.setattr(claims, "_check_settlement", _ok)
    monkeypatch.setattr(claims, "assess", slow_assess)
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        run(claims.patch_claim(cid, claims.ClaimPatch(merchant="Edited"), user))
    assert e.value.status_code == 409
    assert run(db.expense_claims.find_one({"_id": cid}))["status"] == "submitted"


async def _dict(d):
    return d


# ---------- FIN-04: one receipt can't be reconciled against two bank lines at once ----------

def test_fin04_parallel_matches_take_a_receipt_once(run):
    from fastapi import HTTPException
    from app.core.db import db
    from app.modules.finance import bank
    rid = uniq("rcp")
    run(db.receipts.insert_one({"_id": rid, "company_id": "JBE-PH", "invoice_number": "INV-TEST", "reconciled": False}))
    acct = {"company_id": "JBE-PH"}

    async def both():
        return await asyncio.gather(*(bank._apply_match({"_id": uniq("bl")}, acct, "receipt", rid, by={"id": "t"})
                                      for _ in range(2)), return_exceptions=True)
    try:
        res = run(both())
        assert sum(isinstance(r, dict) for r in res) == 1
        assert sum(isinstance(r, HTTPException) and r.status_code == 409 for r in res) == 1
    finally:  # a bare row with no date or amount; left behind it broke the Receipts list
        run(db.receipts.delete_one({"_id": rid}))


# ---------- KPI-03: a recompute never rewrites a run that left draft meanwhile ----------

def test_kpi03_recompute_of_a_run_submitted_meanwhile_is_refused(run):
    from fastapi import HTTPException
    from app.core.db import db
    from app.modules.kpi import commissions
    rid = uniq("cmr")
    doc = {"_id": rid, "company_id": "JBE-ZZ", "period": "2026-01", "status": "submitted", "currency": "PHP",
           "lines": [{"frozen": True}], "total_minor": 123}
    run(db.commission_runs.insert_one(doc))
    try:
        with pytest.raises(HTTPException) as e:
            run(commissions.compute({**doc, "status": "draft"}))  # what the nightly job read before the submit
        assert e.value.status_code == 409
        assert run(db.commission_runs.find_one({"_id": rid}))["total_minor"] == 123
    finally:  # a stray run would skew the CEO commission counts
        run(db.commission_runs.delete_one({"_id": rid}))


# ---------- MKT-03: converted leads get distinct customer codes, even in parallel ----------

def test_mkt03_parallel_customer_inserts_get_distinct_codes(run):
    from app.core.db import db
    from app.modules.sales import customers
    by = {"_id": "usr_admin", "name": "Admin", "type": "user"}

    async def many():
        return await asyncio.gather(*(customers.insert_customer(
            {"_id": uniq("cus"), "name": f"Audit Parallel {i}", "company_id": "JBE-PH", "active": True}, by)
            for i in range(4)))
    docs = run(many())
    try:
        assert len({d["code"] for d in docs}) == 4
    finally:
        run(db.customers.delete_many({"_id": {"$in": [d["_id"] for d in docs]}}))
