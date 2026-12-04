"""P7 machine AI (MAI-01..06, INT-08) and courier tracking (INT-07). Each test makes its own synthetic machine
(installed_equipment row with a TST- serial) or shipment so nothing depends on seed counts."""

import os
import uuid
from datetime import date, datetime, time, timedelta, timezone

import pytest
import requests
from pymongo import MongoClient

from conftest import BASE
from p1_helpers import h, ok, run_job
from app.integrations.machines import parse, synth, UnsupportedModel

MONGO = MongoClient(os.environ.get("MONGO_URL", "mongodb://localhost:27017"))[os.environ.get("DB_NAME", "jb_elite")]
S = "/service/machines"
TODAY = date.today()


def mgr():
    return h("service")


def ph_customer() -> dict:
    return MONGO.customers.find_one({"company_id": "JBE-PH", "code": {"$regex": "^CUS-"}}, sort=[("code", 1)])


def new_machine(model: str = "TH-5800", **extra) -> dict:
    cust = ph_customer()
    serial = f"TST-{uuid.uuid4().hex[:8].upper()}"
    MONGO.installed_equipment.insert_one({"_id": f"eqp_{uuid.uuid4().hex[:16]}", "serial_no": serial,
                                          "customer_code": cust["code"], "company_id": cust["company_id"],
                                          "model": f"Test handler {model}", "install_date": "2024-01-10",
                                          "site": "Test line", "created_at": datetime.now(timezone.utc), "test": True,
                                          **extra})
    return {"serial_no": serial, "customer": cust, "model": model}


def upload(serial: str, data: bytes, name: str = "export.csv", source: str = "usb", who=None):
    return requests.post(f"{BASE}{S}/{serial}/data", headers=who or mgr(),
                         files={"file": (name, data, "text/csv")}, data={"source": source})


def csv(model: str, profile: str = "healthy", days: int = 30, seed: str = "t") -> bytes:
    return synth.csv_for(model, datetime.now(timezone.utc) - timedelta(days=days), days=days, profile=profile, seed=seed)


def ticket(m: dict, subject: str = "Vacuum alarm on pick head") -> dict:
    return ok(requests.post(f"{BASE}/service/tickets", headers=mgr(), json={
        "customer_code": m["customer"]["code"], "serial_no": m["serial_no"], "subject": subject,
        "description": "E-114 every shift", "priority": "normal", "source": "staff"}))


# ---------- MAI-01 / INT-08 parsers and upload ----------

def test_int08_parser_per_model_reads_each_layout():
    start = datetime(2026, 11, 1, tzinfo=timezone.utc)
    for model in ("TH-5800", "TH-3200", "TH-9100"):
        rows = parse(f"Test handler {model}", "x.csv", synth.csv_for(model, start, days=2, seed="p"))
        assert len(rows) == 12
        r = rows[0]
        assert r["at"] == start and r["units"] > 0 and r["jams"] >= 1 and isinstance(r["alarms"], list)
    try:
        parse("Test handler ZX-1", "x.csv", b"a,b\n1,2\n")
        raise AssertionError("expected UnsupportedModel")
    except UnsupportedModel as e:
        assert "TH-3200" in str(e) and "TH-9100" in str(e)


def test_mai01_upload_stores_file_and_logs_and_dedupes():
    m = new_machine("TH-3200")
    data = csv("TH-3200", days=5)
    up = ok(upload(m["serial_no"], data, source="interface"))
    assert up["rows"] == 30 and up["new_rows"] == 30 and up["parser"] == "TH-3200" and up["source"] == "interface"
    assert up["file"]["id"] and MONGO["files.files"].find_one({"metadata.entity_id": up["id"]})
    assert MONGO.machine_logs.count_documents({"serial_no": m["serial_no"]}) == 30
    again = ok(upload(m["serial_no"], data))
    assert again["rows"] == 30 and again["new_rows"] == 0
    d = ok(requests.get(f"{BASE}{S}/{m['serial_no']}", headers=mgr()))
    assert d["machine"]["serial_no"] == m["serial_no"] and d["parser_supported"] is True
    assert {u["id"] for u in d["uploads"]} >= {up["id"], again["id"]}
    assert d["latest"]["ppj"] and d["health"]["has_data"] is True


