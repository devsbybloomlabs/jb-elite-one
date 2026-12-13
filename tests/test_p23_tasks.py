"""P23 SOP step 3: a task carries requirements to tick, may ask for a photo, takes remarks with each update and
attachments, and is completed only once all of that is in; the completed post shows the remarks and photos."""

import requests

from conftest import BASE
from p1_helpers import h, ok, uniq
from test_hr import MONGO

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def new_task(**body):
    return ok(requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"), json={"title": uniq("Install kit"), **body}))


def test_requirements_photo_remarks_and_done():
    t = new_task(requirements=["Check the socket", "Run the test program", "Check the socket"], needs_photo=True)
    assert [r["text"] for r in t["requirements"]] == ["Check the socket", "Run the test program"] and t["needs_photo"]
    # not done until everything is in, and the answer says what is missing
    r = requests.post(f"{BASE}/comms/tasks/{t['id']}/done", headers=h("rep.ph"), json={})
    assert r.status_code == 422 and "requirement" in r.json()["detail"] and "photo" in r.json()["detail"]
    for req in t["requirements"]:
        ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/requirements/{req['id']}", headers=h("rep.ph"), json={"done": True}))
    r = requests.post(f"{BASE}/comms/tasks/{t['id']}/done", headers=h("rep.ph"), json={})
    assert r.status_code == 422 and "photo" in r.json()["detail"] and "requirement" not in r.json()["detail"]
    got = ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/files", headers=h("rep.ph"),
                           files=[("files", ("after.png", PNG, "image/png")), ("files", ("report.pdf", b"%PDF-1.4 test", "application/pdf"))]))
    assert len(got["files"]) == 2
    fid = got["files"][0]["id"]
    tok = requests.post(f"{BASE}/auth/media-token", headers=h("rep.ph")).json()["token"]  # P24: URLs carry a media token
    assert requests.get(f"{BASE}/comms/tasks/{t['id']}/files/{fid}", params={"token": tok}).status_code == 200
    # remarks without a status change, then a status change with remarks
    ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/remarks", headers=h("rep.ph"), json={"remarks": "Waiting for the line to stop"}))
    ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/status", headers=h("rep.ph"), json={"status": "in_progress", "remarks": "Line stopped, starting"}))
    done = ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/done", headers=h("rep.ph"), json={"remarks": "Kit installed, yields normal"}))
    assert done["status"] == "done"
    hist = MONGO.tasks.find_one({"_id": t["id"]})["history"]
    assert [x["status"] for x in hist] == [None, "in_progress", "done"] and hist[-1]["remarks"] == "Kit installed, yields normal"
    post = MONGO.activity.find_one({"key": f"task_done:{t['id']}"})
    assert post["body"] == "Kit installed, yields normal" and [a["id"] for a in post["attachments"]] == [fid]


def test_edit_keeps_ticks_and_limits():
    t = new_task(requirements=["A step", "B step"])
    a = t["requirements"][0]
    ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/requirements/{a['id']}", headers=h("rep.ph"), json={"done": True}))
    e = ok(requests.patch(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph"), json={"requirements": ["A step", "C step"]}))
    assert [(r["text"], r["done"]) for r in e["requirements"]] == [("A step", True), ("C step", False)]
    assert requests.post(f"{BASE}/comms/tasks", headers=h("rep.ph"),
                         json={"title": "Too many", "requirements": [f"Step {i}" for i in range(16)]}).status_code == 422
    # someone else's task cannot be changed
    assert requests.post(f"{BASE}/comms/tasks/{t['id']}/remarks", headers=h("qa"), json={"remarks": "Hi"}).status_code in (403, 404)


def test_plain_task_still_one_tap_done():
    t = new_task()
    assert ok(requests.post(f"{BASE}/comms/tasks/{t['id']}/done", headers=h("rep.ph"), json={}))["status"] == "done"


def test_event_ziptags_on_stories_and_search():
    word = uniq("Expo").replace("-", " ")
    post = ok(requests.post(f"{BASE}/activity/stories", headers=h("rep.ph"),
                            data={"body": "Booth day", "events": f'["{word}", "x"]'}))
    ev = [t for t in post["tags"] if t["type"] == "event"]
    assert len(ev) == 1 and ev[0]["label"] == word and ev[0]["slug"].startswith("event:")
    found = ok(requests.get(f"{BASE}/activity/tags", headers=h("rep.ph"), params={"type": "event", "q": word.split()[1].lower()}))
    assert any(t["slug"] == ev[0]["slug"] for t in found["items"])
    page = ok(requests.get(f"{BASE}/activity/tags/{ev[0]['slug']}", headers=h("rep.ph")))
    assert page["type"] == "event" and page["posts"] == 1
