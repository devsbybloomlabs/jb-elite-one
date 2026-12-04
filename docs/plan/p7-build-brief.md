# P7 build brief (Intelligence + full CEO view)

Read first: `CLAUDE.md` (project facts, traps, module rules), `docs/architecture.md`, the checklist in
`docs/plan/phase-07-intelligence-ceo.md`, and this brief. Scope rows (Annex B-1) are quoted per agent below.
Patterns to copy: `modules/field/insights.py` (SAL-12 targets + weighted pipeline), `modules/purchasing/receiving.py`
(`performance`, `lead_times`), `modules/finance/analyst.py` (facts block -> `llm.structured` -> figures copied, never
invented), `modules/service/*` (P6: module split, rules file, seed per agent), `modules/dashboard/router.py`.

## Ground rules
- **Ports:** backend **:8011**, frontend **:3011** (8001/3000 belong to another project; never touch them).
  API tests: `BACKEND_URL=http://localhost:8011 backend/.venv/bin/python -m pytest tests/<file>`.
  E2E: `cd e2e && E2E_API_URL=http://localhost:8011 E2E_WEB_URL=http://localhost:3011 DEMO_LOGIN=true npx playwright test <spec> --output=test-results-<you>`.
  The backend reloads on save. Do not start or kill servers. Do not run `yarn build` (disk).
- **File ownership is strict.** Each agent builds its slice full stack (backend, frontend, tests, spec). Only edit files
  you own (listed per agent). Need a change in someone else's file? Put it in your report.
- Never commit. The lead commits.
- Unknowns: assume or use the PLACEHOLDER rule the lead seeded (`modules/intel/rules.py`); list every assumption.
- Every route: `require(module, action)`; writes call `audit.log`; lists call `export.register`. Money in integer minor
  units; cross-currency roll-ups in PHP via `PhpConverter` (`modules/common.py`) or the dashboard `Php` helper.
  Datetimes UTC (`app.core.ids.now()`), dates `YYYY-MM-DD`. Company scoping with `scope_filter(user)`.
- State-claiming changes are **single conditional updates**; check `modified_count`.
- Model calls only through `app.ai.llm.structured/complete` (task name = the mock branch name); AI actions that change
  data go through `gateway.decide(action, ...)`. The mock must be deterministic; the lead pre-wired a mock dispatch for
  each P7 task to a function in **your own** mock file (`backend/app/ai/mock_p7_<slice>.py`) - fill those in.
- **Citations:** every AI answer or brief returns `sources: [{type, id, label, link}]` pointing at real records
  (`link` = frontend path, e.g. `/sales/opportunities/{id}`, `/service/tickets/{id}`). Answers built from a facts block
  that lists record IDs; the mock copies figures and IDs from the facts, never invents them.
