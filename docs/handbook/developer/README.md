# Overview

Index of the developer docs for JB Elite One, the ERP and AI platform Bloom DevLabs builds for JB Elite (staff app, customer portal, Teams agent, mobile app and public website).

Start with [local-setup.md](local-setup.md), then read [architecture.md](architecture.md). Facts here were checked against the code on 2026-12-05; anything not verified is marked "(unconfirmed)". The scope behind the feature IDs (for example `EXP-08`, `AI-11`) is `JB_Elite_Final_Scope_of_Work - For Angelo.pdf` (Annex B-1).

| Doc | What it covers |
|---|---|
| [architecture.md](architecture.md) | System diagram, deployment shape, modules P0 to P10, seams between modules, data flow |
| [System map](../../SYSTEM_MAP.md) | One-page map of the whole platform: flow diagram, modules, seams, adapters (live or mock) and jobs. Also the best file to paste into a fresh Claude session |
| [local-setup.md](local-setup.md) | Mongo, backend, frontend, mobile, website, ports (including the :8011/:3011 fallback), venv trap, demo logins |
| [backend.md](backend.md) | Folder layout, how to add a module, shared helpers, module seams |
| [frontend.md](frontend.md) | Structure, routing and guards, shadcn wrappers, `biz.jsx`, portal shell, auth tokens |
| [ai.md](ai.md) | Gateway, `llm.py`, mock vs Claude, AI reviews, citations, help ask, data protection |
| [integrations.md](integrations.md) | Every adapter with its mode variable and mock or live status |
| [jobs-and-rules.md](jobs-and-rules.md) | In-process scheduler, job list, rules engine, placeholder rules, authority matrix |
| [mobile-and-website.md](mobile-and-website.md) | The Expo app (outbox, push, location) and the static Next.js site |
| [testing.md](testing.md) | API and E2E suites, counts, traps, flaky tests, seed reset scripts |
| [deploy-and-ops.md](deploy-and-ops.md) | Emergent, runbook, backups and restore, staging security settings, load test |
| [env-vars.md](env-vars.md) | Every environment variable name by area |

## Other docs in the repo

- `docs/plan/README.md` (phases and feature-ID checklists), `docs/CLIENT-BLOCKERS.md` (client inputs and what they unblock)
- `docs/architecture.md`, `docs/runbook.md`, `docs/security.md`, `docs/ai-data-protection.md`, `docs/capacity-report.md`
- `docs/admin-guide.md`, `docs/user-guide/`, `docs/training-plan.md`, `docs/feasibility-report.md`
- Project facts and traps: `CLAUDE.md` at the repo root (dense, kept current by the team)
- QA agent: `.claude/agents/qa-tester.md`

> The standing rule for unknown client information: never block on it. Assume a sensible default or a PLACEHOLDER (a rule with `placeholder: True`, or a mock adapter), log it in `docs/CLIENT-BLOCKERS.md`, and keep building. See [jobs-and-rules.md](jobs-and-rules.md).