def test_int08_unknown_model_and_bad_file_are_422():
    m = new_machine("ZX-1")
    r = upload(m["serial_no"], csv("TH-5800", days=1))
    assert r.status_code == 422
    assert all(x in r.json()["detail"] for x in ("TH-3200", "TH-5800", "TH-9100"))
    m2 = new_machine("TH-5800")
    r = upload(m2["serial_no"], b"when,count\n2026-11-01,3\n")
    assert r.status_code == 422 and "timestamp" in r.json()["detail"]
    r = upload(m2["serial_no"], b"timestamp,units,uph,jams,alarm_codes,temp_c\nyesterday,1,1,1,,\n")
    assert r.status_code == 422 and "Line 2" in r.json()["detail"]
    r = requests.post(f"{BASE}{S}/{m2['serial_no']}/data", headers=mgr(),
                      files={"file": ("photo.png", b"\x89PNG\r\n\x1a\n", "image/png")})
    assert r.status_code == 415


def test_mai01_rbac_and_scope():
    m = new_machine("TH-5800")
    assert requests.get(f"{BASE}{S}", headers=h("rep.ph")).status_code == 403
    assert upload(m["serial_no"], csv("TH-5800", days=1), who=h("rep.ph")).status_code == 403
    th = MONGO.customers.find_one({"company_id": "JBE-TH", "code": {"$regex": "^CUS-"}})
    serial = f"TST-{uuid.uuid4().hex[:8].upper()}"
    MONGO.installed_equipment.insert_one({"_id": f"eqp_{uuid.uuid4().hex[:16]}", "serial_no": serial,
                                          "customer_code": th["code"], "company_id": "JBE-TH",
                                          "model": "Test handler TH-5800", "install_date": "2024-01-10", "test": True})
    assert requests.get(f"{BASE}{S}/{serial}", headers=h("fse.ph")).status_code == 404  # PH engineer, TH machine
    assert requests.get(f"{BASE}{S}/{m['serial_no']}", headers=h("fse.ph")).status_code == 200


# ---------- MAI-02 analysis ----------

def test_mai02_ppj_trend_jam_rate_alarms_and_recurring_failures():
    m = new_machine("TH-9100")
    ok(upload(m["serial_no"], csv("TH-9100", "deteriorating", seed=m["serial_no"])))
    a = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/analysis?days=30", headers=mgr()))
    assert a["has_data"] and len(a["daily"]) >= 29 and a["daily"][0]["ppj"] > a["daily"][-1]["ppj"]
    assert a["ppj_drop_pct"] >= 25 and a["deteriorating"] is True
    assert a["jam_rate_per_10k"] > 0
    assert any(x["code"] == "E-620" for x in a["top_alarms"])
    m2 = new_machine("TH-5800")
    ok(upload(m2["serial_no"], csv("TH-5800", "recurring", seed=m2["serial_no"])))
    ticket(m2)
    ticket(m2, "Vacuum alarm again")
    a2 = ok(requests.get(f"{BASE}{S}/{m2['serial_no']}/analysis", headers=mgr()))
    rec = {x["code"]: x for x in a2["recurring"]}
    assert "E-114" in rec and rec["E-114"]["count"] >= 3 and rec["E-114"]["part"] == "SPR-VAC-PAD"
    assert len(a2["repeat_tickets"]) >= 2
    assert a2["deteriorating"] is False


# ---------- MAI-03 / MAI-06 diagnosis ----------

def test_mai03_mai06_diagnosis_remote_fix_with_sources_on_ticket():
    m = new_machine("TH-5800")
    ok(upload(m["serial_no"], csv("TH-5800", "recurring", seed=m["serial_no"])))
    t = ticket(m)
    d = ok(requests.post(f"{BASE}{S}/{m['serial_no']}/diagnosis", headers=mgr(), json={"ticket_id": t["id"]}))
    assert any("vacuum" in c["cause"].lower() and "E-114" in c["evidence"] for c in d["root_causes"])
    assert d["remote_fix_steps"] and d["onsite_needed"] is False and d["visit_avoidable"] is True
    assert d["outcome"] == "auto" and d["confidence"] >= 0.8
    kinds = {(s["type"], s["id"]) for s in d["sources"]}
    assert ("machine", m["serial_no"]) in kinds and ("ticket", t["id"]) in kinds
    assert all(s["link"].startswith("/service/") for s in d["sources"])
    saved = MONGO.tickets.find_one({"_id": t["id"]})
    assert saved["ai"]["machine_diagnosis"]["id"] == d["id"]
    detail = ok(requests.get(f"{BASE}{S}/{m['serial_no']}", headers=mgr()))
    assert detail["last_diagnosis"]["id"] == d["id"]
    # a ticket for another machine is refused
    other = new_machine("TH-5800")
    t2 = ticket(other)
    r = requests.post(f"{BASE}{S}/{m['serial_no']}/diagnosis", headers=mgr(), json={"ticket_id": t2["id"]})
    assert r.status_code == 400


