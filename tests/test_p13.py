"""P13 unified spec: SquadZip polish, location and geofences, Manager.io books depth, Sprout statutory, privacy."""

import uuid

import requests

from conftest import BASE, reauth
from p1_helpers import h, ok
from test_hr import new_person

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def tag() -> str:
    return uuid.uuid4().hex[:8]


def ack(headers) -> str:
    return requests.get(f"{BASE}/hr/me/privacy", headers=headers).json()["version"]


def story(who, **data):
    return requests.post(f"{BASE}/activity/stories", headers=h(who), data=data)


# ---- P13a SquadZip polish ----

def test_reactions_toggle_and_show_mine():
    p = ok(story("rep.ph", body=f"React {tag()}"))
    r = ok(requests.post(f"{BASE}/activity/posts/{p['id']}/reactions", headers=h("salesmgr"), json={"type": "like"}))
    assert r["on"] and r["reactions"]["like"] == 1
    feed = ok(requests.get(f"{BASE}/activity/feed", headers=h("salesmgr"), params={"actor": p["actor"]["id"], "limit": 5}))["items"]
    mine = next(i for i in feed if i["id"] == p["id"])
    assert mine["my_reactions"] == ["like"] and mine["reactions"]["like"] == 1
    r = ok(requests.post(f"{BASE}/activity/posts/{p['id']}/reactions", headers=h("salesmgr"), json={"type": "like"}))
    assert not r["on"] and not r["reactions"].get("like")


def test_quicktag_comment_and_unknown_refused():
    p = ok(story("rep.ph", body=f"Quick {tag()}"))
    c = ok(requests.post(f"{BASE}/activity/posts/{p['id']}/comments", headers=h("salesmgr"), json={"quicktag": "Follow up"}))
    assert c["quicktag"] == "Follow up"
    assert requests.post(f"{BASE}/activity/posts/{p['id']}/comments", headers=h("salesmgr"), json={"quicktag": "Nope"}).status_code == 422
    assert requests.post(f"{BASE}/activity/posts/{p['id']}/comments", headers=h("salesmgr"), json={}).status_code == 422


def test_required_remarks_on_daily_report():
    r = story("rep.ph", template_key="daily_activity", answers='{"classification": ["Key_account"]}')
    assert r.status_code == 422 and "What happened today" in r.text
    ok(story("rep.ph", template_key="daily_activity", answers='{"remarks": "Two visits"}'))


def test_feed_people_vs_system_filter():
    ppl = ok(requests.get(f"{BASE}/activity/feed", headers=h("rep.ph"), params={"group": "people", "limit": 30}))["items"]
    sys_ = ok(requests.get(f"{BASE}/activity/feed", headers=h("rep.ph"), params={"group": "system", "limit": 30}))["items"]
    assert all(i["kind"] in ("story", "visit_report", "expense") for i in ppl)
    assert all(i["kind"] not in ("story", "visit_report", "expense") for i in sys_)


def test_sync_batch_is_idempotent_per_item():
    u1, u2 = uuid.uuid4().hex, uuid.uuid4().hex
    word = f"Batch_{tag()}"
    body = {"items": [{"client_uuid": u1, "kind": "story", "data": {"body": f"Offline #{word}"}},
                      {"client_uuid": u2, "kind": "story", "data": {"body": "  "}}]}
    r = ok(requests.post(f"{BASE}/sync/batch", headers=h("rep.ph"), json=body))
    assert [i["status"] for i in r["items"]] == ["sent", "failed"]
    again = ok(requests.post(f"{BASE}/sync/batch", headers=h("rep.ph"), json=body))
    assert again["items"][0]["status"] == "duplicate" and again["items"][0]["server_id"] == r["items"][0]["server_id"]
    feed = ok(requests.get(f"{BASE}/activity/feed", headers=h("rep.ph"), params={"tag": f"activity:{word.lower()}"}))["items"]
    assert len(feed) == 1


