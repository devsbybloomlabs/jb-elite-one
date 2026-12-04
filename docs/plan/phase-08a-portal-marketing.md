# P8a Customer Portal + Marketing

**Dates:** Dec 5–8  
**Exit:** Portal with email-domain access + role visibility; Connect/Engage embedded with CRM sync (contract Phase 1 scope)

## Features

- [x] **CSX-01** Customer portal
- [x] **CSX-02** Access by email domain
- [x] **CSX-03** Hierarchy inside each customer
- [x] **CSX-04** Order and delivery tracking
- [x] **CSX-05** Technical queries and service tickets (moved here from the Teams agent)
- [x] **MKT-01** Outbound outreach (BloomEngage)
- [x] **MKT-02** Inbound engagement (BloomConnect)
- [x] **MKT-03** Built into the system
- [x] **MKT-04** CRM sync
- [x] **MKT-05** Starting credits
- [x] **MKT-06** Lifetime license

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-12-05 | internal QA (local) | Bloom DevLabs team | All features built; mock Bloom adapter and placeholder rules (see CLIENT-BLOCKERS). API `test_portal.py`, `test_marketing.py`; E2E `portal.spec.js`, `marketing.spec.js`, `p8a-flow.spec.js`. QA findings fixed in 9083c8a, f0d6014. |