def test_mai03_deterioration_needs_site_visit():
    m = new_machine("TH-9100")
    ok(upload(m["serial_no"], csv("TH-9100", "deteriorating", seed=m["serial_no"])))
    d = ok(requests.post(f"{BASE}{S}/{m['serial_no']}/diagnosis", headers=mgr(), json={}))
    assert d["deterioration"] and "PPJ fell" in d["deterioration"][0]
    assert d["onsite_needed"] is True


# ---------- MAI-04 parts lifecycle ----------

def _replacements(serial: str, company: str, sku: str, days_back: list[int]):
    for i, back in enumerate(days_back):
        end = datetime.combine(TODAY - timedelta(days=back), time(10), tzinfo=timezone.utc)
        MONGO.service_reports.insert_one({"_id": f"rpt_{uuid.uuid4().hex[:16]}", "work_order_id": f"wo_tst_{uuid.uuid4().hex}",
                                          "serial_no": serial, "company_id": company, "repair_end": end,
                                          "created_at": end, "parts_used": [{"sku": sku, "qty": 1}],
                                          "digest_date": end.date().isoformat(), "test": True})


def test_mai04_prediction_rule_then_blended_with_history():
    m = new_machine("TH-5800")
    p = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/prediction", headers=mgr()))
    pad = next(x for x in p["parts"] if x["sku"] == "SPR-VAC-PAD")
    assert pad["method"] == "rule" and pad["basis"] == "install" and pad["expected_life_days"] == pad["rule_life_days"]
    _replacements(m["serial_no"], m["customer"]["company_id"], "SPR-VAC-PAD", [200, 140, 80, 20])
    p = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/prediction", headers=mgr()))
    pad = next(x for x in p["parts"] if x["sku"] == "SPR-VAC-PAD")
    assert pad["method"] == "blended" and pad["replacements"] == 4 and pad["observed_life_days"] == 60
    assert pad["observed_life_days"] < pad["expected_life_days"] < pad["rule_life_days"]
    assert pad["last_replaced"] == (TODAY - timedelta(days=20)).isoformat()
    assert pad["predicted_due"] == (TODAY - timedelta(days=20) + timedelta(days=pad["expected_life_days"])).isoformat()
    # two replacements are not enough history yet
    _replacements(m["serial_no"], m["customer"]["company_id"], "SPR-SUCTION", [100, 10])
    p = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/prediction", headers=mgr()))
    assert next(x for x in p["parts"] if x["sku"] == "SPR-SUCTION")["method"] == "rule"


# ---------- MAI-05 recommendations ----------

def test_mai05_recommendations_cover_spares_pm_corrective_contract_upgrade():
    m = new_machine("TH-5800", replacement_date=(TODAY + timedelta(days=90)).isoformat(),
                    upgrade_note="Vision upgrade candidate")
    ok(upload(m["serial_no"], csv("TH-5800", "recurring", seed=m["serial_no"])))
    r = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/recommendations", headers=mgr()))
    assert any(s["sku"] == "SPR-VAC-PAD" and "E-114" in s["reason"] for s in r["spares"])
    assert r["pm"] and r["pm"][0]["title"].startswith("Set up a preventive maintenance")
    assert any("vacuum pads" in c["title"].lower() for c in r["corrective"])
    assert len(r["contract"]) <= 1 and all(c["link"] == "/service/pm" for c in r["contract"])
    assert any(u["title"] == "Propose a replacement handler" for u in r["upgrade"])
    assert any(u["title"] == "Vision upgrade candidate" for u in r["upgrade"])


def test_mai06_fleet_list_risk_filter_and_search():
    m = new_machine("TH-9100")
    ok(upload(m["serial_no"], csv("TH-9100", "deteriorating", seed=m["serial_no"])))
    f = ok(requests.get(f"{BASE}{S}?q={m['serial_no']}", headers=mgr()))
    row = next(i for i in f["items"] if i["serial_no"] == m["serial_no"])
    assert row["risk"] == "high" and "PPJ down" in row["reason"] and row["customer_name"]
    assert f["summary"]["machines"] >= 1 and f["supported_models"] == ["TH-3200", "TH-5800", "TH-9100"]
    hi = ok(requests.get(f"{BASE}{S}?risk=high&limit=500", headers=mgr()))
    assert all(i["risk"] == "high" for i in hi["items"])
    fresh = new_machine("TH-3200")  # no data yet: found by search, risk unknown
    f2 = ok(requests.get(f"{BASE}{S}?q={fresh['serial_no']}", headers=mgr()))
    assert f2["items"][0]["risk"] == "unknown" and f2["items"][0]["has_data"] is False


