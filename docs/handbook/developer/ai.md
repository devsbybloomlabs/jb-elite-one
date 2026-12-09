# AI

How every AI feature is wired: the gateway that decides who acts, `llm.py` that talks to the model, the mock provider, review queues, citations and data protection.

Code lives in `backend/app/ai/`. Source docs: `docs/ai-data-protection.md` (AI-10, AI-11), `docs/feasibility-report.md`.

## Layers

```mermaid
flowchart LR
  M[Module code] -->|llm.structured, complete, tool_call| L[ai/llm.py<br/>redact, log usage]
  L --> P[ai/provider.py<br/>Claude or mock]
  M -->|gateway.decide| G[ai/gateway.py<br/>matrix, threshold]
  G -->|auto| M
  G -->|review| Q[(ai_reviews)]
  Q -->|resolve| R[on_resolved callback]
  P --> API[api.anthropic.com]
```

| File | Role |
|---|---|
| `ai/provider.py` | `get_provider()` returns `ClaudeProvider`, `MockProvider` or the routed provider; `ProviderError` messages are safe to show |
| `ai/router.py` | Multi-provider routing and fallback (P14E): the `ai_routing` rule, `RoutedProvider`, `provider_status()` and `test_provider()` for the hub |
| `ai/openai_provider.py` | OpenAI-compatible adapter used for OpenAI, OpenCode and OpenRouter |
| `ai/agent/` | JB AI agent: `catalog.py` (tools built from API routes, `DENY` list), `executor.py`, `planner.py` (mock planner), `service.py` |
| `modules/ai/agent.py` | `/api/ai/agent/chat`, `/actions/{id}/confirm`, `/actions/{id}/cancel`, `/tools`, `/sessions` |
| `ai/llm.py` | The only entry for model calls: `structured`, `complete`, `tool_call`; redaction; `ai_usage` and `ai_failures` rows; `usage_summary` |
| `ai/gateway.py` | `decide(action, confidence=, proposed=, ...)`, the automation matrix, `ALWAYS_HUMAN`, `@on_resolved(action)` |
| `ai/safety.py` | `injection_signals` and `untrusted()` wrapper (`<untrusted_content>`) |
| `ai/transcribe.py` | Visit audio transcription (`TRANSCRIBE_PROVIDER`, mock) |
| `ai/mock_*.py` | Deterministic keyword rules for tests, seeds and demos |
| `modules/ai/router.py` | `/api/ai/reviews`, `/reviews/{id}/resolve`, `/decide`, `/always-human` |

## Providers and routing (P14E)

- `AI_PROVIDER` is `mock` (never calls the network; tests and CI), `claude` (Anthropic) or `auto` (route across every provider that has a key). Providers: `claude`, `openai`, `opencode` (OpenAI-compatible endpoint), `openrouter`, `mock`. Keys and models are saved in Control Room > Integrations ([integrations.md](integrations.md)).
- The `ai_routing` rule (PLACEHOLDER, Rules) lists per category (`chat`, `classify`, `extract`, `reasoning`, `forecast`, `code`, `vision`) the providers to try in order; `:fast` after a key uses that provider's fast model, for example `openai:fast`. Providers with no credential are skipped. When one fails or times out the next answers, and each failed hop is written on the `ai_usage` row (`hops`). `task_categories` in the rule maps each named task to a category; add new tasks there. When nothing is configured the mock answers.
- Which provider answered and how often a fallback was needed show in Control Room > AI usage. Not confirmed here: a run of any live provider end to end (no keys on this machine).
- Selfie check (P18C): task `clockin_face_check` (category `vision`) compares a clock-in photo with the profile photo; doubtful results go to the AI review queue and never block the clock-in. Rule `clockin_face_check` is PLACEHOLDER. Morning brief (`activity/brief.py`) uses task `morning_brief` after building facts deterministically.

## The JB AI agent

JB AI (the assistant formerly named Ace; frontend files still `pages/assistant/Ace*.jsx`) reaches every feature through tools built from the API routes (`ai/agent/catalog.py`). Tools run in process as the signed-in user, so RBAC applies exactly as in the UI. Reads run at once. Every write is held as an action card until the person presses **Confirm** (`/api/ai/agent/actions/{id}/confirm`; unconfirmed ones expire after an hour) and is recorded in the audit trail under the person. `DENY` in `catalog.py` lists routes it can never call: sign-in and secrets, the portal and public routes, devices, webhooks and mock simulators, admin writes, user and audit routes, imports, downloads, AI configuration, AI review and approval decisions, money movement and the books, payroll and commission runs, cash movement and stock adjustments. When you add a route that moves money or touches security, check it is denied. The mock planner understands common requests, so the page works with no key.

## Mock vs Claude