def test_queue_backup_round_trip_is_private():
    dev = f"dev-{tag()}"
    ok(requests.post(f"{BASE}/sync/backup", headers=h("rep.ph"), json={"device_id": dev, "items": [{"kind": "story", "body": "x"}]}))
    got = ok(requests.get(f"{BASE}/sync/backup", headers=h("rep.ph"), params={"device_id": dev}))
    assert got["count"] == 1 and got["items"][0]["body"] == "x"
    assert ok(requests.get(f"{BASE}/sync/backup", headers=h("salesmgr"), params={"device_id": dev}))["items"] == []


# ---- P13b location and geofences ----

def _fence(**kw):
    body = {"name": f"Office {tag()}", "type": "office", "company_id": "JBE-PH", "lat": 14.5547, "lng": 121.0244,
            "radius_m": 200, "roles": ["sales_rep"], **kw}
    return ok(requests.post(f"{BASE}/geofences", headers=h("finance"), json=body))


def test_geofence_clock_in_inside_outside_and_flags():
    f = _fence()
    try:
        _, me = new_person(roles=("sales_rep",))
        far = {"action": "in", "lat": "14.6500", "lng": "121.1000", "accuracy_m": "12", "privacy_ack": ack(me)}
        files = {"photo": ("s.png", PNG, "image/png")}
        r = requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), data=far, files=files)
        assert r.status_code == 422 and "reason" in r.text.lower()
        att = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), data={**far, "reason": "At a customer"}, files=files))
        assert att["inside_fence"] is False and "outside_fence" in att["clock_in_flags"] and att["clock_in_status"] == "flagged"
        _, me2 = new_person(roles=("sales_rep",))
        att2 = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me2), files=files, data={
            "action": "in", "privacy_ack": ack(me2), "lat": "14.5548", "lng": "121.0245", "accuracy_m": "9", "permission": "full", "source": "gps",
            "approx_lat": "14.556", "approx_lng": "121.02", "approx_accuracy_m": "800"}))
        assert att2["inside_fence"] is True and att2["geofence"]["id"] == f["id"] and att2["clock_in_status"] == "ok"
        g = att2["clock_in_geo"]
        assert g["exact"] and g["approx"]["accuracy_m"] == 800 and g["permission"] == "full" and g["source"] == "gps"
    finally:
        requests.delete(f"{BASE}/geofences/{f['id']}", headers=h("finance"))


def test_mocked_and_approximate_only_are_flagged():
    _, me = new_person(roles=("sales_rep",))
    att = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files={"photo": ("s.png", PNG, "image/png")}, data={
        "action": "in", "privacy_ack": ack(me), "approx_lat": "14.55", "approx_lng": "121.02", "approx_accuracy_m": "1500", "permission": "coarse", "reason": "Test clock-in",
        "mocked": "true"}))
    assert {"mocked_location", "approximate_only", "low_accuracy"} <= set(att["clock_in_flags"])


def test_geofence_validation_and_check():
    assert requests.post(f"{BASE}/geofences", headers=h("finance"), json={"name": "Bad", "company_id": "JBE-PH"}).status_code == 422
    f = _fence(roles=[])
    try:
        r = ok(requests.post(f"{BASE}/geofences/check", headers=h("rep.ph"), json={"lat": 14.5547, "lng": 121.0244}))
        assert r["inside"] is True
    finally:
        requests.delete(f"{BASE}/geofences/{f['id']}", headers=h("finance"))


# ---- P13e privacy ----

def test_privacy_notice_needed_before_first_photo_clock_in():
    _, me = new_person(roles=("sales_rep",))
    files = {"photo": ("s.png", PNG, "image/png")}
    r = requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files=files, data={"action": "in", "lat": "14.55", "lng": "121.02", "reason": "Test clock-in"})
    assert r.status_code == 428 and r.json()["detail"]["code"] == "privacy_notice"
    n = ok(requests.get(f"{BASE}/hr/me/privacy", headers=me))
    assert not n["accepted"] and "Data Privacy Act" in n["text"]
    assert requests.post(f"{BASE}/hr/me/privacy/accept", headers=me, json={"version": "old"}).status_code == 409
    ok(requests.post(f"{BASE}/hr/me/privacy/accept", headers=me, json={"version": n["version"]}))
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files=files, data={"action": "in", "lat": "14.55", "lng": "121.02", "reason": "Test clock-in"}))