# ---------- INT-07 courier tracking ----------

@pytest.fixture(scope="module", autouse=True)
def _drop_fake_orders():
    """The courier tests insert bare orders and shipments; remove them so they never leak into other modules' lists
    (the Teams agent tests pick a customer's open order and cannot parse SO-TST numbers)."""
    yield
    MONGO.ai_reviews.delete_many({"context.kind": "carrier_email", "context.shipment_id": {"$regex": "^shp_tst_"}})
    MONGO.shipments.delete_many({"_id": {"$regex": "^shp_tst_"}, "test": True})
    MONGO.sales_orders.delete_many({"_id": {"$regex": "^so_tst_"}, "test": True})


def new_shipment(tracking: str, dispatched_days_ago: int = 0, carrier: str = "LBC Express") -> dict:
    cust = ph_customer()
    so_id, sh_id = f"so_tst_{uuid.uuid4().hex[:12]}", f"shp_tst_{uuid.uuid4().hex[:12]}"
    disp = (TODAY - timedelta(days=dispatched_days_ago)).isoformat()
    MONGO.sales_orders.insert_one({"_id": so_id, "number": f"SO-TST-{so_id[-6:]}", "company_id": cust["company_id"],
                                   "customer_code": cust["code"], "customer_name": cust["name"], "status": "partially_shipped",
                                   "lines": [{"sku": "SPR-VAC-PAD", "qty": 2, "shipped_qty": 1}], "events": [],
                                   "currency": "PHP", "total_minor": 100, "committed_date": TODAY.isoformat(),
                                   "created_at": datetime.now(timezone.utc), "test": True})
    MONGO.shipments.insert_one({"_id": sh_id, "number": f"SHP-TST-{sh_id[-6:]}", "so_id": so_id,
                                "so_number": f"SO-TST-{so_id[-6:]}", "company_id": cust["company_id"],
                                "customer_name": cust["name"], "carrier": carrier, "mode": "courier",
                                "tracking_no": tracking, "lines": [{"sku": "SPR-VAC-PAD", "qty": 1}],
                                "committed_date": (TODAY + timedelta(days=2)).isoformat(), "dispatched_date": disp,
                                "delivered_date": None, "status": "in_transit", "status_history": [], "documents": [],
                                "pod": None, "delayed": False, "created_at": datetime.now(timezone.utc), "test": True})
    return {"id": sh_id, "so_id": so_id, "tracking": tracking}


def test_int07_refresh_in_transit_sets_events_and_eta():
    s = new_shipment(f"LBCT{uuid.uuid4().hex[:6].upper()}", 0)
    t = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh", headers=h("logistics")))
    assert t["status"] == "in_transit" and t["events"] and t["eta"] and t["refreshed_at"]
    assert t["events"][0]["description"] == "Picked up from JB Elite warehouse"
    again = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh", headers=h("logistics")))
    assert again["changed"]["new_events"] == 0 and len(again["events"]) == len(t["events"])
    g = ok(requests.get(f"{BASE}/logistics/shipments/{s['id']}/tracking", headers=h("logistics")))
    assert g["tracking_no"] == s["tracking"] and g["trackable"] is True


def test_int07_carrier_delivered_scan_takes_delivery_path():
    s = new_shipment(f"TSTDLV{uuid.uuid4().hex[:6].upper()}", 9)
    t = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh", headers=h("logistics")))
    assert t["status"] == "delivered" and t["changed"]["delivered"] is True and t["eta"] is None
    ship = MONGO.shipments.find_one({"_id": s["id"]})
    assert ship["pod"]["source"] == "carrier" and ship["delivered_date"]
    so = MONGO.sales_orders.find_one({"_id": s["so_id"]})
    assert any(e["type"] == "delivery" for e in so["events"])  # order only partly shipped: not delivered yet
    again = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh", headers=h("logistics")))
    assert again["changed"]["delivered"] is False


