"""P13 unified spec: SquadZip polish, location and geofences, Manager.io books depth, Sprout statutory, privacy."""

import uuid

import requests

from conftest import BASE
from p1_helpers import h, ok
from test_hr import new_person

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def tag() -> str:
    return uuid.uuid4().hex[:8]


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
        far = {"action": "in", "lat": "14.6500", "lng": "121.1000", "accuracy_m": "12"}
        files = {"photo": ("s.png", PNG, "image/png")}
        r = requests.post(f"{BASE}/hr/me/clock", headers=me, data=far, files=files)
        assert r.status_code == 422 and "reason" in r.text.lower()
        att = ok(requests.post(f"{BASE}/hr/me/clock", headers=me, data={**far, "reason": "At a customer"}, files=files))
        assert att["inside_fence"] is False and "outside_fence" in att["clock_in_flags"] and att["clock_in_status"] == "flagged"
        _, me2 = new_person(roles=("sales_rep",))
        att2 = ok(requests.post(f"{BASE}/hr/me/clock", headers=me2, files=files, data={
            "action": "in", "lat": "14.5548", "lng": "121.0245", "accuracy_m": "9", "permission": "full", "source": "gps",
            "approx_lat": "14.556", "approx_lng": "121.02", "approx_accuracy_m": "800"}))
        assert att2["inside_fence"] is True and att2["geofence"]["id"] == f["id"] and att2["clock_in_status"] == "ok"
        g = att2["clock_in_geo"]
        assert g["exact"] and g["approx"]["accuracy_m"] == 800 and g["permission"] == "full" and g["source"] == "gps"
    finally:
        requests.delete(f"{BASE}/geofences/{f['id']}", headers=h("finance"))


def test_mocked_and_approximate_only_are_flagged():
    _, me = new_person(roles=("sales_rep",))
    att = ok(requests.post(f"{BASE}/hr/me/clock", headers=me, files={"photo": ("s.png", PNG, "image/png")}, data={
        "action": "in", "approx_lat": "14.55", "approx_lng": "121.02", "approx_accuracy_m": "1500", "permission": "coarse",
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
