# Client inputs and what they unblock

Schedule B Sec. 6 says JB Elite provides these inputs by **Nov 24, 2026**. Under Sec. 7.1, any delay moves the affected milestones by the same number of days, with no penalty to Bloom. Record the date each input actually arrives: it is the evidence if dates shift.

We build everything **before** the input arrives. Arrival then only means entering config, swapping credentials or running an import.

| # | Input (Sched. B Sec. 6) | Status | Received | Pre-built by Bloom | Remaining work on arrival | Feature IDs waiting |
|---|---|---|---|---|---|---|
| 1 | Access to current platforms + interface screenshots | Pending | | Our own wireframes and flows | Adjust labels and flows to match what staff know | (UI polish, all modules) |
| 2 | Data exports: customers, contacts, installed equipment, suppliers, inventory, price lists, open quotes, POs, sales history, financial and employee data | Pending | | Excel import templates (`templates/import/`), importer with validation report, synthetic dataset in the same shape | Run import, fix mapping issues, reconcile counts with client | PLT-10, INT-03, FIN-05 (CoA), SAL-04 (prices) |
| 3 | Rulebook / blue book: commission rates, delivery lead times, billing milestones, scorecard criteria, expense liquidation rules, approval limits | Pending | | Rules engine + authority matrix in super admin, with placeholder values flagged `PLACEHOLDER` | Enter values in super admin; remove the placeholder flags | EXP-09, AI-07, SAL-04, FIN-01, KPI-04, KPI-05, PUR-08 |
| 4 | Microsoft 365 logins + admin consent; technical contact + sample data per existing system | Pending | | Graph mail + Teams adapters proven on Bloom's M365 developer tenant; Feasibility Report draft | Register app in their tenant, grant consent, run TMS-01 on their tenant, finalize Feasibility Report + agree reply route in writing (Sched. E 2.5) | COM-01, TMS-01, TMS-07, INT-01, INT-03, INT-06 |
| 5 | Website content, logos, brand assets, domain + DNS access | Pending (logo already in `assets/`) | | Website with placeholder copy and all proposed pages | Drop content in, point DNS, issue TLS | WEB-03, WEB-04 |
| 6 | Sample machine data + export formats per equipment model | Pending | | Upload pipeline, parser plugin interface, one synthetic format, PPJ/jam/alarm analytics | Write one parser per model; backfill history | MAI-01, INT-08 |
| 7 | AI model provider account under JB Elite billing | Pending | | AI gateway running on Bloom's dev key | Swap the API key env var; confirm enterprise no-training terms | AI-10, AI-11 |
| 8 | Executive sponsor + process champion per department | Sponsor named (J. Briones Jr.); champions pending | | Roles and escalation targets defined by role | Assign named people to escalation roles | COM-06, AI-09, EXP-05 |
| – | Bank and courier details (Sec. 7.4) | Pending | | Statement import (CSV/OFX) + carrier email parsing | Add a bank/carrier API where one is offered | INT-05, INT-07 |
| – | WhatsApp Business / Viber / WeChat business accounts | Pending | | Adapters; WhatsApp tested on Meta test number | Connect the client's business accounts | COM-07, INT-02, MKT-02 |
| – | Signed Annex B-1 review (Confirmed / Change / Remove per line) | Pending (was due Nov 24) | | Phase checklists in `docs/plan/` | Update checklists with any changes or removals | all |
