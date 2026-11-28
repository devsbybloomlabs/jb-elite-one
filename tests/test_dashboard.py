"""CEO-01: dashboard v1 from live data, plus the question bar."""

import requests

from conftest import BASE
from p1_helpers import h, ok


def test_ceo01_dashboard_live_figures():
    assert requests.get(f"{BASE}/dashboard").status_code == 401
    d = ok(requests.get(f"{BASE}/dashboard", headers=h("ceo")))
    assert [k["key"] for k in d["kpis"]] == ["sales_mtd", "open_quotes", "open_pos", "deliveries", "inventory"]
    assert len(d["sales_by_month"]) == 12 and d["inventory"]["value_minor"] > 0
    assert d["quotations"]["open"] >= 1 and d["deliveries"]["open"] >= 1
    # roles without the dashboard tab are refused
    assert requests.get(f"{BASE}/dashboard", headers=h("shipping")).status_code == 403


def test_ceo01_question_bar():
    a = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "Which orders are late?"}))
    assert a["confident"] and "late" in a["topics"]
    b = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "How much is in open quotations and stock?"}))
    assert set(b["topics"]) >= {"quotes", "inventory"} and "PHP" in b["answer"]
    c = ok(requests.post(f"{BASE}/dashboard/ask", headers=h("ceo"), json={"question": "what's the weather"}))
    assert not c["confident"]
