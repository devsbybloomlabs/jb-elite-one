# Admin guide: Intelligence (sidebar "Intelligence")

Sales forecast and scenarios, deal closing probability, shortfall actions, cross-sell, competitors, comparison sheets, markets, target accounts and AI research briefs.

Roles: the `intel` module is LEAD for Sales Manager, WORK for Sales Representative, VIEW for Service Manager and Purchasing Manager, CEO level for the CEO. Every answer, brief or diagnosis lists `sources: [{type, id, label, link}]` that cite real records.

How-to for users: [Intelligence guide](../help-center/intelligence.md).

## Forecast
- **Route:** `/intel`.
- **Roles:** Sales Manager, Sales Representative, Service and Purchasing Managers (view), CEO.
- **Module:** `intel`
- **Code:** `backend/app/modules/intel/forecast.py` (`/api/forecast`), `frontend/src/pages/intel/Forecast.jsx`
- **What:** weighted forecast by stage with best, likely and worst scenarios, method notes and accuracy tracking. `forecast.forecast_totals` is the seam the CEO dashboard reads ([ceo-dashboard.md](ceo-dashboard.md)).
- **Automations:** `forecast_snapshot` (23:40) stores a daily snapshot for accuracy tracking. Rule `forecast_policy` (PLACEHOLDER).

## Closing probability
- **Route:** `/intel/deals`.
- **Roles:** same as Forecast.
- **Module:** `intel`
- **Code:** `forecast.py` (`/opportunities`), `frontend/src/pages/intel/ForecastDeals.jsx`
- **What:** per-deal probability with the factors behind it. Opportunity citations link here (`/intel/deals?opp={id}`) because there is no opportunity detail page.

## Shortfalls
- **Route:** `/intel/shortfalls`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `intel`
- **Code:** `forecast.py` (`/shortfalls`, `/shortfalls/actions`), `frontend/src/pages/intel/Shortfalls.jsx`
- **What:** where the forecast misses target and suggested actions. Turning an action into a task goes through the AI gateway (`forecast_shortfall`, auto by default) and lands in Inbox & Tasks ([inbox-and-tasks.md](inbox-and-tasks.md)).

## Cross-sell
- **Route:** `/intel/cross-sell`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `intel`
- **Code:** `backend/app/modules/intel/crosssell.py` (`/api/cross-sell`), rule `cross_sell_policy`
- **What:** customers likely to need related parts or machines based on installed base and history; a rep can start an opportunity from a row (`POST /{key}/opportunity`).

## Competitors and comparison
- **Route:** `/intel/competitors`, `/intel/competitors/:id`, `/intel/comparison`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `intel`
- **Code:** `intel/competitors.py`, `catalog.py`, `frontend/src/pages/intel/Competitors.jsx`, `CompetitorDetail.jsx`, `Comparison.jsx`
- **What:** competitor records, competitor equipment at customer sites (manual or extracted from visit notes), installed-base changes, and side-by-side spec sheets from the product catalog. Seeded specs and prices are PLACEHOLDER (`placeholder: True` rows).
- **Automations:** `competitor_visit_sweep` (19:15) extracts competitor equipment from completed visit notes (`competitor_extract`, auto).

## Markets and targets
- **Route:** `/intel/markets`, `/intel/targets`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `intel`
- **Code:** `intel/markets.py` (`/market-trends`, `/markets`, `/targets`), feed adapters in `backend/app/integrations/market/`
- **What:** market trend signals and target accounts to pursue.
- **Automations:** `market_data_sweep` (05:45) pulls public signals and approved feeds (rule `market_feed`).

## Briefs
- **Route:** `/intel/briefs`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `intel`
- **Code:** `backend/app/modules/intel/briefs.py` (`POST/GET /briefs`), `frontend/src/pages/intel/Briefs.jsx`
- **What:** AI research briefs with cited sources (`market_brief` action, auto). Treat briefs as drafts: they are only as good as the data behind them.

## Rules (all PLACEHOLDER until confirmed)
Defined in `backend/app/modules/intel/rules.py`: `forecast_policy`, `cross_sell_policy`, `market_feed`, plus shared `sales_targets`. Edit in [system.md](system.md#rules-engine). The INT-07 courier and supplier scorecards live in [logistics.md](logistics.md) and [purchasing.md](purchasing.md).
