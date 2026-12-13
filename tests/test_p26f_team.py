"""P26F Squadzip fidelity: ranking dashboard and matrix, monitoring sheet, Report Grid, loss report."""

import json

import requests

from conftest import BASE
from p1_helpers import h, ok
from test_hr import new_person


def test_ranking_scoped_to_managers_and_counts_points():
    emp, rep = new_person(roles=("sales_rep",))
    ok(requests.post(f"{BASE}/activity/stories", headers=rep, data={"body": "Quick call #Phone_call"}))
    ok(requests.post(f"{BASE}/activity/stories", headers=rep, data={
        "template_key": "daily_activity", "answers": json.dumps({"remarks": "Visited the plant"})}))
    assert requests.get(f"{BASE}/activity/ranking", headers=rep).status_code == 403
    d = ok(requests.get(f"{BASE}/activity/ranking?days=7", headers=h("hr")))
    me = next(r for r in d["rows"] if r["user_id"] == emp["user_id"])
    w = d["weights"]
    assert me["breakdown"]["story"] == 1 and me["breakdown"]["report"] == 1
    assert me["points"] == w["story"] + w["report"]
    assert me["group"] in (None, "Underutilized", "Ineffective hard workers", "Quota achievers", "Low effort, high achievers")
    assert [r["rank"] for r in d["rows"]] == list(range(1, len(d["rows"]) + 1))
    csv = requests.get(f"{BASE}/activity/ranking/export?days=7&fmt=csv", headers=h("hr"))
    assert csv.status_code == 200 and "Points" in csv.text.splitlines()[0]


def test_monitoring_sheet_planned_against_actual():
    emp, rep = new_person(roles=("sales_rep",))
    day = ok(requests.get(f"{BASE}/itinerary", headers=rep))["today"]
    item = ok(requests.post(f"{BASE}/itinerary", headers=rep, json={"date": day, "title": "Plant visit prep"}))
    ok(requests.post(f"{BASE}/activity/stories", headers=rep, data={"body": "Prepared #Prep"}))
    assert requests.get(f"{BASE}/activity/monitoring", headers=rep).status_code == 403
    d = ok(requests.get(f"{BASE}/activity/monitoring?start={day}&end={day}", headers=h("hr")))
    row = next(r for r in d["rows"] if r["user_id"] == emp["user_id"])
    assert row["planned"] == 1 and row["done"] == 0 and row["stories"] == 1 and row["gap"]
    ok(requests.post(f"{BASE}/itinerary/{item['id']}/status", headers=rep, json={"status": "done"}))
    row = next(r for r in ok(requests.get(f"{BASE}/activity/monitoring?start={day}&end={day}", headers=h("hr")))["rows"]
               if r["user_id"] == emp["user_id"])
    assert row["done"] == 1 and row["open"] == 0 and not row["gap"]
    assert requests.get(f"{BASE}/activity/monitoring?start=2020-01-01&end={day}", headers=h("hr")).status_code == 422
    x = requests.get(f"{BASE}/activity/monitoring/export?start={day}&end={day}&fmt=xlsx", headers=h("hr"))
    assert x.status_code == 200 and x.content[:2] == b"PK"


def test_report_grid_one_column_per_field_and_export():
    remark = "Grid check plant visit"
    ok(requests.post(f"{BASE}/activity/stories", headers=h("rep.ph"), data={
        "template_key": "daily_activity", "answers": json.dumps({"remarks": remark, "classification": ["Key_account"]})}))
    g = ok(requests.get(f"{BASE}/activity/report-grid?template=daily_activity&days=7", headers=h("rep.ph")))
    assert [c["label"] for c in g["columns"]] == ["Account", "What happened today"]
    row = next(r for r in g["rows"] if r["f_remarks"] == remark)
    assert row["f_classification"] == "Key account"
    assert requests.get(f"{BASE}/activity/report-grid?template=nope", headers=h("rep.ph")).status_code == 404
    c = requests.get(f"{BASE}/activity/report-grid/export?template=daily_activity&days=7&fmt=csv", headers=h("rep.ph"))
    assert c.status_code == 200 and "What happened today" in c.text.splitlines()[0] and remark in c.text


def test_loss_reasons_and_loss_report_group_by_reason():
    from test_p23_pipeline import new_deal
    reasons = ok(requests.get(f"{BASE}/opportunities/loss-reasons", headers=h("rep.ph")))["items"]
    assert "Price" in reasons and "Other" in reasons
    before = ok(requests.get(f"{BASE}/opportunities/loss-report?mine=1", headers=h("rep.ph")))
    deal = ok(new_deal("Loss report probe deal", check_duplicates=False))
    assert requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "lost"}).status_code == 400
    ok(requests.patch(f"{BASE}/opportunities/{deal['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Price: they found it cheaper"}))
    after = ok(requests.get(f"{BASE}/opportunities/loss-report?mine=1", headers=h("rep.ph")))
    def n(rep, key):
        return next((r["count"] for r in rep["reasons"] if r["reason"] == key), 0)
    assert after["lost"] == before["lost"] + 1 and n(after, "Price") == n(before, "Price") + 1
    assert after["owners"] and after["reasons"][0]["pct"] is not None
