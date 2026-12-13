"""P5 expenses seed (synthetic, deterministic, mock AI): claims in every state across companies, an open and an
overdue cash advance, and a petty cash fund with disbursements. Approved claims are dated last month and queue
payroll inputs for last month, so the HR payroll seed (which runs after this) pays them."""

import hashlib
from datetime import date, timedelta

from app.core import approvals, files
from app.core.dates import local_today
from app.core.ids import new_id, now
from app.modules.expenses import advances as adv_mod
from app.modules.expenses import claims as claims_mod
from app.modules.expenses.ai import read_receipt

PNG = b"\x89PNG\r\n\x1a\n"


def _weekday(d: date) -> date:
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


async def _user(db, uid: str) -> dict:
    return await db.users.find_one({"_id": uid})


async def _receipt(db, user: dict, company_id: str, name: str, text: str) -> str:
    data = PNG + f" {text} ".encode()
    meta = {"module": "expenses", "entity": "expense_receipt", "entity_id": None, "kind": "receipt",
            "company_id": company_id, "content_type": "image/png",
            "uploaded_by": {"id": user["_id"], "name": user["name"]}, "uploaded_at": now()}
    rid = new_id("rcp")
    meta["entity_id"] = rid
    fid = await files.bucket.upload_from_stream(name, data, metadata=meta)
    ref = {"id": str(fid), "name": name, "kind": "receipt", "size": len(data), "content_type": "image/png",
           "uploaded_at": meta["uploaded_at"], "uploaded_by": meta["uploaded_by"]}
    ocr = await read_receipt(data, name, "image/png", company_id=company_id, ref=rid)
    await db.expense_receipts.insert_one({"_id": rid, "company_id": company_id, "file": ref,
                                          "hash": hashlib.sha256(data).hexdigest(), "ocr": ocr,
                                          "uploaded_by": {"id": user["_id"], "name": user["name"]}, "claim_id": None,
                                          "created_at": now(), "seed": "p5"})
    return rid


async def _claim(db, uid: str, company_id: str, merchant: str, day: date, amount: int, currency: str, category: str,
                 desc: str, receipt_text: str | None = None, **kw) -> dict:
    user = await _user(db, uid)
    rid = None
    if receipt_text is not None:
        rid = await _receipt(db, user, company_id, f"{merchant.lower().replace(' ', '-')}-{day.isoformat()}.png",
                             receipt_text)
    body = claims_mod.ClaimIn(company_id=company_id, receipt_id=rid, merchant=merchant, date=day, amount_minor=amount,
                              currency=currency, category=category, description=desc, **kw)
    return await claims_mod.create_claim(body, user, seed="p5")


async def _submit(db, c: dict) -> dict:
    return await claims_mod.submit_claim(c, await _user(db, c["employee"]["id"]))


async def _approve_as_of(db, c: dict, on: date):
    """Mark the claim's approval approved (seed history) and settle it as of `on`."""
    apr = await db.approvals.find_one({"_id": c["approval_id"]})
    signer = {}
    for s in apr["steps"]:
        u = await db.users.find_one({"role_ids": s["role"], "_id": {"$ne": c["employee"]["id"]}}, {"name": 1})
        signer = {"id": u["_id"], "name": u["name"]} if u else {"id": "seed", "name": "Seed"}
        s.update(status="approved", decided_by=signer, decided_at=now())
    await db.approvals.update_one({"_id": apr["_id"]}, {"$set": {"steps": apr["steps"], "status": "approved",
                                                                 "current": len(apr["steps"]) - 1}})
    await claims_mod.finalize(c, on=on.isoformat(), period=on.isoformat()[:7], by=signer)


