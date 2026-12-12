"""P23 SOP steps 2 and 7: clock-in remembers whether the itinerary was in, clock-out takes a selfie for the rule's roles
and keeps the end-of-day check, and the place shows in words before submitting."""

from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE, reauth
from p1_helpers import h, ok
from test_attendance_capture import GEO, PNG, clock
from test_hr import MONGO, new_person


def row(emp_id: str) -> dict:
    return MONGO.attendance.find_one({"employee_id": emp_id}, sort=[("_id", -1)]) or {}


def test_clock_state_says_what_the_sop_asks():
    _, rep = new_person(roles=("sales_rep",))
    st = ok(requests.get(f"{BASE}/hr/me/clock", headers=rep))
    assert st["photo_required_out"] is True and st["itinerary_first"] == "nudge" and st["eod_check"] is True
    assert st["itinerary"] == {"submitted_at": None, "items": 0}
    _, office = new_person()
    assert ok(requests.get(f"{BASE}/hr/me/clock", headers=office))["photo_required_out"] is False


def test_field_role_clock_out_needs_a_selfie_and_keeps_the_eod_check():
    emp, rep = new_person(roles=("sales_rep",))
    d = ok(requests.get(f"{BASE}/itinerary", headers=rep))["today"]
    item = ok(requests.post(f"{BASE}/itinerary", headers=rep, json={"date": d, "title": "Call the plant"}))
    ok(requests.post(f"{BASE}/itinerary/days/{d}/submit", headers=rep, json={}))
    ok(clock(rep, photo_source="live", **GEO))
    r = row(emp["id"])
    assert r["itinerary_submitted_at"] and r["clock_in_photo_source"] == "live"
    # no selfie: refused with a plain reason
    out = clock(rep, "out", photo=False, **GEO)
    assert out.status_code == 422 and "clock out" in out.json()["detail"]
    ok(clock(rep, "out", eod_seen="true", photo_source="live", **GEO))
    r = row(emp["id"])
    assert r["time_out"] and r["clock_out_photo"]["id"] and r["clock_out_photo_source"] == "live"
    eod = r["clock_out_eod"]
    assert eod["seen"] is True and "itinerary" in eod["open"] and eod["items"]["itinerary"]["count"] == 1
    assert item["id"]


def test_office_role_clocks_out_without_photo_and_without_a_plan():
    emp, me = new_person()
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "in", "reason": "Test"}))
    assert row(emp["id"])["itinerary_submitted_at"] is None
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), json={"action": "out"}))
    r = row(emp["id"])
    assert r["time_out"] and r["clock_out_eod"]["seen"] is False and "itinerary" in r["clock_out_eod"]["open"]


def test_offline_clock_out_without_selfie_is_kept_and_flagged():
    emp, rep = new_person(roles=("sales_rep",))
    ok(clock(rep, captured_at=(datetime.now(timezone.utc) - timedelta(minutes=40)).isoformat(), **GEO))
    at = (datetime.now(timezone.utc) - timedelta(minutes=20)).isoformat()
    ok(clock(rep, "out", photo=False, captured_at=at, **GEO))
    r = row(emp["id"])
    assert r["time_out"] and "no_photo" in r["clock_out_flags"]


def test_place_in_words_before_submitting():
    _, me = new_person()
    fence = MONGO.geofences.find_one({"active": True, "company_id": "JBE-PH"})
    if fence and fence.get("lat") is not None:
        p = ok(requests.post(f"{BASE}/geofences/place", headers=me, json={"lat": fence["lat"], "lng": fence["lng"], "accuracy_m": 10}))
        assert p["place_kind"] == "office" and p["place"].startswith("At ")
    far = ok(requests.post(f"{BASE}/geofences/place", headers=me, json={"lat": 10.3157, "lng": 123.8854, "accuracy_m": 20}))
    assert far["place"] and far["place_kind"] in ("address", "coords", "customer")


def test_app_photo_is_stamped_on_the_server():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (800, 600), (40, 120, 200)).save(buf, "JPEG")
    raw = buf.getvalue()
    emp, rep = new_person(roles=("sales_rep",))
    from test_attendance_capture import ack
    r = requests.post(f"{BASE}/hr/me/clock", headers=reauth(rep), files={"photo": ("selfie.jpg", raw, "image/jpeg")},
                      data={"action": "in", "privacy_ack": ack(rep), "reason": "Test", "photo_source": "app", "via": "android", **GEO})
    ok(r)
    a = row(emp["id"])
    got = requests.get(f"{BASE}/hr/attendance/{a['_id']}/photo/in", headers=h("hr")).content
    img = Image.open(io.BytesIO(got))
    assert got != raw and img.format == "JPEG"
    # the bottom band is dark, the top keeps the original colour
    assert sum(img.getpixel((5, img.height - 5))) < 200 and img.getpixel((5, 5))[2] > 150
