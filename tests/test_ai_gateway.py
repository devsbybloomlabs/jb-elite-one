import requests

from conftest import BASE, headers_for


def decide(h, **body):
    r = requests.post(f"{BASE}/ai/decide", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_routine_confident_action_runs_alone(admin):
    assert decide(admin, action="send_reminder", confidence=0.95)["outcome"] == "auto"


def test_low_confidence_goes_to_named_person(admin):
    r = decide(admin, action="categorize_message", confidence=0.4, summary="Unclear email from Acme")
    assert r["outcome"] == "review" and r["assigned_to"] == "usr_salesmgr"
    mgr = headers_for("salesmgr@jbelite.demo")
    queue = requests.get(f"{BASE}/ai/reviews", headers=mgr).json()["items"]
    assert any(i["id"] == r["review_id"] for i in queue)
    ok = requests.post(f"{BASE}/ai/reviews/{r['review_id']}/resolve", headers=mgr, json={"approve": True})
    assert ok.status_code == 200


def test_outside_rulebook_goes_to_person(admin):
    assert decide(admin, action="draft_quotation", confidence=0.99, within_rulebook=False)["outcome"] == "review"


def test_always_human_even_when_confident(admin):
    for action in ("payment", "discount_above_limit", "journal_adjustment"):
        assert decide(admin, action=action, confidence=1.0)["outcome"] == "review"


def test_always_human_cannot_be_automated(admin):
    matrix = requests.get(f"{BASE}/admin/rules/automation_matrix", headers=admin).json()["value"]
    matrix["payment"]["mode"] = "auto"
    r = requests.put(f"{BASE}/admin/rules/automation_matrix", headers=admin, json={"value": matrix, "reason": "test"})
    assert r.status_code == 400 and "always needs a person" in r.text


def test_ai_actions_are_audited(admin):
    decide(admin, action="status_update", confidence=0.9)
    items = requests.get(f"{BASE}/admin/audit", headers=admin, params={"actor_type": "ai", "limit": 3}).json()["items"]
    assert items and items[0]["actor"]["type"] == "ai"
