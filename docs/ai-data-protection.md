# AI data protection (AI-11) and AI usage billing (AI-10)

Scope (Annex B-1): AI-11 "AI providers used under enterprise terms that do not train on JB Elite's data";
AI-10 "AI usage billing" (runs on JB Elite's own provider account).

## Provider

| | |
|---|---|
| Provider | Anthropic, Claude API (Messages API), adapter `backend/app/ai/provider.py` (`ClaudeProvider`) |
| Switch | `AI_PROVIDER=claude` plus `ANTHROPIC_API_KEY`. Without a key the app runs a deterministic mock and nothing leaves the server |
| Models | `AI_MODEL` (main: drafting, agent turns, advice) and `AI_MODEL_FAST` (sorting, extraction) |
| Terms | Anthropic's Commercial Terms of Service apply to API use: by default Anthropic does not train its models on API inputs or outputs. JB Elite's own account means JB Elite is the customer under those terms |
| Retention | API inputs and outputs are kept for a limited period for abuse monitoring and then deleted (Anthropic's published API retention policy; confirm the current period when the account is opened). Zero data retention (ZDR) is available from Anthropic for eligible organisations on request. JB Elite can ask for it when opening the account |
| Transport | HTTPS to `api.anthropic.com` only. No other AI vendor is called |

To confirm with the client when the account is opened (client input 7): the account is under JB Elite's legal entity
and billing, the Commercial Terms (not consumer terms) apply, and whether to request ZDR.

## What the system sends, per AI feature

Every model call goes through `backend/app/ai/llm.py` (`structured`, `complete`, `tool_call`). The table lists what is
in the prompt. Records are cited back by id; whole databases are never sent.

| Task (usage log name) | Feature | Data in the prompt |
|---|---|---|
| `categorize_message`, `rfq_extract`, `supplier_update_extract` | COM-02/03/08 inbox | One email: sender type, subject, body |
| `draft_reply` | COM-06 | The email, matched customer name, quote lines |
| `support_turn` | TMS (Teams agent) | The Teams conversation, tool results (order status, ticket status) for the verified contact's own customer |
| `visit_minutes` | SAL-08 | The visit transcript or notes, customer name |
| `receipt_ocr`, `receipt_validation` | EXP-01/02 | The receipt image or PDF (sent as is), the claim fields |
| `ticket_triage` | SVC AI | Ticket subject and description, machine model, similar past tickets |
| `machine_diagnosis` | AI-07 | Machine log excerpt (alarm codes, counters), model, recent tickets |
| `carrier_email` | INT-07 | One carrier email |
| `finance_insights` | AI-05 | Aggregated figures (budget vs actual per account, cash, overdue totals), not transactions |
| `collection_reminder` | FIN-03 | Customer name, invoice numbers, amounts, due dates |
| `forecast_shortfall` | AI-04 | Forecast totals, target gap, top deals |
| `competitor_extract`, `market_brief`, `comparison_summary` | AI-08/09 | Visit notes or news text, product specs |
| `management_advice` | AI-01/03 | Dashboard figures and the CEO's question |
| `help_answer` | SUP-04 | Help-centre sections and the user's question |

Never sent: passwords or password hashes, MFA secrets, JWTs, encrypted HR fields (government ids and bank details
are stored encrypted and are not part of any AI prompt), payroll amounts per employee.

## Redaction before every call

`backend/app/ai/llm.py` runs `redact` over the system prompt, the prompt and every text inside tool-call messages
before the provider is called, so a value a person typed into an email, a Teams chat or a visit note is masked too.

| Masked | Examples | Shown to the model as |
|---|---|---|
| Government ids with a label | TIN, SSS, GSIS, PhilHealth, Pag-IBIG/HDMF, UMID, PhilSys, passport, driver's licence, SSN, NRIC/FIN, Thai ID | `TIN: [REDACTED:gov_id]` |
| PH id number shapes without a label | `123-456-789-000` (TIN), `34-1234567-8` (SSS), `12-345678901-2` (PhilHealth), `1234-5678-9012` (Pag-IBIG), US SSN | `[REDACTED:tin]` etc. |
| Bank accounts | "account no. 0012 3456 7890", IBAN | `account no. [REDACTED:bank_account]` |
| Card numbers | 13 to 19 digits that pass the Luhn check | `[REDACTED:card]` |
| Secrets | `password: ...`, `pin=...`, `api_key=...`, `token: ...`, `Bearer ...`, JWTs, `sk-...` keys | `password: [REDACTED:secret]` |

- On by default. The `ai_redaction` rule (Super Admin > Rules, category AI) turns it off (`{"enabled": false}`),
  for troubleshooting only.
- Each call's row in `ai_usage` records `redactions` (how many values were masked); the AI usage summary sums them
  per task.
- Business text is left alone on purpose: SKUs, document numbers (`PO-PH-2026-0012`), dates, amounts, 4-digit
  account codes and phone numbers pass through. Tests in `tests/test_ai_protection.py` cover both sides.
- Limits: images and PDFs (receipt reading) are sent as they are; a receipt can show a TIN, which is why only
  receipts are read this way. Names, addresses and email addresses are not masked (the features need them).
  Pattern matching cannot catch every free-form way of writing a number; the provider terms above are the main
  control, redaction is defence in depth.

Tests: `tests/test_ai_protection.py` (a capturing provider asserts the provider receives redacted text for
`structured`, `complete` and `tool_call`, the caller's messages are not changed, the rule switch works and the usage
row carries the count).

## AI usage billing (AI-10)

- Billing is on JB Elite's own Anthropic account: the client creates the account, adds a payment method, creates an
  API key and sets it as `ANTHROPIC_API_KEY` on the backend (with `AI_PROVIDER=claude`). Anthropic invoices JB Elite
  directly for tokens used; Bloom does not resell or mark up usage.
- In the app: every call writes a row to `ai_usage` (task, model, input and output tokens, ok/failed, redactions,
  company, record ref). Super Admin > AI usage (`GET /api/comms/ai-usage?days=30`, `llm.usage_summary`) shows calls,
  failures and tokens per task and model, so the client can match it against Anthropic's console.
- Spend limits and alerts are set in the Anthropic console on the client's account (monthly limit per workspace).

## Still pending

| Item | Owner | Blocks |
|---|---|---|
| Anthropic account under JB Elite's entity and billing, API key set on staging and production (client input 7) | Client | AI-10 live billing, real AI answers (today the mock answers) |
| Confirm Commercial Terms apply and decide on zero data retention | Client with Anthropic | AI-11 sign-off |
| Spend limit on the account | Client | Cost control |
| Re-run `tests/test_ai_protection.py` and a short live smoke test once the key is set | Bloom | AI-11 sign-off |