def test_retention_job_runs():
    from p1_helpers import run_job
    r = run_job("attendance_photo_retention")
    assert "photos_deleted" in str(r)


# ---- P13c Manager.io depth ----

def _open_invoice():
    import os
    from pymongo import MongoClient
    m = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
    return m.invoices.find_one({"company_id": "JBE-PH", "currency": "PHP", "balance_minor": {"$gt": 200000}, "status": {"$nin": ["draft", "void"]}})


def test_credit_note_reverses_revenue_and_lowers_balance():
    inv = _open_invoice()
    if not inv:
        return
    before = ok(requests.get(f"{BASE}/finance/invoices/{inv['_id']}", headers=h("finance")))
    cn = ok(requests.post(f"{BASE}/finance/invoices/{inv['_id']}/credit-notes", headers=h("finance"),
                          json={"amount_minor": 11200, "reason": "Damaged item returned"}))
    assert cn["number"].startswith("CN-") and cn["net_minor"] + cn["tax_minor"] == 11200
    after = ok(requests.get(f"{BASE}/finance/invoices/{inv['_id']}", headers=h("finance")))
    bal = lambda d: (d.get("invoice") or d).get("balance_minor")
    assert bal(after) == bal(before) - 11200
    je = ok(requests.get(f"{BASE}/finance/journals/{cn['entry_id']}", headers=h("finance")))
    assert sum(ln["debit_minor"] for ln in je["lines"]) == sum(ln["credit_minor"] for ln in je["lines"])
    assert requests.post(f"{BASE}/finance/invoices/{inv['_id']}/credit-notes", headers=h("finance"),
                         json={"amount_minor": 10 ** 12, "reason": "too much"}).status_code == 422


def test_fixed_asset_depreciation_runs_once_and_disposal_posts():
    a = ok(requests.post(f"{BASE}/finance/fixed-assets", headers=h("finance"), json={
        "company_id": "JBE-PH", "name": f"Demo handler {tag()}", "cost_minor": 1_200_000, "salvage_minor": 0, "life_months": 12,
        "acquired_on": "2020-01-15"}))
    assert a["monthly_minor"] == 100_000 and a["number"].startswith("FA-")
    period = f"20{20 + int(tag()[:2], 16) % 5}-{1 + int(tag()[2:4], 16) % 12:02d}"  # an unlikely-used past month
    r = requests.post(f"{BASE}/finance/depreciation-runs", headers=h("finance"), json={"company_id": "JBE-PH", "period": period})
    if r.status_code == 200:
        assert r.json()["total_minor"] >= 100_000
        assert requests.post(f"{BASE}/finance/depreciation-runs", headers=h("finance"), json={"company_id": "JBE-PH", "period": period}).status_code == 409
    d = ok(requests.post(f"{BASE}/finance/fixed-assets/{a['id']}/dispose", headers=h("finance"),
                         json={"on": "2026-12-01", "proceeds_minor": 50_000, "reason": "Sold as scrap"}))
    assert d["status"] == "disposed" and d["disposal_entry_id"]
    assert requests.post(f"{BASE}/finance/fixed-assets/{a['id']}/dispose", headers=h("finance"),
                         json={"on": "2026-12-01", "proceeds_minor": 0, "reason": "again"}).status_code == 409


def test_lock_date_refuses_manual_entries_before_it():
    co = "JBE-SG"
    ok(requests.put(f"{BASE}/finance/lock-date", headers=h("finance"), json={"company_id": co, "lock_date": "2021-12-31", "reason": "Closed FY2021"}))
    try:
        assert ok(requests.get(f"{BASE}/finance/lock-date", headers=h("finance"), params={"company_id": co}))["lock_date"] == "2021-12-31"
        r = requests.post(f"{BASE}/finance/fixed-assets", headers=h("finance"), json={
            "company_id": co, "name": "Old laptop", "cost_minor": 100_000, "life_months": 24, "acquired_on": "2021-06-01",
            "post_acquisition": True})
        assert r.status_code == 409 and "locked" in r.text
    finally:
        ok(requests.put(f"{BASE}/finance/lock-date", headers=h("finance"), json={"company_id": co, "lock_date": None, "reason": "test cleanup"}))


