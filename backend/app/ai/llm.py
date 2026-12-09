"""Calls to the model go through here: usage is recorded per call (AI-10) and failures are counted and
alerted (TMS-12). A failed call returns None so the caller can route the work to a person instead.

AI-11: before any provider call, text in the system prompt, prompt and messages is redacted (`redact`): government
ids, bank account and card numbers, and passwords / tokens / keys are masked. On by default; the `ai_redaction` rule
turns it off. The number of masked values is stored on the call's `ai_usage` row (`redactions`). Images and PDFs
sent for reading (receipts) are not redacted: they go as they are, which is why receipt reading only sees receipts.
"""

import logging
import re
from datetime import timedelta
from typing import Any

from app.ai.provider import ProviderError, get_provider
from app.core.db import db
from app.core.ids import new_id, now
from app.core.notifications import notify

log = logging.getLogger(__name__)
REDACTION_RULE = "ai_redaction"
DEFAULT_REDACTION = {"enabled": True}

# (label, pattern). Order matters: secrets first (their values may look like numbers), then labelled ids, then
# bare number shapes. Each match becomes [REDACTED:<label>] so the model still knows something was there.
_SECRET = r"(?:password|passwd|pwd|passcode|pin|otp|secret|client[_ -]?secret|api[_ -]?key|access[_ -]?token|token)"
_ID_LABEL = (r"(?:tin|tax\s+id(?:entification)?(?:\s+(?:no|number))?|sss|gsis|philhealth|pag-?ibig|hdmf|umid|crn|prn|"
             r"passport|driver'?s?\s+licen[cs]e|national\s+id|philsys|psn|ssn|social\s+security|nric|fin|"
             r"thai\s+id|tax\s+no|ein|itin)")
# "password is hunter2!": the value after "is" must look like a secret (a digit or symbol, or 16+ characters), so
# business wording like "the password is required" or "the token is expired" stays readable
_SECRET_IS_VALUE = r"(?=\S*[\d!@#$%^&*_+=?~|\\/<>])\S{3,}|[^\s.,;]{16,}"
_SECRETS: list[tuple[str, re.Pattern]] = [
    ("secret", re.compile(rf"(?i)\b({_SECRET})(\s*[=:]\s*)(\"[^\"]+\"|'[^']+'|\S+)")),
    ("secret", re.compile(rf"(?i)\b({_SECRET})(\s+(?:is|was|are)\s*:?\s+)(\"[^\"]+\"|'[^']+'|(?:{_SECRET_IS_VALUE}))")),
    ("token", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]{16,}=*")),
    ("token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]*")),  # JWT
    # API keys: Anthropic sk-ant-..., Stripe sk_live_/pk_test_/rk_live_..., webhook secrets whsec_...
    ("token", re.compile(r"\b(?:sk|pk|rk|whsec)[-_][A-Za-z0-9_-]{16,}")),
]
_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("gov_id", re.compile(rf"(?i)\b({_ID_LABEL})(\s*(?:no\.?|number|#)?\s*(?:is\s+|[:#]\s*)?)((?-i:[A-Z]?)\d[\d -]{{4,20}}\d(?-i:[A-Z]?))\b")),
    ("bank_account", re.compile(r"(?i)\b((?:bank\s+)?(?:account|acct|a/c|iban)(?:\s+(?:no\.?|number|#))?\s*[:#]?\s*)"
                                r"([0-9][0-9 -]{6,30}[0-9])")),
    ("iban", re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b")),
    ("tin", re.compile(r"\b\d{3}-\d{3}-\d{3}(?:-\d{3,5})?\b")),  # PH TIN
    ("sss", re.compile(r"\b\d{2}-\d{7}-\d\b")),  # PH SSS
    ("philhealth", re.compile(r"\b\d{2}-\d{9}-\d\b")),
    ("pagibig", re.compile(r"\b\d{4}-\d{4}-\d{4}\b")),
    ("ssn", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),  # US SSN
]
_CARD = re.compile(r"(?<![\d-])(?:\d[ -]?){12,18}\d(?![\d-])")


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def redact(text: str) -> tuple[str, int]:
    """Mask sensitive values in free text. Returns (text, how many values were masked)."""
    if not text:
        return text, 0
    count = 0

    def sub(label: str):
        def repl(m: re.Match) -> str:
            nonlocal count
            count += 1
            # labelled patterns keep their label ("TIN: ") so the sentence still reads; the value goes
            return f"{''.join(m.groups()[:-1])}[REDACTED:{label}]" if m.groups() else f"[REDACTED:{label}]"
        return repl

    def card(m: re.Match) -> str:
        nonlocal count
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn(digits):
            count += 1
            return "[REDACTED:card]"
        return m.group(0)

    for label, rx in _SECRETS:
        text = rx.sub(sub(label), text)
    # cards before the bare id shapes: "4111-1111-1111-1111" would otherwise half-match the Pag-IBIG shape
    text = _CARD.sub(card, text)
    for label, rx in _PATTERNS:
        text = rx.sub(sub(label), text)
    return text, count


