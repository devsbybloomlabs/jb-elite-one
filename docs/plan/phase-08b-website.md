# P8b Website

**Dates:** Dec 12–16  
**Exit:** Public website on staging with placeholder content, RFQ form to CRM, portal link

## Features

- [x] **WEB-01** New public website
- [x] **WEB-02** Pages
- [ ] **WEB-03** Content ⛔ _website content (input 5)_. Built on PLACEHOLDER copy in `website/content/`; swap in on arrival
- [ ] **WEB-04** Domain ⛔ _domain/DNS (input 5)_. Static export runs on any host; staging planned on a Vercel preview
- [x] **WEB-05** Inquiry form and portal link

## Demo / acceptance log

| Date | Release label | Shown to | Notes |
|---|---|---|---|
| 2026-12-05 | internal QA (local) | Bloom DevLabs team | Next.js static export in `website/` (all pages, placeholder content, SEO, portal link) and `POST /api/public/inquiry` into Marketing > Leads. API `test_public.py`; E2E `website.spec.js`, `p8a-flow.spec.js`. Not yet on staging. |