def test_custom_fields_define_set_and_validate():
    key = f"plant_{tag()}"
    f = ok(requests.post(f"{BASE}/custom-fields", headers=h("admin"), json={
        "entity": "customer", "key": key, "label": "Plant size", "type": "multi", "options": ["Small", "Large"], "print": True}))
    try:
        ok(requests.put(f"{BASE}/custom-fields/values/customer/CUS-0004", headers=h("salesmgr"), json={"values": {key: "Large"}}))
        assert requests.put(f"{BASE}/custom-fields/values/customer/CUS-0004", headers=h("salesmgr"),
                            json={"values": {key: "Huge"}}).status_code == 422
        assert requests.put(f"{BASE}/custom-fields/values/customer/CUS-0004", headers=h("finance"),
                            json={"values": {key: "Small"}}).status_code in (403, 404)
    finally:
        requests.delete(f"{BASE}/custom-fields/{f['id']}", headers=h("admin"))


def test_batch_create_customers_dry_run_commit_undo():
    t = tag()
    text = f"name\tindustry\tpayment_terms_days\nBatch Co {t} A\tSemiconductors\t45\nBatch Co {t} B\tAutomotive\t30\nX\t\t\n"
    dry = ok(requests.post(f"{BASE}/batch/customer", headers=h("salesmgr"), json={"text": text, "dry_run": True}))
    assert dry["valid"] == 2 and dry["invalid"] == 1
    done = ok(requests.post(f"{BASE}/batch/customer", headers=h("salesmgr"), json={"text": text, "dry_run": False}))
    assert done["created"] == 2
    found = ok(requests.get(f"{BASE}/customers", headers=h("salesmgr"), params={"q": f"Batch Co {t}"}))["items"]
    assert len(found) == 2
    u = ok(requests.post(f"{BASE}/batch/{done['batch_id']}/undo", headers=h("salesmgr")))
    assert u["removed"] == 2
    assert requests.post(f"{BASE}/batch/{done['batch_id']}/undo", headers=h("salesmgr")).status_code == 409


# ---- P13d Sprout statutory ----

def test_statutory_tables_and_monthly_outputs():
    t = ok(requests.get(f"{BASE}/hr/statutory/tables", headers=h("finance"), params={"on": "2026-06-01"}))
    assert t["current"]["effective"] == "2026-01-01" and t["current"]["sss"]["er_pct"] == 10.0
    for form in ("sss", "philhealth", "pagibig"):
        r = ok(requests.get(f"{BASE}/hr/statutory/remittance", headers=h("finance"), params={"form": form, "period": "2026-10"}))
        assert all(x["total_minor"] == x["ee_minor"] + x["er_minor"] for x in r["items"])
        csvr = requests.get(f"{BASE}/hr/statutory/remittance", headers=h("finance"), params={"form": form, "period": "2026-10", "format": "csv"})
        assert csvr.status_code == 200 and "Employee share" in csvr.text
    s = ok(requests.get(f"{BASE}/hr/statutory/1601c", headers=h("finance"), params={"period": "2026-10"}))["summary"]
    assert s["tax_withheld_minor"] >= 0 and s["taxable_compensation_minor"] <= s["total_compensation_minor"]
    assert requests.get(f"{BASE}/hr/statutory/1601c", headers=h("finance"), params={"period": "bad"}).status_code == 422


def test_year_end_alphalist_2316_and_13th_month():
    al = ok(requests.get(f"{BASE}/hr/statutory/alphalist", headers=h("finance"), params={"year": 2026}))
    if al["items"]:
        row = al["items"][0]
        f2316 = ok(requests.get(f"{BASE}/hr/statutory/2316/{row['employee_id']}", headers=h("finance"), params={"year": 2026}))
        assert f2316["tax_withheld_minor"] == row["tax_withheld_minor"]
    m13 = ok(requests.get(f"{BASE}/hr/statutory/13th-month", headers=h("finance"), params={"year": 2026}))
    assert all(r["thirteenth_exempt_minor"] + r["thirteenth_taxable_minor"] == r["thirteenth_month_minor"] for r in m13["items"])
    assert requests.get(f"{BASE}/hr/statutory/alphalist", headers=h("rep.ph"), params={"year": 2026}).status_code == 403
