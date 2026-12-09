"""QA 2026-12-10 sales round (Deal Room, Fieldwork, Spotlight, The Desk, Care Line, Home): regressions."""

import uuid
from datetime import datetime, timedelta, timezone

import requests

from conftest import BASE
from p1_helpers import h, ok


def ago(**kw) -> str:
    return (datetime.now(timezone.utc) - timedelta(**kw)).isoformat()


def ts(v: str) -> datetime:
    d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _task(who="rep.ph", **extra) -> dict:
    return ok(requests.post(f"{BASE}/comms/tasks", headers=h(who),
                            json={"title": f"QA1210 task {uuid.uuid4().hex[:6]}", **extra}))


def _batch_done(who, task_id, captured_at):
    item = {"client_uuid": f"t-{uuid.uuid4().hex}", "kind": "task_done", "data": {"task_id": task_id},
            "captured_at": captured_at}
    return ok(requests.post(f"{BASE}/sync/batch", headers=h(who), json={"items": [item]}))["items"][0]


def test_sales13_task_written_offline_keeps_its_client_time():
    cap = ago(hours=3)
    t = _task(captured_at=cap)
    assert abs((ts(t["created_at"]) - ts(cap)).total_seconds()) < 2
    assert t.get("offline") and t["offline"]["age_s"] >= 3 * 3600 - 5


def test_sales13_offline_tick_never_lands_before_the_task_was_created():
    t = _task()
    r = _batch_done("rep.ph", t["id"], ago(hours=1))  # the phone says done an hour before the server saw the task
    assert r["status"] == "sent"
    got = ok(requests.get(f"{BASE}/comms/tasks/{t['id']}", headers=h("rep.ph")))
    assert ts(got["done_at"]) >= ts(got["created_at"]) and ts(got["started_at"]) >= ts(got["created_at"])


def test_sales13_score_card_never_shows_a_negative_average():
    for days in (7, 30, 90):
        sc = ok(requests.get(f"{BASE}/comms/tasks/scorecard", headers=h("rep.ph"), params={"days": days}))
        for k in ("avg_complete_hours", "avg_response_hours", "avg_resolution_hours", "avg_hold_hours"):
            assert sc[k] is None or sc[k] >= 0, (days, k, sc[k])
