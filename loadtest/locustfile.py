"""PLT-09 capacity test: 150 concurrent staff users on a realistic mix of reads plus the odd quote draft.

Each simulated user signs in once with demo-login (needs DEMO_LOGIN=true on the target), spread round-robin across
the seeded demo accounts, then runs only the tasks its role can see (from /api/meta/nav), so a 403 is a real bug.

    cd backend && .venv/bin/locust -f ../loadtest/locustfile.py --host http://localhost:8021 \
        --headless -u 150 -r 15 -t 5m --csv ../loadtest/results/run --only-summary

Think time 2-8 s per user approximates people clicking around (150 online ~ 25-40 req/s), not a stress test.
"""

import itertools
import random
import threading

from locust import HttpUser, between, events, task

SEARCH_TERMS = ["sem", "test", "han", "cus", "pin", "belt", "qfn", "ph", "a", "tech"]
SKUS = ["SPR-BELT-TH", "PIN-POGO-38", "SKT-QFN-55"]
_accounts: list[dict] = []
_cycle = None
_lock = threading.Lock()


@events.test_start.add_listener
def _load_accounts(environment, **_):
    global _cycle
    import requests
    r = requests.get(f"{environment.host}/api/auth/demo-users", timeout=10)
    r.raise_for_status()
    _accounts.extend(r.json()["items"])
    if not _accounts:
        raise RuntimeError("No demo users: start the target with DEMO_LOGIN=true")
    _cycle = itertools.cycle(_accounts)


def _next_account() -> dict:
    with _lock:
        return next(_cycle)


class StaffUser(HttpUser):
    wait_time = between(2, 8)

    def on_start(self):
        acct = _next_account()
        self.email = acct["email"]
        r = self.client.post("/api/auth/demo-login", json={"user_id": acct["id"]}, name="POST /auth/demo-login")
        token = r.json()["access_token"]
        self.client.headers["Authorization"] = f"Bearer {token}"
        nav = self.client.get("/api/meta/nav", name="GET /meta/nav").json()
        self.perms = nav.get("permissions", {})

    def can(self, module: str, action: str = "view") -> bool:
        acts = (self.perms.get(module) or []) + (self.perms.get("*") or [])
        return action in acts or "*" in acts

    @task(10)
    def unread_count(self):  # the header polls this on every page
        self.client.get("/api/notifications/unread-count", name="GET /notifications/unread-count")

    @task(4)
    def dashboard(self):
        if self.can("dashboard"):
            self.client.get("/api/dashboard", name="GET /dashboard")

    @task(2)
    def ceo_headline(self):
        if self.can("dashboard"):
            self.client.get("/api/dashboard/ceo?period=month", name="GET /dashboard/ceo")

    @task(5)
    def customer_search(self):
        if self.can("sales"):
            self.client.get(f"/api/customers?q={random.choice(SEARCH_TERMS)}&limit=50", name="GET /customers?q")

    @task(3)
    def pipeline(self):
        if self.can("sales"):
            self.client.get("/api/opportunities", name="GET /opportunities")

    @task(3)
    def inbox(self):
        if self.can("comms"):
            self.client.get("/api/comms/messages?limit=50", name="GET /comms/messages")

    @task(3)
    def my_visits(self):
        if self.can("field"):
            self.client.get("/api/field/visits?mine=true&limit=50", name="GET /field/visits?mine")

    @task(3)
    def my_jobs(self):
        if self.can("service"):
            self.client.get("/api/service/me/jobs", name="GET /service/me/jobs")

    @task(3)
    def approvals_inbox(self):
        if self.can("approvals"):
            self.client.get("/api/approvals/inbox", name="GET /approvals/inbox")

    @task(4)
    def inventory_search(self):
        if self.can("inventory"):
            self.client.get(f"/api/inventory/items?q={random.choice(SEARCH_TERMS)}&limit=50",
                            name="GET /inventory/items?q")

    @task(1)
    def quote_draft(self):
        if not self.can("sales", "create"):
            return
        r = self.client.post("/api/quotations", name="POST /quotations",
                             json={"customer_code": "CUS-0003", "notes": "loadtest",
                                   "lines": [{"sku": random.choice(SKUS), "qty": 1}]})
        if r.status_code == 200:  # release the reservation so stock does not drain during the run
            self.client.post(f"/api/quotations/{r.json()['id']}/lost", json={"reason": "loadtest cleanup"},
                             name="POST /quotations/{id}/lost")
