"""AI-11 data protection: sensitive values are masked before any text reaches the AI provider (in-process tests with a
capturing provider; the usage row records how many values were masked)."""

import asyncio
import copy
import time
import uuid

import pytest

from app.ai import llm, provider
from app.ai.llm import redact

from conftest import run_async as run  # noqa: E402  (the shared session loop)


class Capture:
    """The mock provider, but it keeps what it was sent."""

    name = "capture"

    def __init__(self):
        self.seen = []

    async def complete(self, system, prompt, *, fast=False):
        self.seen.append({"system": system, "prompt": prompt})
        return {"text": "ok", "usage": {"input_tokens": 0, "output_tokens": 0}, "model": "mock"}

    async def structured(self, task, system, prompt, schema, *, fast=False, images=None):
        self.seen.append({"system": system, "prompt": prompt, "images": images})
        return {"data": {}, "usage": {"input_tokens": 0, "output_tokens": 0}, "model": "mock"}

    async def tool_call(self, task, system, messages, tools, *, fast=False):
        self.seen.append({"system": system, "messages": messages})
        return {"tool": None, "input": {}, "text": "ok", "usage": {"input_tokens": 0, "output_tokens": 0},
                "model": "mock"}


@pytest.fixture
def cap():
    p = Capture()
    provider.set_provider(p)
    yield p
    provider.set_provider(None)


SENSITIVE = ("Employee TIN: 123-456-789-000, SSS no. 34-1234567-8, PhilHealth 12-345678901-2, Pag-IBIG 1234-5678-9012. "
             "Pay to BDO account no. 0012 3456 7890. Card 4111 1111 1111 1111. password: hunter2!! "
             "api_key=sk-ant-abcdefghijklmnop1234 Authorization: Bearer abcdefghijklmnopqrstuvwxyz123456")
SECRETS = ["123-456-789-000", "34-1234567-8", "12-345678901-2", "1234-5678-9012", "0012 3456 7890",
           "4111 1111 1111 1111", "hunter2", "sk-ant-abcdefghijklmnop1234", "abcdefghijklmnopqrstuvwxyz123456"]


def _usage_row(ref: str) -> dict:
    from app.core.db import db
    return run(db.ai_usage.find_one({"ref": ref}))


def test_ai11_redact_masks_sensitive_values():
    out, n = redact(SENSITIVE)
    assert n == 9
    for s in SECRETS:
        assert s not in out
    assert "TIN: [REDACTED:gov_id]" in out and "account no. [REDACTED:bank_account]" in out
    assert "[REDACTED:card]" in out and "password: [REDACTED:secret]" in out
    out, n = redact("NRIC S1234567D, passport P1234567A, SSN 123-45-6789, IBAN GB82 WEST 1234 5698 7654 32")
    assert n == 4 and "S1234567D" not in out and "6789" not in out and "GB82" not in out


@pytest.mark.parametrize("text", [
    "The pogo pin is bent on SKT-QFN-55, quote 10 pcs PIN-POGO-38 by 2026-12-18",
    "Invoice INV-PH-2026-0012 total PHP 1,250.00, account 6100 salaries, call 0917-123-4567",
    "SSS contributions for 2026 are due; tin plating on lot 20261205",
    "Order 1234567890123 shipped; serial TH-1824-1435132; PO-PH-2026-0012 delayed to December 18, 2026",
])
def test_ai11_redact_leaves_business_text_alone(text):
    assert redact(text) == (text, 0)


def test_ai11_structured_and_complete_send_redacted_text(cap):
    ref = f"t-{uuid.uuid4().hex[:8]}"
    run(llm.structured("categorize", f"Context: {SENSITIVE}", f"Body: {SENSITIVE}", {"type": "object"}, ref=ref))
    sent = cap.seen[-1]
    for s in SECRETS:
        assert s not in sent["prompt"] and s not in sent["system"]
    assert _usage_row(ref)["redactions"] == 18
    ref2 = f"t-{uuid.uuid4().hex[:8]}"
    run(llm.complete("draft", "You write replies.", f"Reply to: {SENSITIVE}", ref=ref2))
    assert all(s not in cap.seen[-1]["prompt"] for s in SECRETS)
    assert _usage_row(ref2)["redactions"] == 9


