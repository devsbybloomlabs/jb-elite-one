# Backend

FastAPI app in `backend/`: folder layout, the conventions every module follows, how to add a module, and the seams between modules.

Entry points: `backend/server.py` (`app = create_app()`), `backend/app/main.py` (lifespan, middleware, all `include_router` calls) and `backend/version.py` (`RELEASE`). Run it with the command in [local-setup.md](local-setup.md).

## Layout

| Path | Holds |
|---|---|
| `app/core/` | `config`, `db` (Motor, `register_indexes`), `auth` and `security` (JWT, bcrypt, Fernet), `rbac`, `audit`, `approvals`, `money`, `fx`, `dates`, `seq`, `files`, `export`, `jobs`, `notifications`, `idempotency`, `headers`, `startup_checks` |
| `app/rules/` | Rules engine (`__init__.py`) and the authority matrix (`authority.py`); see [jobs-and-rules.md](jobs-and-rules.md) |
| `app/ai/` | `gateway`, `llm`, `provider`, `safety`, `transcribe`, deterministic mocks; see [ai.md](ai.md) |
| `app/modules/<name>/` | One folder per business area, usually `router.py` plus service files |
| `app/modules/common.py` | Shared helpers: `out`, `search`, `get_scoped`, `page`, `actor`, `ensure_company`, `PhpConverter`, `pct`, `company_currency`, `AI_USER` |
| `app/modules/indexes.py` | Index definitions for P1 to P4 collections |
| `app/integrations/<x>/` | Adapters; see [integrations.md](integrations.md) |
| `app/seed/` | Deterministic synthetic data, one file per phase; `seed_all` in `__init__.py` |
| `app/importers/` | Excel and CSV import engine and schemas (templates in `templates/import/`) |
| `scripts/` | `backup.sh`, `restore.sh`, `verify_restore.py`, `reset_*.py`, `make_import_templates.py` |

Tests live in the repo root `tests/`, not in `backend/` ([testing.md](testing.md)).

> **Warning** `app/core` never imports `app/modules`. A module that needs indexes registers them with `core/db.register_indexes` (or owns an `ensure_indexes` called from `modules/indexes.py`).

## Conventions

- **Auth.** Staff routes depend on `current_user` (`core/auth.py`); customers use `portal_user` (also in `core/auth.py`; login lockout is `check_login_lock` there and is shared by both). Staff routes reject customer tokens and the reverse. `tests/test_security.py` walks every route and fails on an unlisted public one.
- **Permissions.** `require(module, action)` from `core/rbac.py`. Actions are `view create edit approve delete export`; roles hold `{module: [actions]}` and `*` is a wildcard. A module can also be switched off per environment (feature flags).
- **Scope.** List queries add `scope_filter(user)`; single records use `common.get_scoped`.
- **Money** is integer minor units plus currency. **Dates** use `core/dates.local_today()`.
- **Writes** call `audit.log(user, action, entity, id, before=, after=, reason=)`.
- **Races.** A state change that moves money or stock is one conditional `update_one`, not read then write.

## Adding a module

1. Create `app/modules/<name>/router.py` with `router = APIRouter(prefix="/<name>")` and import it in `app/main.py` (add to `include_router`).
2. Guard every route with `Depends(require("<module>", "<action>"))`. A new RBAC module also needs an entry in `core/rbac.MODULES`, role permissions in `app/seed/roles.py` and a sidebar entry in `frontend/src/components/layout/nav.js`.
3. Call `audit.log` on every write.
4. Lists that should download as CSV or Excel register a dataset: `export.register(Dataset(name, label, collection, module, columns, scoped=True, user_filter=...))` (`core/export.py`).
5. Sign-off flows: `approvals.request(doc_type=..., doc_id=..., requester=user, amount_minor=...)` and a `@approvals.on_decided("<doc_type>")` handler. Add the doc type to `DOC_TYPES` and `DEFAULT_MATRIX` in `rules/authority.py`. By default the requester's own tier is skipped (`skip_own_role`); `decide` is atomic per step, so a second concurrent decision gets 409.
6. AI actions: `gateway.decide("<action>", confidence=..., proposed=..., summary=...)`, with side effects in `@gateway.on_resolved("<action>")`. Add the action to `DEFAULT_MATRIX` in `ai/gateway.py`. Model calls go only through `ai/llm.py`. See [ai.md](ai.md).
7. Document numbers: `await seq.next_number("QT", company_id)` gives `QT-PH-2026-0001` from an atomic counter.
8. Files: `core/files.save(upload, user=, module=, entity=, entity_id=, kind=)` stores in GridFS (type allow-list, image magic bytes, 15 MB cap, 50 MB audio). Downloads need module access.
9. Stock changes only through `inventory/stock.py` (`reserve`, `release`, `consume`, `move`).
10. Books: journal entries only through `finance/ledger.post`. Other modules post through `finance/hooks.py` and read through `finance/queries.py`.
11. Jobs: `jobs.register(name, func, description=..., hour=..., minute=...)` at import time. See [jobs-and-rules.md](jobs-and-rules.md).
12. Rules: seed each tunable value as a rule (PLACEHOLDER until the client confirms) and read it with `await rules.get(key, default)`.
13. Add a test file in `tests/` and an E2E spec with feature IDs in titles ([testing.md](testing.md)).

## Module seams

Never import another module's router. Shared pieces live in service files:

| Seam | Used for |
|---|---|
| `sales/customers.insert_customer`, `set_pin_if_missing` | Creating customers, map pins from first check-in |
| `sales/pipeline.new_opportunity` | Opportunities from code (visits, portal, marketing, cross-sell) |
| `sales/quotations.create_draft` | RFQ email, PM parts quotes (`source.type = "pm"`) |
| `service/tickets.open_from_channel` | Tickets from Teams and portal |
| `support/tools.create_ticket` | Teams agent and portal tickets (`source="portal"`) |
| `logistics/orders.change_committed_date`, `set_status`, `supplier_update_arrived` | Order dates and status |
| `purchasing/service.apply_supplier_update` | Supplier email moves a PO date |
| `inventory/stock.tier` | Stock level tier |
| `kpi/router.department_dashboard` | Reused department dashboards |
| `finance/hooks.*` and `finance/queries.py` | Posting to and reading the books |
| `hr/inputs.queue` and `@inputs.on_status` | Payroll inputs from expenses and KPI |
| `intel/forecast.forecast_totals` | Forecast for the CEO view |
| `service/machine_ai.fleet_risk` | Fleet risk for the CEO view |
| `intel/competitors.opportunity_summary` | Competitor view of opportunities |
| `service/reports.digest_items(day)` | CEO daily digest |
| `logistics/tracking.view`, `tracking.from_message` | Portal tracking, carrier emails |
| `comms/inbox.automate` | Category automation after an email is sorted |

## Notable behaviours

- Idempotency: any POST, PUT, PATCH or DELETE with `Idempotency-Key` replays the first 2xx answer for 7 days. Never remove the middleware (`core/idempotency.py`).
- Webhooks are public routes that prove themselves: Graph `clientState` (`TEAMS_CLIENT_STATE`), Bloom HMAC (`BLOOM_WEBHOOK_SECRET`).
- Exports prefix text starting with `= + - @` with an apostrophe (formula injection guard).
- Money-moving approvals: `approvals.request` refuses a second pending chain for one document (409).
