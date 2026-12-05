# Admin guide: Expenses (sidebar "Expenses")

Expense claims from receipt photos with AI and budget checks, approvals, cash advances, petty cash funds and liquidation.

Roles: the `expenses` module is LEAD for Finance Manager, WORK for Accountant and for every other seeded role including Staff, CEO level for the CEO. The Review queue and Liquidation tabs show only to roles that "see all" (`seesAll` in `frontend/src/pages/expenses/common.jsx`: Finance Manager, Accountant, Super Admin, CEO).

How-to for users: [Expenses guide](../help-center/expenses.md).

## My claims
- **Route:** `/expenses`, new claim at `/expenses/new`, detail at `/expenses/claims/:id`.
- **Roles:** everyone with `expenses` (own claims).
- **Module:** `expenses`
- **Code:** `backend/app/modules/expenses/claims.py`, `ai.py` (`/api/expenses`), `frontend/src/pages/expenses/MyClaims.jsx`, `NewClaim.jsx`, `ClaimDetail.jsx`
- **What:** a claim starts from a receipt photo; the AI reads it (`receipt_ocr`) and validates it (`receipt_validation`): category, amount tolerance, receipt age, weekend spend, low OCR confidence (rule `expense_policy`). A budget check compares the month against `expense_budgets`.
- **Workflow:** create, verify the AI fields, submit. Finance checks receipts the AI was unsure of (`/claims/{cid}/verify`).

## Approvals and team
- **Route:** `/expenses/approvals`.
- **Roles:** department heads and finance (anyone holding an approval step).
- **Module:** `expenses`
- **Code:** `claims.py` (`on_decided("expense")`), `backend/app/modules/approvals/router.py`
- **Approvals:** the `expense` chain by amount in PHP: up to 10,000 the requester's department head, up to 100,000 Finance Manager, above that CEO (placeholder). Then `expense_routing` adds steps: Finance (`unsure_role`) when the AI is unsure, `over_budget_role` when over budget, and with `president_final: true` the CEO signs every claim last. Requesters never approve their own claim.
> **Warning** With `president_final` on, the CEO sits on every claim, whatever the matrix says. Turn it off in the `expense_routing` rule if that is not wanted.

## Advances and petty cash
- **Route:** `/expenses/advances`, detail at `/expenses/advances/:id`.
- **Roles:** everyone (request); Finance releases.
- **Module:** `expenses`
- **Code:** `backend/app/modules/expenses/advances.py` (`/advances`, `/funds`)
- **What:** cash advances and petty cash funds (replenish, count). Petty cash caps a disbursement at PHP 5,000 and flags replenishment below 25% (`petty_cash_rules`).
- **Approvals:** the `cash_advance` chain: up to 20,000 department head, up to 100,000 Finance Manager, above that CEO.

## Review queue
- **Route:** `/expenses/review`.
- **Roles:** Finance Manager, Accountant, Super Admin, CEO (hidden for others).
- **Module:** `expenses`
- **Code:** `GET /api/expenses/claims` (all scopes), `claims.py`
- **What:** all claims for Finance to check, filter by AI status and budget flag.

## Liquidation
- **Route:** `/expenses/liquidation`.
- **Roles:** Finance Manager, Accountant, Super Admin, CEO (hidden for others).
- **Module:** `expenses`
- **Code:** `advances.py` (`GET /liquidation`), job in `expenses/router.py`
- **What:** advances still to be liquidated by month end, with a hard cutoff on day 3 of the next month (`liquidation_rules`).
- **Automations:** `expense_liquidation` (06:15) sends reminders (5 and 1 day before), marks overdue, blocks new advances while one is overdue and queues a payroll deduction for the unliquidated balance (`hr/inputs.py`, see [hr-payroll.md](hr-payroll.md)).

## Rules (all PLACEHOLDER until confirmed)
`expense_policy` (accepted categories, 60 day receipt age, 1% tolerance, weekend flag), `expense_routing`, `expense_budgets` (default PHP 20,000 per person per month, by role and by user), `liquidation_rules`, `petty_cash_rules`, and the `expense` and `cash_advance` chains ([system.md](system.md#authority-matrix)).

## Related
- Paid claims post to the books through `finance/hooks.py` ([finance.md](finance.md)). Expenses reach payroll only through `hr/inputs.py`.
- Demo data: most claims show over budget because seeded budgets sit below actuals.