def test_int07_exception_and_rbac():
    s = new_shipment(f"LBCEXC{uuid.uuid4().hex[:6].upper()}", 6)
    t = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh", headers=h("logistics")))
    assert t["status"] == "exception" and t["eta"]
    assert requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/refresh",
                         headers=h("rep.ph")).status_code == 403
    nt = new_shipment("", 0)
    MONGO.shipments.update_one({"_id": nt["id"]}, {"$set": {"tracking_no": None}})
    assert requests.post(f"{BASE}/logistics/shipments/{nt['id']}/tracking/refresh",
                         headers=h("logistics")).status_code == 409


def test_int07_carrier_email_parsed_and_applied():
    tn = f"LBCM{uuid.uuid4().hex[:6].upper()}"
    s = new_shipment(tn, 1)
    eta = (TODAY + timedelta(days=1)).isoformat()
    body = (f"Dear customer,\nYour shipment with tracking number: {tn} is on its way.\n"
            f"{TODAY.isoformat()} 07:10 | Pasay hub | Departed origin hub\n"
            f"{TODAY.isoformat()} 15:30 | Laguna hub | Out for delivery\n"
            f"Estimated delivery: {eta}\nLBC Express")
    r = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/parse-email", headers=h("logistics"),
                         json={"from_email": "notify@lbcexpress.com", "subject": f"Shipment update {tn}", "body": body}))
    assert r["outcome"] == "applied" and r["parsed"]["tracking_no"] == tn
    assert r["tracking"]["status"] == "out_for_delivery" and r["tracking"]["eta"] == eta
    assert len([e for e in r["tracking"]["events"] if e["source"] == "carrier email"]) == 2
    # another shipment's number is not applied
    other = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/parse-email", headers=h("logistics"),
                             json={"from_email": "notify@lbcexpress.com", "subject": "Update",
                                   "body": "Tracking number: ZZZ99999 delivered"}))
    assert other["outcome"] == "mismatch"
    # unknown sender goes to a person
    rev = ok(requests.post(f"{BASE}/logistics/shipments/{s['id']}/tracking/parse-email", headers=h("logistics"),
                           json={"from_email": "someone@random.example", "subject": "x",
                                 "body": f"Tracking number: {tn} delivered, signed by guard"}))
    assert rev["outcome"] == "review" and rev["review_id"]
    assert MONGO.shipments.find_one({"_id": s["id"]})["status"] == "out_for_delivery"


def test_int07_sweep_job_runs():
    s = new_shipment(f"LBCS{uuid.uuid4().hex[:6].upper()}", 2)
    res = run_job("courier_tracking_sweep")
    assert res["status"] == "ok" and res["result"]["checked"] >= 1
    assert MONGO.shipments.find_one({"_id": s["id"]})["tracking_events"]


# ---------- QA regressions: bad readings are rejected, old bad rows never break reads ----------

H5800 = "timestamp,units,uph,jams,alarm_codes,temp_c\n"
H9100 = "ts_epoch,uph,run_minutes,jams,alarm,soak_temp\n"
H3200 = "date,time,tested,jam_count,alarms\n"


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def _rejected(serial: str, body: str, *words: str):
    r = upload(serial, body.encode())
    assert r.status_code == 422, (r.status_code, r.text)
    detail = r.json()["detail"]
    for w in words:
        assert w in detail, detail
    return detail


def _reads_ok(serial: str):
    for path in ("", "/analysis", "/prediction", "/recommendations"):
        r = requests.get(f"{BASE}{S}/{serial}{path}", headers=mgr())
        assert r.status_code == 200, (path, r.status_code, r.text[:200])
    r = requests.get(f"{BASE}{S}", headers=mgr(), params={"q": serial})
    assert r.status_code == 200 and r.json()["items"][0]["serial_no"] == serial


def test_qa_nonfinite_values_rejected_with_row_and_column():
    m = new_machine("TH-5800")
    t = _iso(datetime.now(timezone.utc) - timedelta(days=1))
    _rejected(m["serial_no"], f"{H5800}{t},8400,inf,3,,125\n", "Line 2", "uph")
    _rejected(m["serial_no"], f"{H5800}{t},8400,2100,3,,nan\n", "Line 2", "temp_c")
    _rejected(m["serial_no"], f"{H5800}{t},8400,2100,3,,25\n{t},8400,-inf,3,,25\n", "Line 3", "uph")
    _rejected(m["serial_no"], f"{H5800}{t},1e400,2100,3,,25\n", "Line 2", "units")
    assert MONGO.machine_logs.count_documents({"serial_no": m["serial_no"]}) == 0
    ok(upload(m["serial_no"], csv("TH-5800", days=3)))
    _reads_ok(m["serial_no"])