_SKIP_KEYS = {"type", "role", "id", "tool_use_id", "name", "media_type", "data"}  # structure, ids, base64 payloads


def redact_value(value: Any) -> tuple[Any, int]:
    """Redact every free-text string inside a message structure (returns a new structure; the input is untouched)."""
    if isinstance(value, str):
        return redact(value)
    if isinstance(value, list):
        out, n = [], 0
        for v in value:
            r, k = redact_value(v)
            out.append(r)
            n += k
        return out, n
    if isinstance(value, dict):
        out, n = {}, 0
        for key, v in value.items():
            if key in _SKIP_KEYS:
                out[key] = v
                continue
            r, k = redact_value(v)
            out[key] = r
            n += k
        return out, n
    return value, 0


async def redaction_enabled() -> bool:
    from app.rules import get
    cfg = await get(REDACTION_RULE, DEFAULT_REDACTION) or {}
    return cfg.get("enabled", True) is not False


async def _protect(*parts: Any) -> tuple[list[Any], int]:
    if not await redaction_enabled():
        return list(parts), 0
    out, n = [], 0
    for p in parts:
        r, k = redact_value(p)
        out.append(r)
        n += k
    return out, n


FAILURE_ALERT_COUNT = 3  # failures in FAILURE_WINDOW before admins are alerted
FAILURE_WINDOW = timedelta(minutes=15)


async def _record(task: str, res: dict | None, *, company_id: str | None, ref: str | None, error: str | None = None,
                  redactions: int = 0, hops: list[dict] | None = None):
    """One ai_usage row per call. With routing (P14E) `provider` is the one that answered (or the last one tried
    when all failed) and `hops` lists the providers that failed first, each {provider, error}."""
    p = get_provider()
    usage = (res or {}).get("usage") or {}
    hops = hops if hops is not None else (res or {}).get("hops") or []
    provider = (res or {}).get("provider") or (hops[-1]["provider"] if hops else p.name)
    await db.ai_usage.insert_one({
        "_id": new_id("aiu"), "task": task, "provider": provider, "hops": hops, "fallbacks": len(hops) if res else max(len(hops) - 1, 0),
        "category": (res or {}).get("category"),
        "model": (res or {}).get("model", getattr(p, "model", None)),
        "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
        "ok": error is None, "error": error, "company_id": company_id, "ref": ref, "redactions": redactions, "at": now(),
    })


async def record_failure(source: str, error: str, context: dict | None = None):
    """Processing or sign-in failure (model, Graph, webhook). Alerts super admins when they pile up."""
    await db.ai_failures.insert_one({"_id": new_id("aif"), "source": source, "error": error, "context": context or {},
                                     "at": now()})
    recent = await db.ai_failures.count_documents({"source": source, "at": {"$gte": now() - FAILURE_WINDOW}})
    if recent == FAILURE_ALERT_COUNT:
        await notify(title=f"Repeated failures: {source}", body=f"{recent} failures in 15 minutes. Last: {error}",
                     tier="urgent", roles=["super_admin"], link="/admin/ai", entity="ai_failure")


