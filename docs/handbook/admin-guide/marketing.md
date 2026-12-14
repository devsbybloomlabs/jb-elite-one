# Admin guide: Marketing (sidebar "Marketing")

BloomEngage campaigns and BloomConnect inbound messages shown inside JB Elite One, the leads queue and the credit balance.

Roles: the `marketing` module is LEAD for Sales Manager, WORK for Sales Representative, VIEW for the CEO.

How-to for users: [Marketing guide](../help-center/marketing.md).

## Campaigns
- **Route:** `/marketing`.
- **Roles:** Sales Manager, Sales Representative, CEO (view).
- **Module:** `marketing`
- **Code:** `backend/app/modules/marketing/router.py` (`/api/marketing/campaigns`, `/status`, `/activities`), `frontend/src/pages/marketing/Campaigns.jsx`, `frontend/src/components/bloom/`
- **What:** embedded BloomEngage view and campaign results. The "Powered by Bloom DevLabs" line shows here (rule `branding`, `powered_by_modules`). Embed URLs come from `REACT_APP_ENGAGE_EMBED_URL` and `REACT_APP_CONNECT_EMBED_URL`.

## Inbound
- **Route:** `/marketing/inbound`.
- **Roles:** Sales Manager, Sales Representative.
- **Module:** `marketing`
- **Code:** `GET /api/marketing/inbound`, `frontend/src/pages/marketing/Inbound.jsx`
- **What:** replies and messages from BloomConnect.

## Leads
- **Route:** `/marketing/leads`.
- **Roles:** Sales Manager, Sales Representative (create and edit actions need `marketing` create or edit).
- **Module:** `marketing`
- **Code:** `backend/app/modules/marketing/sync.py` (webhook and CRM sync), `router.py` (`/leads`, `/leads/{lid}/convert|attach|discard`), `frontend/src/pages/marketing/Leads.jsx`
- **What:** the queue of leads from Bloom, the website form (`POST /api/public/inquiry`, source `website`) and replies. A lead with an exact contact email attaches to the customer automatically. A domain or phone match waits as a "possible match" for staff to **Attach**; otherwise **Convert** to a new customer or **Discard**.
- **Workflow:** the sync creates an opportunity (`bloom_sync` rule: `create_opportunity`, title `{source} lead: {name}`, owner role `sales_manager`), so every lead reaches [Sales](sales.md).
- **Rules:** `website_inquiry` caps 10 inquiries per IP and 5 per email per hour (the IP key is the right-most `X-Forwarded-For` entry). `bloom_sync`, `bloom_credits`, `website_inquiry` are PLACEHOLDER.
> **Warning** The Bloom webhook (`POST /api/marketing/bloom/webhook`) is HMAC-signed with `BLOOM_WEBHOOK_SECRET`. The API refuses to start outside demo mode if the secret is unset, shorter than 16 characters or on the public dev default.

## Credits and licence
- **Route:** `/marketing/credits`.
- **Roles:** Sales Manager, Sales Representative, CEO (view).
- **Module:** `marketing`
- **Code:** `backend/app/modules/marketing/credits.py`, `frontend/src/pages/marketing/Credits.jsx`
- **What:** usage credits and the run-out date. Placeholder `bloom_credits`: 60,000 starting credits (about 6 months at 10,000 a month), reload packs of 10,000 credits at PHP 25,000.00, warn at 80%, lifetime licence.

## Modes
`BLOOM_MODE=mock` (default) enables test leads and replies through `POST /api/marketing/mock/event` (no UI button); `live` needs the Bloom workspace. Adapter code: `backend/app/integrations/bloom/`.

## Related
- Customers created from leads live in [Sales](sales.md). Website source form: `website/` (static export, ignored by Emergent).
