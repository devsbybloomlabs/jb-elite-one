# P0 Foundation

**Dates:** Nov 25–27  
**Exit:** Platform shell with auth+MFA, RBAC, super admin, audit, notifications, rules engine, FX, export, seed + importer running on Emergent staging

## Features

- [x] **PLT-01** One connected system
- [x] **PLT-02** Role-based access
- [x] **PLT-03** Super admin panel
- [ ] **PLT-05** Multi-currency (BSP daily rates) _built on a mock rate source; live BSP endpoint (`integrations/fx/bsp.py`) still to confirm_
- [x] **PLT-06** Notifications (admin/urgent/standard) _in-app done; push through Expo (`PUSH_MODE=expo`, P9); email through Graph once M365 consent arrives (mock outbox until then)_
- [x] **PLT-07** Audit trail
- [x] **PLT-08** Security (MFA, encryption, backups, pen test) _MFA, lockout, field encryption, headers, route-inventory and IDOR tests, startup guard, backup/restore drill done (docs/security.md); external pen test and managed at-rest encryption confirmed on the go-live host before Dec 21_
- [ ] **PLT-10** Data audit and import ⛔ _importer, validation report and templates done; real import needs client exports (input 2)_
- [x] **PLT-11** Branding
- [x] **PLT-12** Data export (CSV/Excel)
- [ ] **INT-03** Existing data ⛔ _sync job + source interface done; ongoing sync needs access to their current systems (input 4)_
- [x] **EXP-08** Authority matrix
- [x] **AI-07** Always needs a person ⛔ _final limits need Rulebook (input 3)_
- [x] **AI-08** AI acts alone
- [x] **AI-09** Confidence threshold
- [x] **LOG-01** Department renamed to Logistics

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
