"""P14B: clock state for the top bar, readable place lines, fence outline and photo for the in-app map, and the
CEO Simplified view data."""

import uuid

import requests

from conftest import BASE, reauth
from p1_helpers import h, ok
from test_hr import new_person

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def ack(headers) -> str:
    return requests.get(f"{BASE}/hr/me/privacy", headers=headers).json()["version"]


def _fence(**kw):
    body = {"name": f"Makati office {uuid.uuid4().hex[:5]}", "type": "office", "company_id": "JBE-PH", "lat": 14.5547,
            "lng": 121.0244, "radius_m": 200, "roles": ["sales_rep"], **kw}
    return ok(requests.post(f"{BASE}/geofences", headers=h("finance"), json=body))


def test_p14b_clock_state_office_and_field_roles():
    _, office = new_person()
    s = ok(requests.get(f"{BASE}/hr/me/clock", headers=office))
    assert s["has_employee"] and not s["time_in"] and s["photo_required"] is False and s["privacy"]["version"]
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(office), json={"action": "in", "reason": "Test clock-in"}))
    s = ok(requests.get(f"{BASE}/hr/me/clock", headers=office))
    assert s["time_in"] and not s["time_out"]
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(office), json={"action": "out"}))
    assert ok(requests.get(f"{BASE}/hr/me/clock", headers=office))["time_out"]
    _, rep = new_person(roles=("sales_rep",))
    f = ok(requests.get(f"{BASE}/hr/me/clock", headers=rep))
    assert f["photo_required"] is True and f["location_required"] is True


def test_p14b_clock_state_without_employee_record():
    s = ok(requests.get(f"{BASE}/hr/me/clock", headers=h("ceo")))
    assert "has_employee" in s and "photo_required" in s


def test_p14b_place_line_inside_and_outside_fence_with_photo_for_hr():
    f = _fence()
    try:
        _, me = new_person(roles=("sales_rep",))
        files = {"photo": ("s.png", PNG, "image/png")}
        att = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files=files, data={
            "action": "in", "privacy_ack": ack(me), "lat": "14.5548", "lng": "121.0245", "accuracy_m": "9"}))
        g = att["clock_in_geo"]
        assert g["near"] == f["name"] and g["near_inside"] is True and g["near_m"] == 0
        assert g["fence"]["radius_m"] == 200 and g["fence"]["lat"] == 14.5547
        post = ok(requests.get(f"{BASE}/activity/feed", headers=me, params={"kind": "clock", "scope": "mine"}))["items"][0]
        assert post["geo"]["near"] == f["name"] and post["geo"]["fence"]["name"] == f["name"]
        # HR can open the photo through the attendance row; a rep cannot
        r = requests.get(f"{BASE}/hr/attendance/{att['id']}/photo/in", headers=h("finance"))
        assert r.status_code == 200 and r.content.startswith(b"\x89PNG")
        assert requests.get(f"{BASE}/hr/attendance/{att['id']}/photo/in", headers=h("rep.ph")).status_code == 403
        assert requests.get(f"{BASE}/hr/attendance/{att['id']}/photo/in", headers=me).status_code == 200  # their own
        assert requests.get(f"{BASE}/hr/attendance/{att['id']}/photo/out", headers=h("finance")).status_code == 404
        # outside the fence: never a distance to the office; the label is an address or the coordinates
        _, me2 = new_person(roles=("sales_rep",))
        att2 = ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me2), files=files, data={
            "action": "in", "privacy_ack": ack(me2), "lat": "14.5590", "lng": "121.0244", "accuracy_m": "9",
            "reason": "Customer visit"}))
        g2 = att2["clock_in_geo"]
        # the dev DB may have reverse geocoding on: the label is then an address, otherwise the coordinates
        assert g2["place_kind"] in ("coords", "address") and g2["place"]
        if g2["place_kind"] == "coords":
            assert g2["place"] == "14.5590, 121.0244"
        assert "near" not in g2 and "near_m" not in g2 and "fence" not in g2
    finally:
        requests.delete(f"{BASE}/geofences/{f['id']}", headers=h("finance"))


def test_p14b_ceo_simple_view_numbers_summary_and_at_most_three_actions():
    d = ok(requests.get(f"{BASE}/dashboard/simple", headers=h("ceo")))
    assert {n["key"] for n in d["numbers"]} >= {"sales_mtd", "open_deliveries", "open_quotes", "approvals"}
    assert 2 <= len(d["summary"]) <= 5 and all(isinstance(x, str) and "—" not in x for x in d["summary"])
    assert len(d["actions"]) <= 3 and all(a["title"] and a["link"].startswith("/") for a in d["actions"])
    assert d["all_clear"] == (not d["actions"])
    assert requests.get(f"{BASE}/dashboard/simple", headers=h("rep.ph")).status_code == 403


def test_p14b_ceo_view_preference_is_remembered():
    hd = h("ceo")
    ok(requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"ceo_view": "simplified"}))
    assert ok(requests.get(f"{BASE}/auth/me", headers=hd))["user"]["prefs"]["ceo_view"] == "simplified"
    ok(requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"ceo_view": "full"}))
    assert requests.patch(f"{BASE}/auth/me/prefs", headers=hd, json={"ceo_view": "loud"}).status_code == 422


def test_p14b_presence_rows_carry_location_for_hr():
    emp, me = new_person(roles=("sales_rep",))
    ok(requests.post(f"{BASE}/hr/me/clock", headers=reauth(me), files={"photo": ("s.png", PNG, "image/png")}, data={
        "action": "in", "privacy_ack": ack(me), "lat": "14.5", "lng": "121.0", "accuracy_m": "20", "reason": "Test clock-in"}))
    row = ok(requests.get(f"{BASE}/activity/presence", headers=h("finance"), params={"ids": emp["user_id"]}))["items"][0]
    assert row["geo"]["lat"] == 14.5 and row["photo"]
