"""QA 2026-12-10 sales round (Deal Room, Fieldwork, Spotlight, The Desk, Care Line, Home): regressions."""

import uuid
from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE
from p1_helpers import h, ok


def ago(**kw) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat()


def ts(v: str) -> datetime:
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _task(who="rep.ph", **extra) -> dict:
    return ok(requests.post(f"{BASE}/comms/tasks", headers=h(who),
                            json={"title": f"QA1210 task {uuid.uuid4().hex[:6]}", **extra}))


def _batch_done(who, task_id, captured_at):
    item = {"client_uuid": f"t-{uuid.uuid4().hex}", "kind": "task_done", "data": {"task_id": task_id},
            "captured_at": captured_at}
    return ok(requests.post(f"{BASE}/sync/batch", headers=h(who), json={"items": [item]}))["items"][0]


def test_sales13_task_written_offline_keeps_its_client_time():
    cap = ago(hours=3)
    t = _task(captured_at=cap)
    assert abs((ts(t["created_at"]) - ts(cap)).total_seconds()) < 2
    assert t.get("offline") and t["offline"]["age_s"] >= 3 * 3600 - 5


def test_sales13_offline_tick_never_lands_before_the_task_was_created():
    t = _task()
    r = _batch_done("rep.ph", t["id"], ago(hours=1))  # the phone says done an hour before the server saw the task
    assert r["status"] == "sent"
    got = ok(requests.get(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph")))
    assert ts(got["done_at"]) >= ts(got["created_at"]) and ts(got["started_at"]) >= ts(got["created_at"])


def test_sales13_score_card_never_shows_a_negative_average():
    for days in (7, 30, 90):
        sc = ok(requests.get(f"{BASE}/comms/tasks/scorecard", headers=h("rep.ph"), params={"days": days}))
        for k in ("avg_complete_hours", "avg_response_hours", "avg_resolution_hours", "avg_hold_hours"):
            assert sc[k] is None or sc[k] >= 0, (days, k, sc[k])


def test_sales19_a_manual_task_opens_and_edits():
    t = _task()
    got = ok(requests.get(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph")))
    assert got["can_edit"] and got["status_label"] == "Not started"
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    ed = ok(requests.patch(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph"),
                           json={"title": t["title"] + " edited", "priority": "high", "due_at": due, "note": "call first"}))
    assert ed["title"].endswith(" edited") and ed["priority"] == "high" and ed["note"] == "call first"
    assert requests.patch(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph"),
                          json={"start_at": (datetime.now(timezone.utc) + timedelta(days=5)).isoformat()}).status_code == 422
    # someone else's task: not theirs to edit
    assert requests.patch(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.sg"), json={"title": "nope"}).status_code in (403, 404)
    ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/done", headers=h("rep.ph")))
    assert requests.patch(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph"), json={"title": "too late"}).status_code == 409
    assert ok(requests.get(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph")))["can_edit"] is False


def test_sales14_frame_verdict_reads_csp_and_xfo():
    from app.integrations.bloom.frame import verdict
    app, bloom = "http://localhost:3023", "https://app.connect.bybloomlabs.com"
    assert verdict({"Content-Security-Policy": "frame-ancestors 'self'", "X-Frame-Options": "SAMEORIGIN"}, app, bloom)["frameable"] is False
    assert verdict({"X-Frame-Options": "DENY"}, app, bloom)["frameable"] is False
    assert verdict({"X-Frame-Options": "SAMEORIGIN"}, app, bloom)["frameable"] is False
    assert verdict({}, app, bloom)["frameable"] is True
    assert verdict({"content-security-policy": "default-src 'self'; frame-ancestors 'self' http://localhost:3023"}, app, bloom)["frameable"] is True
    assert verdict({"content-security-policy": "frame-ancestors https://*.jbelite.com"}, "https://app.jbelite.com", bloom)["frameable"] is True
    assert verdict({"content-security-policy": "frame-ancestors *", "x-frame-options": "DENY"}, app, bloom)["frameable"] is True
    assert verdict({"content-security-policy": "frame-ancestors 'none'"}, app, bloom)["frameable"] is False


def test_sales14_embed_check_needs_a_known_product():
    assert requests.get(f"{BASE}/marketing/embed-check", headers=h("rep.ph"), params={"product": "http://evil"}).status_code == 422


def test_sales18_inbox_chip_counts_match_the_list_they_open():
    for mine in (True, False):
        st = ok(requests.get(f"{BASE}/comms/stats", headers=h("rep.ph"), params={"listed": True, "mine": mine}))
        for cat, n in st["by_category"].items():
            if not cat:
                continue
            got = ok(requests.get(f"{BASE}/comms/messages", headers=h("rep.ph"), params={"category": cat, "mine": mine, "limit": 1}))
            assert got["total"] == n, (mine, cat, n, got["total"])


def test_sales20_equipment_due_carries_customer_names():
    rows = ok(requests.get(f"{BASE}/equipment/due", headers=h("rep.ph"), params={"within_days": 3650}))["items"]
    assert rows, "seeded equipment is due within ten years"
    assert all(r.get("customer_name") for r in rows if r.get("customer_code"))


ISO_DAY = r"\b20\d\d-\d\d-\d\d\b"


def test_sales21_29_visit_minutes_and_heat_map_speak_in_words():
    import re
    from test_field import checked_in_visit
    v = checked_in_visit()
    d = ok(requests.post(f"{BASE}/field/visits/{v['id']}/notes", headers=h("rep.ph"),
                         json={"notes": "They want a quotation for 3 units of SKT-QFN-55. Please call the plant director next week."}))
    m = d["minutes"]
    assert "(s)" not in m["summary"] and "1 quotation request" in m["summary"] and "1 action item" in m["summary"]
    assert not any(re.search(ISO_DAY, n) for n in m["next_best_actions"])
    missed = ok(requests.get(f"{BASE}/field/map", headers=h("salesmgr")))["missed"]
    reasons = [r for x in missed for r in x["reasons"]]
    assert reasons and not any(re.search(ISO_DAY, r) or "(s)" in r for r in reasons)


def test_sales24_walk_in_visit_is_marked():
    from test_field import plan
    v = plan(purpose="Walk-in", walk_in=True)
    assert v["walk_in"] is True
    assert plan(purpose="Planned")["walk_in"] is False


def test_sales22_pipeline_export_follows_range_and_mine_with_stage_names_and_days():
    import io
    from openpyxl import load_workbook
    start = (datetime.now(timezone.utc) - timedelta(days=29)).date().isoformat()
    for mine in (True, False):
        s = ok(requests.get(f"{BASE}/opportunities/summary", headers=h("rep.ph"), params={"mine": mine, "start": start}))
        r = requests.get(f"{BASE}/opportunities/export", headers=h("rep.ph"), params={"mine": mine, "start": start, "format": "xlsx"})
        assert r.status_code == 200, r.text
        ws = load_workbook(io.BytesIO(r.content)).active
        rows = list(ws.iter_rows(values_only=True))
        head, body = rows[0], rows[1:]
        assert len(body) == s["won"] + s["lost"] + s["active"]
        stage, created = head.index("Stage"), head.index("Created")
        assert all(row[stage] in ("Lead", "RFQ received", "Quoted", "PO received", "Lost") or row[stage] for row in body)
        assert not any(row[stage] in ("lead", "rfq", "quoted", "won", "lost") for row in body)
        assert all(not isinstance(row[created], str) or "T" not in row[created] for row in body)
    assert requests.get(f"{BASE}/opportunities/export", headers=h("rep.ph"),
                        params={"start": "2026-12-10", "end": "2026-12-01"}).status_code == 422


def test_sales26_team_targets_leave_test_reps_out():
    d = ok(requests.get(f"{BASE}/field/targets", headers=h("salesmgr"), params={"period": datetime.now().strftime("%Y-%m")}))
    names = [r["rep"]["name"] for r in d["rows"]]
    assert "Paolo Garcia" in names and not any(n.startswith("Test ") for n in names)


def test_sales28_paste_from_sheet_reads_plain_headers():
    text = "Name\tCountry\tPayment terms (days)\tCurrency\nQA1210 Paste Co\tPH\t45\tPHP\nQA1210 Bad Terms\tPH\tforty\tPHP\n"
    r = ok(requests.post(f"{BASE}/batch/customer", headers=h("rep.ph"), json={"text": text, "dry_run": True}))
    rows = {p["name"] or p["row"]: p for p in r["preview"]}
    assert r["valid"] == 1 and rows["QA1210 Paste Co"]["ok"]
    bad = next(p for p in r["preview"] if not p["ok"])
    assert "payment_terms_days" not in bad["error"] and "days" in bad["error"]


def test_sales30_brief_times_use_a_12_hour_clock():
    import re
    from test_field import plan
    plan(purpose="QA1210 brief", planned_at=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat())
    b = ok(requests.get(f"{BASE}/activity/brief", headers=h("rep.ph"), params={"refresh": True}))
    text = str(b)
    assert not re.search(r"\bat \d\d:\d\d\b", text), text
    assert re.search(r"at \d{1,2}:\d\d [AP]M", text), text


def test_sales35_abandoned_tasks_leave_the_days_itinerary():
    due = (datetime.now(timezone.utc) + timedelta(minutes=20)).isoformat()
    t = _task(due_at=due)
    ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/status", headers=h("rep.ph"), json={"status": "abandoned"}))
    home = ok(requests.get(f"{BASE}/activity/home", headers=h("rep.ph")))
    assert t["id"] not in {i["id"] for i in home["itinerary"]}


def test_sales27_system_tags_are_marked_auto_and_typed_tags_are_not():
    """The feed shows a tag the system put on a post as words (#Lost order); a tag a person typed stays as typed."""
    opp = ok(requests.post(f"{BASE}/opportunities", headers=h("rep.ph"), json={
        "customer_code": "CUS-0004", "title": f"QA1210 tag deal {uuid.uuid4().hex[:6]}",
        "rfq": {"items": [{"sku": "SPR-BELT-TH", "qty": 1}]}}))
    ok(requests.patch(f"{BASE}/opportunities/{opp['id']}", headers=h("rep.ph"), json={"stage": "lost", "lost_reason": "Price"}))
    feed = ok(requests.get(f"{BASE}/activity/feed", headers=h("rep.ph"),
                           params={"kind": "opp_stage", "customer": "CUS-0004", "limit": 100}))["items"]
    post = next(p for p in feed if p["refs"] and p["refs"][0]["id"] == opp["id"])
    lost = next(t for t in post["tags"] if t["slug"] == "activity:lost_order")
    assert lost.get("auto") is True
    word = f"My_Tag_{uuid.uuid4().hex[:5]}"
    s = ok(requests.post(f"{BASE}/activity/stories", headers=h("rep.ph"), data={"body": f"Typed #{word} here"}))
    typed = next(t for t in s["tags"] if t["slug"] == f"activity:{word.lower()}")
    assert typed["label"] == word and not typed.get("auto")