- Seed: each agent fills `seed/p7_<slice>.py: async def seed(db)` (stub exists); rows carry `seed: "p7"`; **return True**
  once seeded. `seed/p7.py` (lead) reruns a slice on each backend start until it returns True, then marks it in
  `db.seed_runs {_id: "p7_<slice>"}`. To reseed your slice while building, delete that marker and your rows.
  `scripts/reset_p7.py` (lead) wipes P7 data. Tell the lead about any new collection so reset covers it.
  (Agent D has no seed slice; it reads everyone else's data.)
- Users: `ceo@`, `salesmgr@`, `rep.ph@`, `purchasing@`, `buyer@`, `logistics@`, `service@`, `fse.ph@`, `finance@`
  (`*@jbelite.demo`, password from `SEED_ADMIN_PASSWORD`; tests use `tests/conftest.py`).

## Foundation already in place (lead)
- RBAC module **`intel`** ("Intelligence") in `core/rbac.py` MODULES; grants via `P7_GRANTS` in `seed/roles.py`:
  sales_manager LEAD, sales_rep WORK, service_manager VIEW, purchasing_manager VIEW, ceo (all view).
- `modules/intel/router.py` mounts `forecast`, `crosssell`, `scorecards` (A) and `competitors`, `markets`, `briefs` (C)
  under `/api/intel`; `ensure_indexes` there. `modules/service/router.py` mounts `machine_ai` (B) under `/api/service`.
  `modules/purchasing/router.py` mounts `supplier_intel` (A) under `/api/purchasing`.
- Rules in `modules/intel/rules.py` (all PLACEHOLDER, editable in super admin):
  `forecast_policy` (stage probabilities, signal probability, AI switch threshold, cycle days, scenario factors,
  periods), `delay_buffer_policy` (PUR-04), `supplier_flag_policy` (PUR-07), `scorecard_criteria` (PUR-08, supplier +
  customer weights), `part_lifecycle` (MAI-04, expected days per spare SKU), `machine_thresholds` (MAI-02/06),
  `cross_sell_policy` (FCT-06), `market_feed` (INT-09 sources, all mock), `management_reports` (CEO-08 list).
- Gateway actions: `forecast_shortfall` (auto, sales_manager), `machine_diagnosis` (auto, service_manager),
  `market_brief` (auto, sales_manager), `management_advice` (auto, ceo). `competitor_extract` (auto, sales_manager).
- Mock dispatch in `ai/mock_rules.py`: tasks `forecast_shortfall` -> `mock_p7_forecast.shortfall`,
  `machine_diagnosis` -> `mock_p7_machines.diagnosis`, `carrier_email` -> `mock_p7_machines.carrier_email`,
  `competitor_extract` / `market_brief` / `comparison_summary` -> `mock_p7_intel.*`,
  `management_advice` -> `mock_p7_ceo.advice`. Stubs exist and raise `NotImplementedError`.
- Frontend: routes `/intel/*` -> `pages/intel/Intel.jsx` (tab shell, lead) with tab components you own;
  `/service/machines`, `/service/machines/:serial` -> `pages/service/Machines.jsx`, `MachineDetail.jsx` (B);
  Purchasing tab "Scorecards" -> `pages/purchasing/Scorecards.jsx` (A); nav entry `intel`.

## Shared data contract
- Product line = inventory item `category` (`handler`, `kit`, `spare`, ...). Supplier of a SKU = `inventory_items`
  supplier field (read `seed/p1.py` ITEMS; if not stored on the item, A adds a lookup helper `catalog.sku_info(sku)` in
  `modules/intel/catalog.py` and everyone imports it).
- Opportunity value split by line: `rfq.items` (sku, qty) priced from the price list; if absent, the whole value goes to
  line `unspecified`.
- Forecast signals from visits: `db.forecast_signals` (`items`, `period_start`, `value_minor`, `currency`, `rep`,
  `customer_code`, `status`).
- Installed equipment: `db.installed_equipment` (`serial_no`, `customer_code`, `company_id`, `model`, `install_date`,
  `warranty_end`, `replacement_date`).
- `modules/intel/forecast.py: async def forecast_totals(user, period_start, period_end, filters) -> {actual_minor,
  most_likely_minor, best_minor, worst_minor, target_minor}` is the seam D reads for CEO-02 "against target and AI
  forecast". `machine_ai.fleet_risk(scope) -> [{serial_no, customer_name, model, risk, reason}]` (B) and
  `competitors.opportunity_summary(scope) -> {accounts, units, top:[...]}` (C) are D's seams for CEO-04.
  `service/reports.digest_items(day, scope, limit)` and the visit minutes are D's seams for CEO-06.
  Build against these signatures; return safe empty values until your data exists.

## Agent A: forecasting + supplier intelligence
Scope: FCT-01 periods (weekly, monthly, quarterly, annual). FCT-02 dimensions (customer, product line, supplier,
salesperson, country). FCT-03 predicted PO timing and probability of closing. FCT-04 best / most likely / worst.
FCT-05 shortfalls against targets with recommended actions. FCT-06 cross-sell (equipment replacement, conversion kits,
spare parts, service contracts). FCT-07 self-updating from visit transcripts and new data, with accuracy tracked.
FCT-08 weighted pipeline first, AI model as closed-deal history grows. SAL-13 forecast views. PUR-04 supplier delay
pattern adds a buffer to customer ETAs. PUR-07 flag recurring delays and defective deliveries. PUR-08 supplier
scorecards (delivery, pricing, support) and customer scorecards using JB Elite's criteria (PLACEHOLDER).
- `GET /intel/forecast?period=week|month|quarter|year&start=&dimension=customer|product_line|supplier|rep|country&company_id=&country=`
  -> `{period, start, end, method, rows:[{key, label, actual_minor, weighted_minor, best_minor, worst_minor, target_minor|null,
  opportunities, signals}], totals, as_of}`. Actual = non-cancelled sales orders with `po_date` in range; pipeline =
  open opportunities with predicted PO date in range x probability; plus open visit forecast signals x
  `signal_probability`. Reps see their own rows only.
- `GET /intel/forecast/opportunities?...` -> per open opportunity `{id, number, title, customer, rep, stage, value_minor,
  probability, predicted_po_date, drivers[]}` (FCT-03). Method `weighted_pipeline` = stage probability; method
  `history` (when closed won+lost >= `ai_switch_min_closed`) = stage probability adjusted by the customer's and rep's
  win rates and deal age (drivers list each factor). Predicted date = `expected_close` or created + median cycle days.
- `GET /intel/forecast/method` -> `{method, closed_deals, threshold, accuracy_last_periods[]}` (FCT-08).
- `GET /intel/forecast/shortfalls?period=` -> per rep and per company: target, most likely, gap, and recommended actions
  (top open deals by expected value to push, cross-sell candidates, stale quotes to follow up), via
  `llm.structured("forecast_shortfall")` from a facts block; `POST /intel/forecast/shortfalls/actions`
  `{rep_id, actions:[...]}` -> creates tasks (copy the task insert in `modules/field/visits.py` ~L430) through
  `gateway.decide("forecast_shortfall")` (FCT-05).
- `GET /intel/cross-sell?type=replacement|kit|spares|contract&company_id=` -> candidates with reason and est. value;
  `POST /intel/cross-sell/{key}/opportunity` -> `pipeline.new_opportunity` (idempotent per candidate key) (FCT-06).
- Job `forecast_snapshot` (daily): stores `forecast_snapshots {period, start, dimension: "total"|company, most_likely,
  best, worst, method, at}`; `GET /intel/forecast/accuracy` compares closed periods' last snapshot to actuals (FCT-07).
  New visit signals and stage changes flow in automatically because the forecast is computed live.
- PUR-04: `modules/purchasing/supplier_intel.py: async def delay_buffer(supplier_code) -> {buffer_days, samples, p80}`
  from delivery history (recent-weighted; min samples from rule). Apply it in `logistics/orders.assess_risk`
  (predicted = supplier date + dispatch days + buffer) and show it in the customer ETA. `GET /purchasing/suppliers/{code}/delay-buffer`.
- PUR-07: job `supplier_performance_check` (weekly) flags suppliers over `supplier_flag_policy` (late deliveries in
  window, defective/rejected lines if receipts record them; if not, add optional `rejected_qty`/`defect_reason` on the
  receipt line and note it), stores `supplier_flags`, notifies purchasing_manager once per flag. `GET /purchasing/supplier-flags`.
- PUR-08: `GET /purchasing/scorecards` (supplier: delivery from on-time %, pricing from price trend vs list, support
  from flags/response; weights from `scorecard_criteria`) and `GET /intel/scorecards/customers` (payment from finance
  invoices days-to-pay, revenue, growth). Mark `placeholder: true`.
- Seed `seed/p7_forecast.py`: closed won/lost opportunity history (enough to show both methods: keep below the
  threshold by default, document how to cross it), forecast snapshots for 3 past months, one late supplier pattern.
- Frontend: `pages/intel/Forecast.jsx` (period, dimension, scenario columns, filters, export), `ForecastDeals.jsx`
  (probability table), `Shortfalls.jsx` (gap + actions + "Create tasks"), `CrossSell.jsx`, `pages/purchasing/Scorecards.jsx`
  (supplier scorecards, flags, delay buffers).
- Files A owns: `modules/intel/{forecast,crosssell,scorecards,catalog}.py`, `modules/purchasing/supplier_intel.py`,
  `modules/logistics/orders.py` (assess_risk buffer only), `ai/mock_p7_forecast.py`, `seed/p7_forecast.py`,
  `tests/test_forecast.py`, the frontend files above, `e2e/tests/forecast.spec.js`.

## Agent B: machine AI + data integrations
Scope: MAI-01 upload by USB or equipment interface with a parser per model. MAI-02 PPJ, jam, alarm and
recurring-failure analysis. MAI-03 likely root causes and signs of deterioration. MAI-04 parts lifecycle and failure
prediction improving as history builds. MAI-05 spare parts, PM, corrective actions, service contracts, upgrades.
MAI-06 remote diagnosis to cut unnecessary onsite visits. INT-07 carrier APIs or reading carrier emails.
INT-08 machine data file upload with a parser per model.
- Parsers: `app/integrations/machines/{__init__,base,th_series}.py` registry `parse(model, filename, bytes) ->
  [{at, uph, jams, alarms:[code], ppj, temp_c, ...}]`; one PLACEHOLDER CSV parser per seeded model (TH-5800, TH-3200,
  TH-9100) with documented columns; unknown model -> 422 naming the supported models (MAI-01, INT-08).
- `POST /service/machines/{serial}/data` multipart file -> stores the file (`core/files.py`) + `machine_logs` rows
  `{serial_no, upload_id, at, ...}`; `GET /service/machines?risk=&company_id=` fleet list; `GET /service/machines/{serial}`
  -> machine, uploads, latest metrics.
- `GET /service/machines/{serial}/analysis?days=` -> PPJ trend, jam rate, top alarms, recurring failures (alarm codes
  repeating, plus repeat tickets) (MAI-02).
- `POST /service/machines/{serial}/diagnosis` -> `{root_causes[{cause, evidence, confidence}], deterioration[],
  remote_fix_steps[], onsite_needed, sources[]}` via `llm.structured("machine_diagnosis")` + `gateway.decide`; optional
  `ticket_id` attaches it to the ticket (MAI-03, MAI-06).
- `GET /service/machines/{serial}/prediction` -> per wear part: last replaced (from `service_reports.parts_used`),
  expected life (rule `part_lifecycle`, blended with observed intervals once >= 3 replacements exist), predicted due
  date, risk (MAI-04).
- `GET /service/machines/{serial}/recommendations` -> spares, PM, corrective actions, contract (no active contract),
  upgrade (replacement date near) (MAI-05). `fleet_risk(scope)` seam for D.
- INT-07: `app/integrations/couriers/{base,mock}.py` `track(carrier, tracking_no) -> {status, events[], eta}`; job
  `courier_tracking_sweep` updates open shipments (`tracking_events`, `eta`, delivered -> existing delivery path, read
  `logistics/router.py`); carrier emails: `llm.structured("carrier_email")` reads inbox messages from carrier senders
  (hook from the comms pipeline only if a seam exists; otherwise `POST /logistics/shipments/{id}/tracking/parse-email`
  and note the hook for the lead). `GET /logistics/shipments/{id}/tracking`, `POST .../tracking/refresh`.
- Seed `seed/p7_machines.py`: logs for ~6 seeded serials (one deteriorating PPJ, one with a recurring alarm), sample
  CSV files in `backend/app/integrations/machines/samples/`.
- Frontend: `pages/service/Machines.jsx` (fleet + risk), `MachineDetail.jsx` (upload, analysis charts, diagnosis,
  prediction, recommendations), a tracking card component `pages/logistics/Tracking.jsx` (the lead mounts it).
- Files B owns: `modules/service/machine_ai.py`, `app/integrations/machines/*`, `app/integrations/couriers/*`,
  `modules/logistics/tracking.py` (new; lead mounts it), `ai/mock_p7_machines.py`, `seed/p7_machines.py`,
  `tests/test_machine_ai.py`, the frontend files above, `e2e/tests/machine-ai.spec.js`.

## Agent C: competitor and market intelligence
Scope: CMI-01 competitor equipment by customer, country, brand, model. CMI-02 changes in competitors' installed base
at each customer. CMI-03 technical feature and product comparison sheets, generated automatically. CMI-04 strengths,
weaknesses, pricing where available, equipment performance. CMI-05 factory expansions, investments, new technologies.
CMI-06 potential customers, untapped markets, estimated market potential. CMI-07 which competitor accounts and
products to target, with penetration plans, from visit intelligence, public sources and approved feeds.
AI-04 Market Research Analyst (competitor sheets, market potential, target accounts). INT-09 public sources plus any
licensed feed JB Elite approves (mock adapter only).
- `competitors {name, brands[], hq_country, strengths[], weaknesses[], pricing_notes, performance_notes}`;
  `competitor_equipment {customer_code, customer_name, company_id, country, competitor_id, brand, model, qty, status
  installed|removed, first_seen, last_seen, source manual|visit|feed, visit_id?}`; every add/remove/qty change appends
  `installed_base_events` (CMI-01/02). CRUD under `/intel/competitors`, `/intel/competitor-equipment?customer_code=&country=&brand=`,
  `GET /intel/installed-base/changes?since=`.
- `POST /intel/competitor-equipment/from-visit/{visit_id}` + job `competitor_visit_sweep`: `llm.structured("competitor_extract")`
  on completed visit notes/transcripts records mentions via `gateway.decide("competitor_extract")` (idempotent per visit).
- `product_specs {model, brand, ours: bool, specs{uph, temp_range, footprint_m2, price_band, ...}}` seeded PLACEHOLDER;
  `GET /intel/comparison?ours=&theirs=` -> spec table + `llm.structured("comparison_summary")` (CMI-03).
- `GET /intel/competitors/{id}/analysis` -> strengths, weaknesses, pricing, performance (from service tickets on their
  replaced units if any), installed units, sources (CMI-04).
- `app/integrations/market/{base,mock}.py` + job `market_data_sweep` -> `market_signals {kind expansion|investment|technology|prospect,
  title, company, country, est_value_minor?, source, url?, at}` (CMI-05, INT-09). `GET /intel/market-trends`.
- `GET /intel/markets` -> by country: customers, prospects, competitor units, est. potential (PLACEHOLDER formula from
  rule `market_feed`), untapped flag (CMI-06).
- `GET /intel/targets` -> ranked competitor accounts/products with a penetration plan (CMI-07);
  `POST /intel/briefs {kind: competitor|market|targets, ref?}` -> stored brief `{sections[], sources[]}` via
  `llm.structured("market_brief")` + `gateway.decide("market_brief")`; `GET /intel/briefs` (AI-04).
  `competitors.opportunity_summary(scope)` seam for D.
- Seed `seed/p7_intel.py`: 4 competitors, competitor equipment at ~20 customers incl. recent changes, specs, ~12 market
  signals.
- Frontend: `pages/intel/Competitors.jsx`, `CompetitorDetail.jsx`, `Comparison.jsx`, `Markets.jsx`, `Targets.jsx`, `Briefs.jsx`.
- Files C owns: `modules/intel/{competitors,markets,briefs}.py`, `app/integrations/market/*`, `ai/mock_p7_intel.py`,
  `seed/p7_intel.py`, `tests/test_intel.py`, the frontend files above, `e2e/tests/intel.spec.js`.

## Agent D: CEO view, digest, Ask the AI, management reports
Scope: CEO-02 bookings, revenue, gross profit, cash, each against target and AI forecast. CEO-03 open quotations, POs,
deliveries, delayed orders, collections, receivables, payables. CEO-04 visit conversion, engineer performance, machine
and service issues, competitor opportunities, KPIs and commissions, country and company performance. CEO-05 filters
by company, country, department, supplier, product line, period. CEO-06 every sales after-meeting report and engineer
after-work report in one daily summary, no manual reports. CEO-07 plain-language questions answered from company data
citing the records behind each answer ("Why are sales below target?"). CEO-08 standard management reports, exportable.
AI-06 Management Advisor: answers executive questions and recommends actions.
- `GET /dashboard/ceo?company_id=&country=&department=&supplier=&product_line=&period=month|quarter|year&start=`
  -> `{headline:[{key: bookings|revenue|gross_profit|cash, value_minor, target_minor, forecast_minor, delta_pct}],
  operations:{...}, performance:{visit_conversion, engineers[], service, machines (B seam), competitors (C seam), kpis,
  commissions, by_country[], by_company[]}, filters_applied}`. Revenue/GP/cash/AR/AP from finance (read
  `modules/finance/reports.py`, use its helpers, do not post anything); targets from `sales_targets` rule; forecast
  from A's `forecast_totals`. Keep the existing `/dashboard` and `/dashboard/ask` contracts working (E2E relies on them).
- `GET /dashboard/digest?date=` -> `{date, visits:[after-meeting minutes summaries], service:[after-work reports],
  highlights[], sources[]}` (CEO-06), and job `ceo_daily_digest` (company timezone, `hr.common.local_today`) that stores
  `digests` and notifies the CEO with a link; idempotent per day.
- `POST /dashboard/ask` upgraded: builds a facts block from `metrics` + headline + forecast + top records relevant to the
  question, calls `llm.structured("management_advice")`, returns `{answer, recommendations[], sources[{type,id,label,link}],
  confident, topics}`; keep `answer`, `topics`, `confident` keys. Mock answers "Why are sales below target?" with the gap,
  the reps/customers behind it and the deals to push, each cited (CEO-07, AI-06).
- Management reports (CEO-08): `GET /dashboard/reports` list (rule `management_reports`) and
  `GET /dashboard/reports/{key}?format=xlsx|csv&filters...` (sales by period, pipeline and forecast, receivables aging,
  service performance, supplier performance, KPI and commissions) using `core/export.py` writers; register datasets.
- Frontend: `pages/Dashboard.jsx` becomes the full CEO view (filter bar, headline cards with target + forecast,
  operations and performance sections, digest panel, Ask box showing recommendations and clickable citations,
  reports menu). Keep existing test ids/labels used by current specs (grep `e2e/tests` for Dashboard selectors).
- Files D owns: `modules/dashboard/*` (split into `ceo.py`, `digest.py`, `advisor.py`, `reports.py` as you like),
  `ai/mock_p7_ceo.py`, `frontend/src/pages/Dashboard.jsx` + `frontend/src/pages/dashboard/*`, `tests/test_ceo.py`,
  `e2e/tests/ceo.spec.js`.

## E2E specs
One test per feature ID with the ID in the title, `loginAs` / `apiAs` from `e2e/support/helpers.js`; search for unique
names instead of scanning lists (dev DB is large). The lead writes `p7-flow.spec.js` (visit signal -> forecast moves ->
shortfall action creates a task -> machine upload -> diagnosis -> CEO digest -> Ask with a citation that opens its
record) and the a11y/rbac additions after merge.

## Report back
Files changed, endpoints done, deviations from the contract, placeholders assumed, new collections/indexes/jobs,
requests for other owners' files, test results (command + pass count), and what you checked visually in Chrome.
