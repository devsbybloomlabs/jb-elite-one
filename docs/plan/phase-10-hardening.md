# P10 Hardening & handover prep

**Dates:** Dec 16–20  
**Exit:** Load, security, backup/restore verified; docs, training and store submission done; go-live runbook

## Features

- [x] **PLT-09** Capacity (500 users, 150 concurrent) (Locust in `loadtest/`, 150 users p95 180 ms locally; `docs/capacity-report.md`; re-run on staging)
- [x] **SUP-04** Training and documentation (18 staff guides served in the app at `/help` with search and "Ask how to" citing the guides; `docs/admin-guide.md`, `docs/training-plan.md`; training sessions themselves run in the week before go-live)
- [ ] **MOB-02** Store publishing ⛔ _Bloom's Expo/Apple/Google accounts and JB Elite's approval of the listing; everything else is ready: `mobile/store/` (listing, privacy answers, screenshot script), `eas.json` build and submit profiles, commands in `docs/runbook.md`_
- [ ] **AI-10** AI usage billing ⛔ _client AI provider account (input 7)_
- [x] **AI-11** Data protection (`docs/ai-data-protection.md`; client to confirm terms/ZDR with the account)

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-12-06 | internal QA (local) | Bloom DevLabs team | Load test, backup/restore drill, route-inventory security tests, startup guard, AI redaction, help center and guides, runbook, store material. Full API suite 559 green, full Playwright suite 350 passed + 1 skipped (after the final regression QA fixes). Pending: staging re-runs, external pen test, store accounts, client AI account. |
