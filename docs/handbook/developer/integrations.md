# Integrations

Every external system sits behind an adapter in `backend/app/integrations/<x>/` with a mock and, where one exists, a live implementation, picked by an environment variable.

Rule: the mock is the default, so the whole platform runs with no outside account. Real adapters are meant to be proven on Bloom-owned sandboxes before client credentials exist. See `docs/CLIENT-BLOCKERS.md` for the inputs each one waits on.

## The hub and saved settings (P14D, P16B)

Control Room > Integrations (`modules/admin/integrations.py`, `/api/admin/integrations`) lists every adapter as a card with its mode, the settings it needs, **Save**, **Test**, setup steps and links, and a monitoring history.

- **Registry:** each adapter registers itself in `app/integrations/registrations.py` with a key, a mode function, `field(...)` entries (name, label, secret, choices, help, optional, read only, generate), steps and an async `check`. `app/core/integrations.py` times each check, stores it in `integration_checks` (30-day TTL), runs all checks on a schedule (default every 15 minutes), and alerts super admins once when a live connection fails twice in a row and again when it recovers (rule `integration_monitoring`, PLACEHOLDER). Core never imports modules; modules subscribe with `on_transition`.
- **Saved settings:** `app/core/settings_store.py` keeps values saved in the app in `integration_settings`. A name must be registered with `define()` first. Secret fields are encrypted with the field-encryption key and returned masked (first and last 4 characters); they never leave the server in full. A saved value wins over the environment variable of the same name. An in-memory snapshot is refreshed every 5 seconds and on each save, so a change is effective in seconds on every worker with no restart.
- **Rule for adapters:** read config with `get_setting(NAME, default)`, never `os.environ` directly, or the hub cannot change it.
- **Frontend values:** map tile address, Bloom embed addresses and the web push public key reach the browser after sign-in through `frontend/src/lib/runtimeConfig.js`, so they follow what an admin saved. The build-time `REACT_APP_*` values are only the starting point.
- **Web push:** `integrations/webpush/` signs pushes with VAPID keys; the hub card has **Generate keys**. Replacing the keys drops every existing subscription. Subscribe and unsubscribe routes are `/api/devices/web-push`.
- **Reverse geocoding (place names):** `integrations/geocode/` turns coordinates into an address for clock-ins, posts and visits. `GEOCODE_PROVIDER` is `nominatim` (default; OpenStreetMap, dev and demo only, one request a second, no bulk use), `google` (`GEOCODE_GOOGLE_KEY`), `mapbox` (`GEOCODE_MAPBOX_TOKEN`) or `off`. Results are cached by coordinates (about 25 m) for 90 days. Coordinates leave the system for the chosen provider.
- **AI providers:** Anthropic (`claude`), OpenAI, OpenCode and OpenRouter each have `*_API_KEY`, `*_MODEL` and `*_MODEL_FAST` settings (OpenAI, OpenCode and OpenRouter also `*_BASE_URL`); see [ai.md](ai.md).

## Status at a glance

| Integration | Package | Selector | Mock | Live |
|---|---|---|---|---|
| Microsoft 365 mail and Teams | `m365/` | `M365_MODE` (`mock` or `graph`) | yes (default) | `graph.py` written, unproven |
| Outbound email | `messaging/` | follows `M365_MODE` | writes `outbox` | Graph mail only |
| Mobile push | `push/` | `PUSH_MODE` (`mock` or `expo`) | writes `outbox` | Expo push service |
| Bloom (Engage, Connect) | `bloom/` | `BLOOM_MODE` (`mock` or `live`) | yes (default) | `live.py` raises until the API key exists |
| Banks | `banks/` | per bank account `api` field | `mock` | none (raises for others) |
| Couriers | `couriers/` | `COURIER_MODE` | `mock` | none (raises) |
| Market data | `market/` | feed key (`mock_public`) | yes | none (raises) |
| Machine data parsers | `machines/` | machine model | placeholder layouts | none |
| Payroll tools | `payroll_tools/` | `parallel_run` rule `tool` | `mock` | none (raises) |
| BSP FX rates | `fx/` | `FX_SOURCE` (`mock` or `bsp`) | yes (default) | `bsp.py` raises, endpoint unconfirmed |
| Speech to text | `ai/transcribe.py` | `TRANSCRIBE_PROVIDER` | yes | none chosen |
| Existing systems sync | `existing_data/` | source registry | none registered | none |
| AI models | `ai/provider.py`, `ai/router.py` | `AI_PROVIDER` (`mock`, `claude`, `auto`) and the `ai_routing` rule | yes (default) | Anthropic, OpenAI, OpenCode, OpenRouter; none proven against a real key here |
| Web push | `webpush/` | VAPID keys saved in the hub | no mock; off until keys exist | pywebpush send, unproven on a real device here |
| Place names | `geocode/` | `GEOCODE_PROVIDER` | `off` or the cache | Nominatim (dev only), Google, Mapbox |
| Outbound email | `smtp.py` | `EMAIL_MODE` and `SMTP_*` | writes `outbox` | SMTP |