async def structured(task: str, system: str, prompt: str, schema: dict, *, fast: bool = False,
                     company_id: str | None = None, ref: str | None = None,
                     images: list[dict] | None = None) -> dict | None:
    """images: optional [{"media_type", "data" (bytes)}] the model should look at (e.g. a receipt photo or PDF)."""
    (system, prompt), n = await _protect(system, prompt)
    try:
        extra = {"images": images} if images else {}
        res = await get_provider().structured(task, system, prompt, schema, fast=fast, **extra)
    except ProviderError as e:
        await _record(task, None, company_id=company_id, ref=ref, error=str(e), redactions=n, hops=getattr(e, "hops", None))
        await record_failure("model", str(e), {"task": task, "ref": ref})
        return None
    await _record(task, res, company_id=company_id, ref=ref, redactions=n)
    return res["data"]


async def complete(task: str, system: str, prompt: str, *, fast: bool = False, company_id: str | None = None,
                   ref: str | None = None) -> str | None:
    (system, prompt), n = await _protect(system, prompt)
    try:
        p = get_provider()
        res = await p.complete(system, prompt, fast=fast, **({"task": task} if getattr(p, "routed", False) else {}))
    except ProviderError as e:
        await _record(task, None, company_id=company_id, ref=ref, error=str(e), redactions=n, hops=getattr(e, "hops", None))
        await record_failure("model", str(e), {"task": task, "ref": ref})
        return None
    await _record(task, res, company_id=company_id, ref=ref, redactions=n)
    return res["text"]


async def tool_call(task: str, system: str, messages: list[dict], tools: list[dict], *,
                    company_id: str | None = None, ref: str | None = None) -> dict | None:
    (system, messages), n = await _protect(system, messages)
    try:
        res = await get_provider().tool_call(task, system, messages, tools)
    except ProviderError as e:
        await _record(task, None, company_id=company_id, ref=ref, error=str(e), redactions=n, hops=getattr(e, "hops", None))
        await record_failure("model", str(e), {"task": task, "ref": ref})
        return None
    await _record(task, res, company_id=company_id, ref=ref, redactions=n)
    return res


async def usage_summary(days: int = 30) -> dict:
    since = now() - timedelta(days=days)
    rows = [r async for r in db.ai_usage.aggregate([
        {"$match": {"at": {"$gte": since}}},
        {"$group": {"_id": {"task": "$task", "model": "$model"}, "calls": {"$sum": 1},
                    "failed": {"$sum": {"$cond": ["$ok", 0, 1]}},
                    "input_tokens": {"$sum": "$input_tokens"}, "output_tokens": {"$sum": "$output_tokens"},
                    "redactions": {"$sum": {"$ifNull": ["$redactions", 0]}}}},
        {"$sort": {"calls": -1}},
    ])]
    p = get_provider()
    return {"provider": p.name, "days": days, "providers": await _provider_summary(since),
            "rows": [{"task": r["_id"]["task"], "model": r["_id"]["model"], **{k: v for k, v in r.items() if k != "_id"}}
                     for r in rows]}


async def _provider_summary(since) -> list[dict]:
    """Per provider: calls it answered, calls that failed on it (including hops that then fell back), and calls it
    answered after another provider failed first (fallbacks)."""
    acc: dict[str, dict] = {}

    def row(key: str) -> dict:
        return acc.setdefault(key, {"provider": key, "calls": 0, "failed": 0, "fallbacks": 0,
                                    "input_tokens": 0, "output_tokens": 0})

    async for r in db.ai_usage.find({"at": {"$gte": since}}, {"provider": 1, "ok": 1, "hops": 1, "input_tokens": 1,
                                                              "output_tokens": 1}):
        for h in r.get("hops") or []:
            row(h["provider"])["failed"] += 1
        a = row(r.get("provider") or "mock")
        if r.get("ok", True):
            a["calls"] += 1
            a["input_tokens"] += r.get("input_tokens", 0)
            a["output_tokens"] += r.get("output_tokens", 0)
            if r.get("hops"):
                a["fallbacks"] += 1
        elif not r.get("hops"):  # a single-provider failure has no hop list
            a["failed"] += 1
    return sorted(acc.values(), key=lambda x: -(x["calls"] + x["failed"]))
