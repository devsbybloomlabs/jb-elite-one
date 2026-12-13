"""P23 SOP step 4: templates are checked when saved (the Control Room builder), can ask for photos and be meant for
some roles, and the list says which are mine and which I used last."""

import copy
import json

import requests

from conftest import BASE
from p1_helpers import h, ok
from test_hr import MONGO, new_person

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def current(admin):
    return ok(requests.get(f"{BASE}/admin/rules/report_templates", headers=admin))["value"]


def put(admin, value):
    return requests.put(f"{BASE}/admin/rules/report_templates", headers=admin, json={"value": value, "reason": "P23 test"})


SITE = {"key": "site_inspection_t", "label": "Site inspection (test)", "tag": "Site_Inspection", "roles": ["service_engineer"],
        "fields": [{"key": "area", "type": "text", "label": "Area inspected", "required": True},
                   {"key": "photos", "type": "photo", "label": "Site photos", "min": 2},
                   {"key": "result", "type": "checkbox_group", "label": "Result",
                    "options": [{"label": "Passed", "tag": "Passed"}, {"label": "Needs work", "tag": "Needs_work"}]}]}


def test_builder_rule_is_checked(admin):
    before = current(admin)
    for bad, words in [([], "at least one"), ([{**SITE, "key": "Bad Key"}], "key"), ([{**SITE, "tag": "has space"}], "ziptag"),
                       ([{**SITE, "fields": []}], "field"), ([{**SITE, "fields": [{"key": "x", "type": "video", "label": "X"}]}], "type"),
                       ([{**SITE, "fields": [{**SITE["fields"][1], "min": 9}]}], "1 to 6"),
                       ([SITE, SITE], "Two templates")]:
        r = put(admin, bad)
        assert r.status_code == 400 and words in r.json()["detail"], (words, r.text)
    assert current(admin) == before


def test_photo_fields_roles_and_recent(admin):
    before = current(admin)
    emp = None
    try:
        ok(put(admin, [*copy.deepcopy(before), SITE]))
        emp, eng = new_person(roles=("service_engineer",))
        t = ok(requests.get(f"{BASE}/activity/templates", headers=eng))
        site = next(x for x in t["items"] if x["key"] == SITE["key"])
        assert site["for_me"] and t["items"][0]["for_me"]
        assert not next(x for x in ok(requests.get(f"{BASE}/activity/templates", headers=h("rep.ph")))["items"] if x["key"] == SITE["key"])["for_me"]
        answers = json.dumps({"area": "Line 2 handlers", "result": ["Passed"]})
        one = requests.post(f"{BASE}/activity/stories", headers=eng, data={"template_key": SITE["key"], "answers": answers},
                            files=[("photos", ("a.png", PNG, "image/png"))])
        assert one.status_code == 422 and "2 photos" in one.json()["detail"]
        post = ok(requests.post(f"{BASE}/activity/stories", headers=eng, data={"template_key": SITE["key"], "answers": answers},
                                files=[("photos", ("a.png", PNG, "image/png")), ("photos", ("b.png", PNG, "image/png"))]))
        assert post["report"]["label"] == "Site inspection (test)" and len(post["attachments"]) == 2
        assert any(tg["label"] == "Passed" for tg in post["tags"])
        assert ok(requests.get(f"{BASE}/activity/templates", headers=eng))["recent"][0] == SITE["key"]
    finally:
        ok(put(admin, before))
        if emp:  # a live service engineer would be picked by the PM job (svc09 expects the seeded one)
            MONGO.users.update_one({"_id": emp["user_id"]}, {"$set": {"active": False}})