def test_qa_stored_nonfinite_rows_do_not_break_reads():
    m = new_machine("TH-5800")
    ok(upload(m["serial_no"], csv("TH-5800", days=3)))
    at = datetime.now(timezone.utc) - timedelta(hours=1)
    MONGO.machine_logs.insert_one({"_id": f"mlg_{uuid.uuid4().hex[:16]}", "serial_no": m["serial_no"], "at": at,
                                   "units": 8400, "uph": float("nan"), "jams": 3, "alarms": [], "ppj": float("inf"),
                                   "temp_c": float("inf"), "company_id": m["customer"]["company_id"]})
    _reads_ok(m["serial_no"])
    a = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/analysis", headers=mgr()))
    assert a["latest"]["uph"] is None and a["latest"]["temp_c"] is None and a["temp_max"] is not None


def test_qa_th9100_epoch_overflow_is_422():
    m = new_machine("TH-9100")
    _rejected(m["serial_no"], f"{H9100}99999999999999,9800,240,4,E-620,25.0\n", "Line 2", "ts_epoch")
    _rejected(m["serial_no"], f"{H9100}-5,9800,240,4,E-620,25.0\n", "Line 2", "ts_epoch")
    ok(upload(m["serial_no"], csv("TH-9100", days=3)))
    _reads_ok(m["serial_no"])


def test_qa_future_and_pre_2000_timestamps_rejected():
    m = new_machine("TH-5800")
    good = _iso(datetime.now(timezone.utc) - timedelta(days=1))
    _rejected(m["serial_no"], f"{H5800}{good},8400,2100,3,,25\n9999-12-31T00:00:00Z,8400,2100,3,,25\n",
              "Line 3", "future")
    soon = _iso(datetime.now(timezone.utc) + timedelta(days=3))
    _rejected(m["serial_no"], f"{H5800}{soon},8400,2100,3,,25\n", "Line 2", "future")
    _rejected(m["serial_no"], f"{H5800}1999-12-31T00:00:00Z,8400,2100,3,,25\n", "Line 2", "2000")
    m32 = new_machine("TH-3200")
    _rejected(m32["serial_no"], f"{H3200}9999-12-31,06:00,6200,2,\n", "Line 2", "future")
    assert MONGO.machine_logs.count_documents({"serial_no": {"$in": [m["serial_no"], m32["serial_no"]]}}) == 0
    ok(upload(m["serial_no"], csv("TH-5800", days=5)))
    _reads_ok(m["serial_no"])


def test_qa_stray_future_row_does_not_hijack_window():
    m = new_machine("TH-5800")
    ok(upload(m["serial_no"], csv("TH-5800", days=10)))
    before = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/analysis", headers=mgr()))
    MONGO.machine_logs.insert_one({"_id": f"mlg_{uuid.uuid4().hex[:16]}", "serial_no": m["serial_no"],
                                   "at": datetime(9999, 12, 31, tzinfo=timezone.utc), "units": 5, "uph": 1.0,
                                   "jams": 5, "alarms": [], "ppj": 1.0, "temp_c": 25.0,
                                   "company_id": m["customer"]["company_id"]})
    a = ok(requests.get(f"{BASE}{S}/{m['serial_no']}/analysis", headers=mgr()))
    assert a["units"] == before["units"] and len(a["daily"]) == len(before["daily"]) >= 10
    assert a["window"]["to"][:4] != "9999" and a["latest"]["ppj"] == before["latest"]["ppj"]
    _reads_ok(m["serial_no"])


def test_qa_negative_counts_rejected():
    m = new_machine("TH-5800")
    t = _iso(datetime.now(timezone.utc) - timedelta(days=1))
    _rejected(m["serial_no"], f"{H5800}{t},-8400,2100,3,,25\n", "Line 2", "units")
    _rejected(m["serial_no"], f"{H5800}{t},8400,-2100,3,,25\n", "Line 2", "uph")
    _rejected(m["serial_no"], f"{H5800}{t},8400,2100,-3,,25\n", "Line 2", "jams")
    m91 = new_machine("TH-9100")
    epoch = int((datetime.now(timezone.utc) - timedelta(days=1)).timestamp())
    _rejected(m91["serial_no"], f"{H9100}{epoch},9800,-240,4,,25.0\n", "Line 2", "run_minutes")
    # sub-zero temperatures are real (tri-temp cold test) and stay allowed
    r = ok(upload(m["serial_no"], f"{H5800}{t},8400,2100,3,,-40.5\n".encode()))
    assert r["rows"] == 1
    _reads_ok(m["serial_no"])