## Microsoft 365 (COM-01, TMS-02, INT-01)

- `m365.mail()` and `m365.teams()` return the Graph or mock class by `M365_MODE`. Graph uses app-only client credentials: `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`, `GRAPH_MAILBOX`, `GRAPH_SUPPORT_USER`.
- The mock keeps mail and Teams in Mongo collections; `POST /api/comms/mock/inbound` and `/api/support/mock/inbound` exist only in mock mode (no UI buttons).
- Teams webhook: `POST /api/support/teams/webhook`, verified with `TEAMS_CLIENT_STATE`.

> **Warning** The Graph path is unproven. Run it on the Bloom M365 developer tenant first, then on JB Elite's tenant after admin consent.

## Bloom (MKT-01 to MKT-06)

- BloomEngage (outbound) and BloomConnect (inbound, WhatsApp) are Bloom products embedded in the Marketing tab (`REACT_APP_ENGAGE_EMBED_URL`, `REACT_APP_CONNECT_EMBED_URL`).
- Webhook: HMAC-SHA256 signature with `BLOOM_WEBHOOK_SECRET`, 5-minute timestamp window, `bloom_events` unique per event id (`marketing/sync.py`). Both modes verify signatures.
- Credits are a ledger with a run-out projection and one warning per month. Replies also enter the inbox as channel `bloomconnect`.

## Mobile push (MOB-04)

`messaging.send_push` writes one `outbox` row, then fans out to the user's `devices`. `PUSH_MODE=expo` posts to Expo in batches of 100 and drops tokens reported `DeviceNotRegistered`. `EXPO_ACCESS_TOKEN` is needed only when the Expo project enforces push security. APNs and FCM keys live in EAS. Push is best effort; the in-app notification is the record.

## Banks (INT-05)

Statement import (CSV, Excel, OFX) is the default path and works today. `get_bank(name)` is used only where a bank offers an API; only `mock` exists. The bank statement column layout is a placeholder.

## Couriers (INT-07)

`COURIER_MODE=mock` serves every carrier. Real tracking arrives by carrier email read by the AI (`carrier_tracking` action, `logistics/tracking.from_message`). A carrier "delivered" always goes to a person because it triggers invoicing. The hourly `courier_tracking_sweep` job refreshes open shipments.

## Market data (INT-09)

`market.get_source(key)` knows only `mock_public`. A licensed feed needs JB Elite's approval; `market/base.py` documents the contract (`MarketSource.fetch(since)`).

## Machine data (MAI-01, INT-08)

`machines.parse(model, filename, data)` picks one CSV parser per handler model (TH series today, `th_series.py`; synthetic generator `synth.py`; `samples/`). Unknown models raise `UnsupportedModel` and the API answers 422 naming supported models. Column layouts are PLACEHOLDER until real exports arrive (client input 6).

## Payroll tools (INT-06) and existing data (INT-03)

- During the parallel run the client's current payroll keeps paying; `get_tool(name).fetch_register(company_id, period)` or a CSV upload is compared with the platform's payslips. `mock` derives a register with small deliberate differences.
- `existing_data` defines the `SyncSource` protocol and a nightly `existing_data_sync` job. No source is registered yet (client input 4).

## FX rates (PLT-05)

`FX_SOURCE=mock` by default. `bsp` raises `NotImplementedError` until the BSP endpoint is confirmed; the `fx_rates` job then keeps the last known rate.

## Transcription (SAL-08)

`ai/transcribe.py` returns a mock transcript unless a provider is chosen (`TRANSCRIBE_PROVIDER`; any non-mock value is unconfirmed, none implemented).

## Adding an adapter

1. Create `integrations/<name>/` with `base.py` (a `Protocol` or ABC), `mock.py` and, when ready, the live class.
2. Add a factory `get_x()` that reads one env var and lazy-imports the live class.
3. Make the mock deterministic so tests are stable, and keep it the default.
4. Register it in `app/integrations/registrations.py` so it gets a hub card (fields, steps, a check that only reads), read its config through `get_setting`, log what the live path needs in `docs/CLIENT-BLOCKERS.md`, and add its names to `backend/.env.example` and [env-vars.md](env-vars.md).
5. Webhook routes are public: add a shared-secret or HMAC check and an entry in the allow-list in `tests/test_security.py`.
