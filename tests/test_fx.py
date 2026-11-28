from decimal import Decimal

import requests

from conftest import BASE


def test_money_rounding():
    from app.core.money import from_minor, to_minor

    assert to_minor("12.345", "PHP") == 1234  # banker's rounding
    assert to_minor("12.355", "PHP") == 1236
    assert from_minor(150050, "USD") == Decimal("1500.50")


def test_rates_seeded(admin):
    items = requests.get(f"{BASE}/fx/rates", headers=admin, params={"currency": "USD", "limit": 5}).json()["items"]
    assert items and Decimal(items[0]["php_per_unit"]) > 40


def test_convert_reports_rate_date(admin):
    r = requests.get(f"{BASE}/fx/convert", headers=admin,
                     params={"amount_minor": 100000, "from": "USD", "to": "PHP", "on": "2026-11-01"})  # a Sunday
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rate_date"] == "2026-10-30"  # last banking day before
    assert 5_000_000 < body["amount_minor"] < 6_500_000
    cross = requests.get(f"{BASE}/fx/convert", headers=admin,
                         params={"amount_minor": 100000, "from": "USD", "to": "THB", "on": "2026-11-02"}).json()
    assert cross["currency"] == "THB" and cross["amount_minor"] > 3_000_000


def test_refresh_job_runs_and_is_listed(admin):
    r = requests.post(f"{BASE}/fx/refresh", headers=admin)
    assert r.status_code == 200 and r.json()["status"] == "ok"
    jobs = requests.get(f"{BASE}/admin/jobs", headers=admin).json()["items"]
    assert any(j["name"] == "fx_rates" and j["last_run"] for j in jobs)
