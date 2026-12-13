import uuid

import requests

from conftest import BASE, headers_for

_cache: dict[str, dict] = {}


def h(who: str) -> dict:
    # headers_for reuses a working sign-in and signs in again when one was ended, so no stale copy is kept here
    _cache[who] = headers_for(f"{who}@jbelite.demo")
    return _cache[who]


def uniq(prefix: str = "T") -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def ok(r, code: int = 200):
    assert r.status_code == code, f"{r.status_code} {r.text}"
    return r.json()


def add_stock(sku: str, qty: int, location: str = "MNL-WH1", who: str = "purchasing") -> dict:
    return ok(requests.post(f"{BASE}/inventory/adjust", headers=h(who),
                            json={"sku": sku, "location": location, "qty": qty, "reason": "test stock"}))


def run_job(name: str) -> dict:
    return ok(requests.post(f"{BASE}/admin/jobs/{name}/run", headers=h("admin")))


def approve_all(doc_id: str, approver_order: list[str]):
    """Approve the approval tied to doc_id with each given user in turn."""
    for who in approver_order:
        items = ok(requests.get(f"{BASE}/approvals/inbox", headers=h(who)))["items"]
        apr = next(a for a in items if a["doc_id"] == doc_id)
        ok(requests.post(f"{BASE}/approvals/{apr['id']}/decide", headers=h(who), json={"approve": True}))
