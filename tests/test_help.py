"""SUP-04 help center: staff user guides, section search and "Ask how to..." answered from the guides with citations."""

import requests

from conftest import BASE
from p1_helpers import h, ok

GUIDES = ["getting-started", "home-feed", "sales-crm", "field-sales", "inventory", "purchasing", "logistics", "inbox-and-tasks",
          "client-support", "finance", "expenses", "hr-payroll", "kpi-commissions", "service", "intelligence",
<<<<<<< HEAD
          "ceo-dashboard", "marketing", "customer-portal", "mobile-app", "bir-forms", "integrations"]
=======
          "ceo-dashboard", "marketing", "customer-portal", "mobile-app", "ai-assistant", "integrations"]
>>>>>>> 0856325 (test(ai): P14E e2e for Intelligence, assistants and Ace; add the Ace help guide)


def test_list_has_every_guide_in_order():
    items = ok(requests.get(f"{BASE}/help/guides", headers=h("qa")))["items"]
    assert [g["slug"] for g in items] == GUIDES
    for g in items:
        assert g["title"] and g["summary"], g["slug"]
        assert isinstance(g["roles"], list) and g["roles"], g["slug"]


def test_fetch_guide_markdown_and_sections():
    g = ok(requests.get(f"{BASE}/help/guides/finance", headers=h("rep.ph")))
    assert g["title"] == "Finance"
    assert "## How to record a customer receipt" in g["markdown"]
    anchors = {s["anchor"]: s for s in g["sections"]}
    assert anchors["how-to-record-a-customer-receipt"]["level"] == 2
    assert "faq" in anchors and "who-to-ask" in anchors
    assert requests.get(f"{BASE}/help/guides/nope", headers=h("qa")).status_code == 404


def test_every_guide_has_tasks_faq_and_who_to_ask():
    for slug in GUIDES:
        g = ok(requests.get(f"{BASE}/help/guides/{slug}", headers=h("admin")))
        heads = [s["heading"] for s in g["sections"]]
        assert any(x.startswith("How ") for x in heads), slug
        assert "FAQ" in heads and "Who to ask" in heads, slug
        assert "—" not in g["markdown"], f"{slug} has an em dash"


def test_search_ranks_the_matching_section_first():
    r = ok(requests.get(f"{BASE}/help/search", params={"q": "record a customer receipt"}, headers=h("qa")))
    top = r["results"][0]
    assert (top["guide"], top["anchor"]) == ("finance", "how-to-record-a-customer-receipt")
    assert top["link"] == "/help/finance#how-to-record-a-customer-receipt"
    assert "receipt" in top["snippet"].lower()
    scores = [x["score"] for x in r["results"]]
    assert scores == sorted(scores, reverse=True)

    mfa = ok(requests.get(f"{BASE}/help/search", params={"q": "set up MFA authenticator app"}, headers=h("qa")))
    assert mfa["results"][0]["guide"] == "getting-started"
    assert ok(requests.get(f"{BASE}/help/search", params={"q": "zzqx"}, headers=h("qa")))["results"] == []


def test_ask_cites_the_guide_section():
    r = ok(requests.post(f"{BASE}/help/ask", json={"question": "How do I record a receipt?"}, headers=h("finance")))
    assert r["confident"] is True and r["answer"]
    first = r["sources"][0]
    assert first["type"] == "doc"
    assert first["id"] == "finance#how-to-record-a-customer-receipt"
    assert first["link"] == "/help/finance#how-to-record-a-customer-receipt"
    assert first["label"].startswith("Finance:")
    assert len(r["steps"]) >= 2  # the mock provider answers with the section's steps


def test_ask_unknown_question_says_so():
    r = ok(requests.post(f"{BASE}/help/ask", json={"question": "Which xylophone plays quasar tunes?"}, headers=h("qa")))
    assert r["confident"] is False and r["sources"] == []
    assert "couldn't find" in r["answer"]
    assert r["suggestions"] and r["suggestions"][0]["slug"] == "getting-started"


def test_signed_in_staff_only():
    for method, path, body in [("get", "/help/guides", None), ("get", "/help/guides/finance", None),
                               ("get", "/help/search?q=receipt", None), ("post", "/help/ask", {"question": "receipt"}),
                               ("get", "/help/img/getting-started-1.jpg", None)]:
        assert requests.request(method, f"{BASE}{path}", json=body).status_code == 401, path
    # only plain file names inside the guide image folder are served
    assert requests.get(f"{BASE}/help/img/..%2Frouter.py", headers=h("qa")).status_code == 404
    assert requests.get(f"{BASE}/help/img/missing.jpg", headers=h("qa")).status_code == 404


def test_tokenizer_matches_word_forms():
    from app.modules.help.guides import tokens

    assert tokens("Recording receipts") == tokens("record receipt")
    assert tokens("approved approving approves") == tokens("approve approve approve")
    assert tokens("shipped statuses") == tokens("ship status")
    assert tokens("How do I approve it?") == tokens("approve")
