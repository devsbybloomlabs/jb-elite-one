"""P11.1 geo-tagged clock-in: photo and location for field roles, offline capture time, who sees the photo."""

from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE, reauth
from p1_helpers import h, ok
from test_hr import new_person

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
GEO = {"lat": "14.5547", "lng": "121.0244", "accuracy_m": "18"}


def ack(headers) -> str:
    return requests.get(f"{BASE}/hr/me/privacy", headers=headers).json()["version"]


def clock(headers, action="in", photo=True, **form):
    files = {"photo": ("selfie.png", PNG, "image/png")} if photo else None
    data = {"action": action, "privacy_ack": ack(headers), "reason": "Test clock-in", **form}
    if files:
        return requests.post(f"{BASE}/hr/me/clock", headers=reauth(headers), data=data, files=files)
    return requests.post(f"{BASE}/hr/me/clock", headers=reauth(headers), data=data, files={"_": ("", b"", "text/plain")})


def test_field_role_needs_photo_and_location():
    _, me = new_person(roles=("sales_rep",))
    r = clock(me, photo=False, **GEO)
    assert r.status_code == 422 and "photo" in r.text.lower()
    r = clock(me)  # photo but no location
    assert r.status_code == 422 and "location" in r.text.lower()
    att = ok(clock(me, **GEO))
    assert att["clock_in_photo"]["id"] and att["clock_in_geo"]["accuracy_m"] == 18 and att["time_in"]


def test_office_role_may_clock_in_with_json_and_no_photo():
    _, me = new_person()
    att = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "Test clock-in"}))
    assert att["time_in"] and not att.get("clock_in_photo")


def test_clock_post_carries_photo_for_hr_only():
    emp, me = new_person(roles=("sales_rep",))
    ok(clock(me, **GEO))
    feed = ok(requests.get(f"{BASE}/activity/feed", headers=me, params={"kind": "clock", "scope": "mine"}))["items"]
    post = feed[0]
    assert post["attachments"] and post["visibility"] == "team"
    fid = post["attachments"][0]["id"]
    assert requests.get(f"{BASE}/activity/files/{post['id']}/{fid}", headers=me).status_code == 200
    assert requests.get(f"{BASE}/activity/files/{post['id']}/{fid}", headers=h("rep.ph")).status_code == 404


def test_offline_clock_in_keeps_capture_time_and_flags_late_or_skewed():
    _, me = new_person(roles=("sales_rep",))
    future = (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()  # phone clock ahead: receive time, flagged
    att = ok(clock(me, captured_at=future, **GEO))
    assert "clock_skew" in att["clock_in_flags"] and att["clock_in_status"] == "flagged"
    assert abs((datetime.fromisoformat(att["time_in"]) - datetime.now(timezone.utc)).total_seconds()) < 120
    _, me = new_person(roles=("sales_rep",))
    old = datetime.now(timezone.utc) - timedelta(hours=100)  # an earlier day: never written by self-service, kept for HR
    att = ok(clock(me, captured_at=old.isoformat(), **GEO))
    assert "earlier day" in att["conflict"] and not att.get("time_in")
    assert {"offline_late", "conflict"} <= set(att["offline"]["flags"])
    _, me = new_person(roles=("sales_rep",))
    cap = datetime.now(timezone.utc) - timedelta(minutes=20)
    att = ok(clock(me, captured_at=cap.isoformat(), **GEO))
    t_in = datetime.fromisoformat(att["time_in"])
    assert abs((t_in - cap).total_seconds()) < 5 and att["clock_in_queued"]["age_s"] >= 1100
    # on time only thanks to the offline time (near shift start) is flagged for HR; otherwise no flags
    assert att["offline"]["age_s"] >= 1100 and set(att["offline"]["flags"]) <= {"offline_on_time", "offline_backdated"}


def test_presence_states_and_who_sees_details():
    emp, me = new_person(roles=("sales_rep",))
    uid_ = emp["user_id"]
    ok(requests.post(f"{BASE}/activity/presence", headers=me, json={"via": "web"}))
    ok(clock(me, **GEO))
    mine = ok(requests.get(f"{BASE}/activity/presence", headers=me, params={"ids": uid_}))["items"][0]
    assert mine["state"] == "online" and mine["clocked_in"] and mine["photo"]
    peer = ok(requests.get(f"{BASE}/activity/presence", headers=h("rep.ph"), params={"ids": uid_}))
    assert peer["items"][0]["clocked_in"] and "photo" not in peer["items"][0] and not peer["details"]
    mgr = ok(requests.get(f"{BASE}/activity/presence", headers=h("salesmgr"), params={"ids": uid_}))
    assert mgr["details"] and mgr["items"][0]["accuracy_m"] == 18
    assert requests.get(f"{BASE}/activity/presence/photo/{uid_}", headers=h("salesmgr")).status_code == 200
    assert requests.get(f"{BASE}/activity/presence/photo/{uid_}", headers=h("rep.ph")).status_code == 404