async def _decide_all(db, apr_id: str):
    apr = await db.approvals.find_one({"_id": apr_id})
    while apr["status"] == "pending":
        role = apr["steps"][apr["current"]]["role"]
        # decide() only accepts approvers whose companies cover the approval (P24), so pick one in scope
        scope = {"company_ids": {"$in": ["*", apr["company_id"]]}} if apr.get("company_id") else {}
        u = (await db.users.find_one({"role_ids": role, "_id": {"$ne": apr["requester"]["id"]}, **scope})
             or await db.users.find_one({"_id": "usr_admin"}))
        apr = await approvals.decide(apr_id, u, True)


async def seed(db):
    if await db.expense_claims.find_one({"seed": "p5"}, {"_id": 1}):
        return
    today = local_today()
    first = today.replace(day=1)
    lm_end = first - timedelta(days=1)
    lm = lambda d: _weekday(lm_end.replace(day=d))  # noqa: E731
    tm = lambda d: _weekday(min(first.replace(day=d), today))  # noqa: E731
    fin = await _user(db, "usr_fin")

    # petty cash fund (PH head office), opened last month
    fund = await adv_mod.create_fund(adv_mod.FundIn(name="Makati head office", company_id="JBE-PH", department="Finance",
                                                    custodian_user_id="usr_acct", float_minor=2_000_000),
                                     fin, on=lm(2).isoformat())
    await db.petty_cash_funds.update_one({"_id": fund["_id"]}, {"$set": {"seed": "p5"}})

    # approved last month: journals posted, reimbursements queued for last month's payroll
    approved = [
        ("usr_rep_ph", "JBE-PH", "Jollibee Ayala", lm(6), 186_000, "PHP", "meals_representation",
         "Lunch with Amkor purchasing team", "Jollibee Ayala PHP 1,860.00 {d} VAT 199.29"),
        ("usr_fse_ph", "JBE-PH", "Petron Calamba", lm(9), 320_000, "PHP", "transport",
         "Fuel for Laguna service visits", "Petron Calamba PHP 3,200.00 {d}"),
        ("usr_rep_th", "JBE-TH", "BTS Skytrain", lm(13), 120_000, "THB", "transport",
         "Customer visits in Bangkok", "BTS Skytrain THB 1,200.00 {d}"),
        ("usr_rep_ph", "JBE-PH", "Cebu Pacific", lm(16), 845_000, "PHP", "travel",
         "Flight to Cebu for Lexmark demo", "Cebu Pacific PHP 8,450.00 {d}"),
    ]
    for uid, co, m, d, amt, cur, cat, desc, txt in approved:
        c = await _claim(db, uid, co, m, d, amt, cur, cat, desc, txt.format(d=d.isoformat()))
        c = await _submit(db, c)
        await _approve_as_of(db, c, lm_end - timedelta(days=3))

    # petty cash disbursements (approved), one last month and one this month
    for m, d, amt, cat, desc in (("National Bookstore", lm(20), 85_000, "office", "Printer paper and folders"),
                                 ("LBC Express", tm(10), 124_000, "freight", "Courier of signed contracts")):
        c = await _claim(db, "usr_qa", "JBE-PH", m, d, amt, "PHP", cat, desc,
                         f"{m} PHP {amt / 100:,.2f} {d.isoformat()}", settle_via="petty_cash", fund_id=fund["_id"])
        c = await _submit(db, c)
        await _approve_as_of(db, c, d)

    # draft and submitted (waiting on the sales manager)
    await _claim(db, "usr_qa", "JBE-PH", "Grab", tm(12), 38_500, "PHP", "transport", "Ride to Amkor Muntinlupa",
                 f"Grab PHP 385.00 {tm(12).isoformat()}")
    c = await _claim(db, "usr_qa", "JBE-PH", "Jollibee Makati", tm(17), 125_000, "PHP", "meals_representation",
                     "Client lunch, Lexmark engineers", f"Jollibee Makati PHP 1,250.00 {tm(17).isoformat()}")
    await _submit(db, c)
    c = await _claim(db, "usr_rep_sg", "JBE-SG", "Grab", tm(18), 4_680, "SGD", "transport",
                     "Taxi to Micron Woodlands", f"Grab SGD 46.80 {tm(18).isoformat()}")
    await _submit(db, c)

    # unsure receipt: handwritten, so the AI routes it to Finance (finance_manager added to the chain)
    c = await _claim(db, "usr_fse_ph", "JBE-PH", "Kusina ni Aling Nena", tm(19), 380_000, "PHP",
                     "meals_representation", "Team dinner after the Calamba installation",
                     f"handwritten receipt Kusina ni Aling Nena 3,800.00 {tm(19).isoformat()}")
    await _submit(db, c)

    # over budget: the Sales department's monthly representation budget is exceeded
    c = await _claim(db, "usr_rep_ph", "JBE-PH", "Manila Polo Club Restaurant", tm(20), 6_200_000, "PHP",
                     "meals_representation", "Year-end dinner with Amkor and Lexmark management",
                     f"Manila Polo Club Restaurant PHP 62,000.00 {tm(20).isoformat()}")
    await _submit(db, c)

    # rejected
    c = await _claim(db, "usr_qa", "JBE-PH", "Starbucks", tm(5), 48_000, "PHP", "meals_representation",
                     "Coffee", f"Starbucks PHP 480.00 {tm(5).isoformat()}")
    c = await _submit(db, c)
    mgr = await _user(db, "usr_salesmgr")
    await approvals.decide(c["approval_id"], mgr, False, "Personal coffee is not representation; see the expense policy")

    # open advance (service engineer, PH): released this month, one liquidation claim submitted
    fse = await _user(db, "usr_fse_ph")
    adv = await adv_mod.request_advance(adv_mod.AdvanceIn(company_id="JBE-PH", purpose="Davao installation trip: fuel, "
                                                          "tolls and meals", amount_minor=1_500_000,
                                                          needed_on=tm(3)), fse)
    await _decide_all(db, adv["approval_id"])
    adv = await db.cash_advances.find_one({"_id": adv["_id"]})
    await adv_mod.release(adv, adv_mod.ReleaseIn(source="bank", released_on=tm(3)), fin)
    c = await _claim(db, "usr_fse_ph", "JBE-PH", "Shell Davao", tm(6), 620_000, "PHP", "transport",
                     "Fuel and tolls, Davao trip", f"Shell Davao PHP 6,200.00 {tm(6).isoformat()}",
                     settle_via="advance", advance_id=adv["_id"])
    await _submit(db, c)

    # overdue advance (TH): released two months ago, partly liquidated, past the hard cutoff
    rep_th = await _user(db, "usr_rep_th")
    rel = _weekday((lm_end.replace(day=1) - timedelta(days=1)).replace(day=14))
    adv = await adv_mod.request_advance(adv_mod.AdvanceIn(company_id="JBE-TH", purpose="Trade show booth costs, "
                                                          "Bangkok", amount_minor=1_000_000, needed_on=rel), rep_th)
    await _decide_all(db, adv["approval_id"])
    adv = await db.cash_advances.find_one({"_id": adv["_id"]})
    await adv_mod.release(adv, adv_mod.ReleaseIn(source="bank", released_on=rel), fin)
    c = await _claim(db, "usr_rep_th", "JBE-TH", "BITEC Expo", rel + timedelta(days=3), 420_000, "THB", "marketing",
                     "Booth materials", f"BITEC Expo THB 4,200.00 {(rel + timedelta(days=3)).isoformat()}",
                     settle_via="advance", advance_id=adv["_id"])
    c = await _submit(db, c)
    await _approve_as_of(db, c, rel + timedelta(days=5))
    await adv_mod.sweep(today)  # marks it overdue and queues the deduction for this month's payroll
    await db.cash_advances.update_many({"employee.id": {"$in": ["usr_fse_ph", "usr_rep_th"]}, "seed": {"$exists": False},
                                        "purpose": {"$regex": "^(Davao installation|Trade show booth)"}},
                                       {"$set": {"seed": "p5"}})
