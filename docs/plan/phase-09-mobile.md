# P9 Mobile (Expo)

**Dates:** Dec 5–18  
**Exit:** iOS/Android builds on TestFlight / Play internal with field features, push, offline and background GPS

## Features

- [x] **MOB-01** Native apps (Expo SDK 58 in `mobile/`; device builds wait for Bloom's EAS/Apple/Google accounts)
- [x] **MOB-03** Field features
- [x] **MOB-04** Push notifications
- [x] **MOB-05** Offline field mode
- [x] **MOB-06** Background GPS
- [ ] **MOB-07** Early access ⛔ _EAS project + Apple/Google developer accounts; commands in docs/runbook.md_

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-12-06 | internal QA (local) | Bloom DevLabs team | Field, service, approvals, expenses, offline outbox, push registration and background location built; API `test_mobile_api.py`, unit tests in `mobile/__tests__`, E2E `mobile-field.spec.js`, `mobile-service.spec.js` on the Expo web build. Native camera, recorder, push delivery and background GPS need the device checklist in `mobile/README.md`. |
