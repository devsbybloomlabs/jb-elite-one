# FAQ

Short answers for JB Elite staff. Each links to the guide with the full steps. If your problem is "it does not work", see [troubleshooting](troubleshooting.md).

Index of all guides: [Help Center](README.md).

## Signing in and your account

### How do I sign in?
Open JB Elite One, enter your work email and password, then click **Sign in**. If multi-factor sign-in is on for you, enter the 6-digit code from your authenticator app and click **Verify**. See [getting started](getting-started.md).

### Why am I locked out?
Five wrong passwords lock the email for 15 minutes. Wait, then try again, or ask your super admin to check the account. The lock also applies to emails that do not exist, so it does not tell anyone which accounts are real.

### What is multi-factor sign-in and do I need it?
It adds a 6-digit code from an authenticator app (Microsoft Authenticator, Google Authenticator or 1Password) after your password. Super Admin, CEO and Finance Manager need it by default. Your super admin can also require it for any role or user. Anyone can turn it on from the account page. Steps are in [getting started](getting-started.md).

### My code says "Wrong code". What now?
Set the clock on your phone to automatic and try the next code. The system accepts the current code plus one 30-second step either side, so a clock off by more than about a minute fails.

### I lost my phone. How do I get back in?
Ask your super admin to reset your multi-factor sign-in. You then set it up again on the new phone at your next sign-in.

### How do I change my password?
Click the account button at the top right, open **Account and security**, and enter your current password and a new one of at least 10 characters. Your other sessions are signed out.

### Why was I signed out?
Sessions last a set number of hours (12 by default, set per host by `ACCESS_TOKEN_HOURS`). Changing your password, being deactivated or having your roles changed also ends your sessions.

## Roles, tabs and approvals

### Why can't I see a tab my colleague has?
Tabs follow your role and company. Ask your manager or super admin to check both. You can open a module only if your role has **view** on it.

### What do I do when a screen says I don't have access?
The message "You don't have ... access to ..." means your role lacks that action (for example edit or approve) in that module. Ask your super admin, not a colleague, to change it.

### How do approvals work?
Expenses, advances, purchases, payments, discounts, journals, payroll, commissions, leave and similar requests go to approvers in order, by amount, following the authority matrix. Open **Approvals**, check **Waiting on me**, then **Approve**, or add a reason and **Reject**. See [getting started](getting-started.md).

### Why can't I approve this request?
Either it waits on an earlier step, it needs a different role, or you raised it yourself. Nobody can approve their own request. The detail page shows which step it waits on.

### What happens if nobody approves?
The current approver gets a reminder after 24 hours and the request escalates to the CEO after 48 hours. These timings are placeholders your super admin confirms before go-live `(unconfirmed)`.

## AI

### Does the AI ever act on prices or payments by itself?
No. Prices, discounts, payments, journals and similar actions always go to a person. For other actions the AI acts alone only when it is confident and the rule allows it. See [getting started](getting-started.md).

### What is the AI review queue?
It is in **AI Assistant**. When the AI is unsure, outside the rulebook, or the action always needs a person, it waits there. You can **Approve**, **Reject**, or **Edit** then **Approve edited**. You see only the reviews routed to you or your role and company.

### Can I trust AI answers on the CEO dashboard or in Ask how to?
Answers to business questions list the records they used as sources you can open. Check them before acting. Ask how to in the Help center only knows the guides.

## Data, exports and notifications

### Is the data real?
No. Every figure is synthetic demo data until JB Elite's exports are imported before go-live. Do not use today's numbers for decisions.

### How do I export a list?
Use the **CSV** or **Excel** button above a list. Set filters first. The file only contains what your role can see. Text that starts with `=`, `+`, `-` or `@` shows an apostrophe in front; this is a safety measure so spreadsheets do not run it as a formula.

### How do I report a bug or suggest a change?
During review rounds, click **Report a bug** at the bottom of the sidebar. Pick what kind of report it is, say what you did and what happened, and add a screenshot if you have one (you can paste it). Click **Send report**, or **Point at it on the page** to click the exact spot that's wrong. Reports include a snapshot of the screen you're on, its address, your name and your browser. If you don't see **Report a bug**, feedback collection is switched off.

### What are the notification tiers?
**admin** (system notices, in the app and by email), **urgent** (needs action soon: in the app, by email and to your phone) and **standard** (everyday updates, in the app only). Click the bell, then **See all** to filter. Some events always reach the phone app, such as approvals and job assignments.

## Working in modules

### Why is Free stock lower than On hand?
Some units are reserved for quotations or sales orders. Click the row to see what for. Quotation reservations expire after the hold period (14 days by default `(unconfirmed)`). See [inventory](inventory.md).

### Can I edit a quotation after sending it?
No. Only draft and rejected quotations can be edited. If the customer wants changes after sending, create a new quotation. See [Sales & CRM](sales-crm.md).

### Can I edit an expense claim after submitting it?
No, only drafts. If it is rejected, file a new one. You are paid with the next payroll after the last approval. See [expenses](expenses.md).

### Why does my expense go to the CEO?
Under the current rules the President signs every claim last (a placeholder JB Elite will confirm). See [expenses](expenses.md).

### Why can't I see my payslip?
Payslips appear only after the payroll run is approved. Only HR sees full bank and government id numbers; everyone else sees masked values. See [HR & payroll](hr-payroll.md).

### Can the AI change payroll or post journals?
No. Payroll is computed by fixed rules and always goes to a person before payment. Journals also need approval and cannot be edited once posted; you reverse them. See [finance](finance.md).

## Mobile app and portal

### Does the phone app work without signal?
Yes. Changes are saved on the phone and sent in order when you are back online. "Saved offline, will sync" is normal. See [mobile app](mobile-app.md).

### Does the app track me all the time?
No. Location is shared only after you agree in **Settings**, only for field roles, and only while you are clocked in. Tap **Stop sharing** at any time.

### Who can use the customer portal?
People at a customer whose email domain staff approved, and who were then approved with a role. Free-mail domains such as gmail cannot be approved. Each person sees only their own company. See [customer portal](customer-portal.md).

### Can a customer accept a quotation in the portal?
Not yet. They send their purchase order to the account manager and quote the quotation number.

## Who to ask

### Who do I ask for help?
- How your team works: your manager.
- Missing tabs, roles, locked accounts or lost authenticator phones: your super admin.
- Payslips and leave: your HR Officer. Receipts and reimbursements: your Accountant.
- Something broken: your super admin or Bloom DevLabs support.