- `AI_PROVIDER=claude` plus a credential (`ANTHROPIC_API_KEY`, or the SDK-style `ANTHROPIC_AUTH_TOKEN` or `ANTHROPIC_PROFILE`) selects Claude. Anything else, or a missing key, logs a warning and uses the mock.
- Models: `AI_MODEL` (drafting, agent turns, advice) and `AI_MODEL_FAST` (sorting, extraction). Code defaults name an Opus and a Haiku model (`ai/provider.py`). `AI_FALLBACKS` controls server-side fallback (`off` disables it).
- Tests and seeds assume the mock. Never write a test that needs the live model.

> **Warning** Whether `ClaudeProvider` has run against a real key end to end on staging is unconfirmed (the client account is pending, input 7). Re-run `tests/test_ai_protection.py` and a smoke test once the key is set.

## The gateway

`decide()` returns `{"outcome": "auto" | "review", ...}`. It goes to a person when any of these is true:

1. `require_review` was passed (sensitive reply, suspected injection).
2. The action is in `ALWAYS_HUMAN` (pricing exception, discount above limit, new commercial commitment, payment, journal adjustment), or its matrix mode is `human_required`.
3. `within_rulebook` is false.
4. Confidence is missing or below the threshold (default 0.8, rule `ai_confidence_threshold`, optional per-action threshold).

A review row goes to `ai_reviews`, assigned to a named person for the matrix `route_to_role`, with a notification (`urgent` for always-human actions). Every outcome is audited as the AI actor. The matrix is data (rule `automation_matrix`, editable in Super Admin); the always-human rows are locked.

To add an AI action:

1. Add it to `DEFAULT_MATRIX` in `ai/gateway.py` with a label, mode and `route_to_role`.
2. Call `llm.structured(...)` for the proposal, then `gateway.decide("<action>", ...)`.
3. On `auto`, do the side effect. On `review`, register `@gateway.on_resolved("<action>")` to do it when a person approves.
4. Return `sources` with the answer (below). The AI acts as `common.AI_USER`.

## Citations

Every AI answer, brief or diagnosis returns `sources: [{type, id, label, link}]` pointing at real records.

- CEO "Ask the AI" (`dashboard/advisor.py`) builds a facts block where each record carries a `[type:id]` tag and only returns sources whose tag appears in it. It falls back to the v1 keyword answer if the model is unavailable.
- Research briefs that cite anything outside their facts go to review.
- Help answers cite `doc` sources: `{type: "doc", id: "<guide>#<anchor>", link: "/help/<guide>#<anchor>"}`.

## Help ask (SUP-04)

`modules/help` loads staff guides from `backend/app/modules/help/guides/*.md` (and `img/`) at startup, so restart after editing one. Guides sit inside `backend/` because Emergent deploys only `backend/` and `frontend/`. Search scores sections; below `MIN_SCORE` the answer says it does not know instead of guessing. Answers use the `help_answer` task.

## Safety against prompt injection

- Outside text (email, Teams, portal, visit notes) is wrapped with `safety.untrusted()` and the system prompt adds `UNTRUSTED_RULE`.
- `injection_signals` collapses whitespace first, so spacing cannot hide a phrase (test `test_qa2_tms12...` in `tests/test_support.py`). A hit forces a human review.

## Data protection (AI-11) and usage (AI-10)

- `llm._protect` runs `redact` over the system prompt, prompt and every text in tool messages before the provider call: labelled government ids, PH id shapes, bank accounts, Luhn-valid card numbers, secrets and JWTs become `[REDACTED:<kind>]`. On by default; rule `ai_redaction` can turn it off for troubleshooting.
- Never sent: passwords, MFA secrets, JWTs, encrypted HR fields, per-employee payroll. Receipt images and PDFs are sent as is (a receipt can show a TIN, which is why only receipts are read this way).
- Names, addresses and email addresses are not masked. Pattern matching is defence in depth; the provider terms (no training on API data) are the main control.
- Each call writes an `ai_usage` row (task, model, tokens, ok or failed, `redactions`, company, ref). Super Admin "AI usage" (`GET /api/comms/ai-usage?days=30`) summarises it. Three failures in 15 minutes alert admins.
- Billing is on JB Elite's own Anthropic account; Bloom does not resell usage.

## Task names

`categorize_message`, `rfq_extract`, `supplier_update_extract`, `draft_reply`, `support_turn`, `visit_minutes`, `receipt_ocr`, `receipt_validation`, `ticket_triage`, `machine_diagnosis`, `carrier_email`, `finance_insights`, `collection_reminder`, `forecast_shortfall`, `competitor_extract`, `market_brief`, `comparison_summary`, `management_advice`, `help_answer`, `agent_chat`, `morning_brief`, `clockin_face_check`. The full table of what each sends is in `docs/ai-data-protection.md`.