def test_ai11_tool_call_messages_redacted_without_touching_the_callers_copy(cap):
    messages = [
        {"role": "user", "content": f"My card is 4111 1111 1111 1111 and TIN 123-456-789-000"},
        {"role": "assistant", "content": [{"type": "tool_use", "id": "toolu_1", "name": "lookup",
                                           "input": {"note": "password: hunter2!!"}}]},
        {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "toolu_1",
                                      "content": "Bank account no. 0012 3456 7890"}]},
    ]
    original = copy.deepcopy(messages)
    ref = f"t-{uuid.uuid4().hex[:8]}"
    run(llm.tool_call("support", "agent", messages, [], ref=ref))
    sent = repr(cap.seen[-1]["messages"])
    for s in ("4111 1111 1111 1111", "123-456-789-000", "hunter2", "0012 3456 7890"):
        assert s not in sent
    assert "toolu_1" in sent and "'role': 'assistant'" in sent  # structure and ids survive
    assert messages == original
    assert _usage_row(ref)["redactions"] == 4


def test_ai11_rule_can_turn_redaction_off(cap, monkeypatch):
    from app import rules
    monkeypatch.setitem(rules._cache, llm.REDACTION_RULE, (time.monotonic() + 3600, {"enabled": False}))
    ref = f"t-{uuid.uuid4().hex[:8]}"
    run(llm.complete("draft", "sys", f"TIN: 123-456-789-000", ref=ref))
    assert "123-456-789-000" in cap.seen[-1]["prompt"]
    assert _usage_row(ref)["redactions"] == 0
    monkeypatch.setitem(rules._cache, llm.REDACTION_RULE, (time.monotonic() + 3600, {"enabled": True}))
    run(llm.complete("draft", "sys", f"TIN: 123-456-789-000", ref=ref + "b"))
    assert "123-456-789-000" not in cap.seen[-1]["prompt"]


def test_ai11_usage_summary_reports_redactions(cap):
    ref = f"t-{uuid.uuid4().hex[:8]}"
    run(llm.complete("ai11_summary_probe", "sys", "SSS 34-1234567-8", ref=ref))
    rows = run(llm.usage_summary(1))["rows"]
    assert any(r["task"] == "ai11_summary_probe" and r["redactions"] >= 1 for r in rows)


# QA final: card shapes win over gov-id shapes, natural-language secrets, Stripe-style keys, "my tin is ..."
@pytest.mark.parametrize("text,secret,label", [
    ("Card 4111-1111-1111-1111 please", "4111-1111-1111-1111", "card"),
    ("Card 4111 1111 1111 1111 please", "4111 1111 1111 1111", "card"),
    ("pay with 5555-5555-5555-4444", "5555-5555-5555-4444", "card"),
    ("my password is hunter2!", "hunter2", "secret"),
    ("the OTP is 482913", "482913", "secret"),
    ("client secret is abcDEF123xyz789", "abcDEF123xyz789", "secret"),
    ("our pin was 4821, thanks", "4821", "secret"),
    ("use sk_live_51HabcdefghijklmnopQRST to charge", "sk_live_51HabcdefghijklmnopQRST", "token"),
    ("pk_test_abcdefghijklmnop1234 in the app", "pk_test_abcdefghijklmnop1234", "token"),
    ("my tin is 123456789", "123456789", "gov_id"),
    ("SSS number is 34-1234567-8", "34-1234567-8", "gov_id"),
])
def test_ai11_redact_more_sensitive_wordings(text, secret, label):
    out, n = redact(text)
    assert n >= 1 and secret not in out and f"[REDACTED:{label}]" in out, out
    assert "-1111" not in out and "-4444" not in out, "a card is masked whole, never half"


@pytest.mark.parametrize("text", [
    "the password is required to sign in",
    "the token is expired, sign in again",
    "the secret is out: we ship on 2026-12-18",
    "SO-PH-2026-0001 and quote QT-PH-2026-0042 for SKU SKT-QFN-55 qty 12",
    "call +63 917 123 4567 or 0917-123-4567 before 2026-11-30",
    "total PHP 1,250,000.00 due 12/18/2026, ref 2026-11-30",
    "lot 20261205, serial TH-1824-1435132, PO-PH-2026-0012",
])
def test_ai11_redact_more_business_text_untouched(text):
    assert redact(text) == (text, 0)
