# P13 Unified System spec (SquadZip, Manager.io, Sprout)

Source: "JB Elite One: Unified System Tech Spec" (2026-12-08). Most parity was built in P5, P11, P11.1 and P12; P13 builds the "To build" items of its parity matrix and build plan. Each phase lands on its own, with tests, so the run can stop at any phase boundary.

| Phase | Scope | Status |
|---|---|---|
| P13a SquadZip polish | Reactions, required Remarks per template, quicktags in comments, "System" feed filter for automatic posts, expense claim posts to the feed, bulk sync endpoint and offline-queue backup | See checklist |
| P13b Location | Approximate and exact fix with permission level and source, mock-location flag, geofences (office, warehouse, customer site) with out-of-fence reason, clock skew flag | See checklist |
| P13c Manager.io depth | Credit and debit notes, fixed assets with monthly depreciation and disposal, lock date, custom fields, batch create from pasted rows | See checklist |
| P13d Sprout depth | Versioned statutory tables (2026), 13th month, monthly remittance files (SSS, PhilHealth, Pag-IBIG), BIR 1601-C, 2316 and alphalist exports | See checklist |
| P13e Privacy | Consent notice at first clock-in (RA 10173), retention job for attendance photos and location | See checklist |
| P13f Deploy | Emergent app, env, seed, smoke | Not in this run: needs JB/Bloom Emergent account access and secrets (CLIENT-BLOCKERS) |

## Checklist
- [x] P13a reactions, required fields, quick replies, System filter, expense post, `/api/sync/batch`, `/api/sync/backup` (web UI for reactions, quick replies, filter)
- [x] P13b approximate and exact fix, permission, source, mock flag, skew flag, geofences (`/api/geofences`, HR > Geofences), out-of-fence reason
- [x] P13c credit and debit notes, fixed assets + depreciation + disposal, lock date (Finance > Books), custom fields (`/api/custom-fields`, API only), batch create with undo (Customers > Paste from sheet; suppliers API)
- [x] P13d statutory tables (rule), SSS/PhilHealth/Pag-IBIG remittance, 1601-C, 2316, alphalist, 13th month (HR > Statutory reports, CSV)
- [x] P13e privacy notice before the first photo or location clock-in (web dialog, mobile card), photo retention job
- [x] Tests: `tests/test_p13.py` (18), `e2e/tests/p13.spec.js` (5)
- [ ] Not built this run: ink/handwriting and image crop/markup in the composer, event posts, mobile reactions, custom-field editing UI, recurring transactions, per-bank ledger sub-accounts, EWT and BIR 2307, final pay, server-side face match, the AI suggestions list, Emergent deploy
