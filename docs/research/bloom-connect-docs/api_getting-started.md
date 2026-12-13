
# API Getting Started

The <span data-t="appName">BloomCONNECT</span> REST API lets you build your own integration on top of your account. You can create and look up contacts, manage agents, broadcasts, FAQs, tasks and appointments, send messages, register webhooks, read analytics, and connect messaging channels — everything the dashboard does, driven by code.

This is the hub page for the API documentation. If you are connecting <span data-t="appName">BloomCONNECT</span> to a tool that already has a built-in integration, you may not need the API at all. The API is for custom integrations and automation at scale.

> **Looking for one specific endpoint?** All published endpoints, with their exact fields and a live request runner, are listed in the [API Reference (Explorer)](reference.md). The pages in this section are guides that walk through the most common resources.

::: note
**Note:** These pages are written for developers. If you are not a developer, share this section with your technical team.
:::


---

## Base URL

Every request goes to the same base web address, and all paths in these docs are relative to it:

```
https://api.connect.bybloomlabs.com/v1
```

So the AI Agents endpoint is `https://api.connect.bybloomlabs.com/v1/agents`, the contacts endpoint is `https://api.connect.bybloomlabs.com/v1/contacts`, and so on.

All requests must use a secure connection (HTTPS). Plain HTTP requests are rejected.

---

## Getting an API key

API access is a **paid feature**. If your plan does not include it, every request returns a `403` with this body:

```json
{
  "success": false,
  "error_code": 403,
  "error": "This action requires the \"api_access\" feature, which is not enabled for this account."
}
```

Once API access is enabled on your plan, generate a key from the dashboard. The full step-by-step is in [API Access](../integrations/api-access.md) — in short: go to **Settings → Integrations → API Key** to generate or regenerate your key. API Key is its own section under Integrations, separate from Webhooks, and it only appears once API access is on your plan. Treat the key like a password: it grants full access to your account.

---

## Authentication

You can send your API key four ways. All of them work on every endpoint that accepts API-key auth.

| Method | How | Best for |
|---|---|---|
| Query parameter | `?apiKey=YOUR_API_KEY` | Quick tests, browser URLs, legacy setups |
| Header | `X-API-Key: YOUR_API_KEY` | Production integrations |
| Bearer header | `Authorization: Bearer YOUR_API_KEY` | Production integrations |
| Firebase ID token | `Authorization: Bearer <ID token>` | First-party app sessions only |

For production, prefer one of the header forms so your key never lands in a server log or browser history. The query-parameter form always works and is the simplest for a one-off test.

See [Authentication](authentication.md) for a full breakdown of each method, with examples and guidance on when to use which.

---

## Your first request

Here is a complete, working call that lists the AI Agents on your account. It uses your API key and returns a short row per Agent, newest first.

**cURL**

```bash
curl "https://api.connect.bybloomlabs.com/v1/agents?apiKey=YOUR_API_KEY&view=summary"
```

**JavaScript**

```javascript
const res = await fetch("https://api.connect.bybloomlabs.com/v1/agents?view=summary", {
  headers: {
    "X-API-Key": "YOUR_API_KEY",
  },
});

const data = await res.json();
console.log(data.agents);
```

**Python**

```python
import requests

res = requests.get(
    "https://api.connect.bybloomlabs.com/v1/agents",
    params={"view": "summary"},
    headers={"X-API-Key": "YOUR_API_KEY"},
)

data = res.json()
print(data["agents"])
```

A successful response looks like this:

```json
{
  "success": true,
  "campaigns": [
    {
      "id": "NBCXrhqGPSFsd6MV7pRo",
      "name": "Inbound WhatsApp Leads",
      "type": "Incoming from Unknown Contacts",
      "status": "Live",
      "enabled": true,
      "archived": false,
      "created_at": 1700000000000,
      "ai_mode": true,
      "language": "en",
      "enabled_channels": ["whatsapp", "instagram"]
    }
  ],
  "next_cursor": null
}
```

---

## Success and error responses

Every JSON response carries a `success` flag so you can branch on it without parsing status codes.

A successful response is `success: true` plus the data for that endpoint (the field name varies — `campaigns`, `contacts`, `data`, and so on):

```json
{
  "success": true,
  "campaigns": []
}
```

A failed response is `success: false` with a human-readable `error` message and usually a numeric `error_code` that matches the HTTP status (not always: see [Errors & Pagination](errors-and-pagination.md)):

```json
{
  "success": false,
  "error": "Invalid cursor",
  "error_code": 400
}
```

Always check `success` (or the HTTP status) before reading the data. See [Errors & Pagination](errors-and-pagination.md) for the full status-code table and how to page through large result sets.

---

## Rate limits

Authenticated requests are limited to **300 requests per minute** per API key. There is also a wider ceiling of **1,200 requests per minute per account**, counting every authenticated request made for that account.


If you go over either limit, you get a `429` response:

```json
{
  "success": false,
  "error_code": 429,
  "error": "Rate limit exceeded. Please try again later."
}
```

Back off and retry after a short wait. You can also check your current usage at any time with `GET https://api.connect.bybloomlabs.com/v1/api-keys/usage`, which returns how many requests you have used in the current window and when it resets — useful for building client-side throttling. See [API Keys](api-keys.md).

---

## Resource guides

The resource groups below each have their own guide with the exact paths, request fields, and response shapes.

| Resource | What it covers |
|---|---|
| [AI Agents](agents.md) | Create and configure AI Agents: settings, active hours, knowledge, tagging rules, tools, media and drafts |
| [Entry Points](entry-points.md) | Decide which AI Agent answers a new conversation: channel defaults, one Agent per WhatsApp number, keyword, comment and follower rules |
| [Broadcasts](broadcasts.md) | Create, price, launch, pause and duplicate one-off sends to a contact list |
| [Campaigns](campaigns.md) | Create, update, duplicate, enable, archive, and inspect campaigns and their bot configuration |
| [Contacts](contacts.md) | Create, look up, list, update, import, tag, and delete contacts |
| [FAQs](faqs.md) | Manage the question-and-answer entries your AI assistant uses, and link them to AI Agents |
| [Knowledge Base](knowledge-base.md) | Import websites and documents into your AI's knowledge and bundle FAQs into groups |
| [Tasks](tasks.md) | Create and manage CRM tasks, board stages, and task types |
| [Automations](automations.md) | List, read, create and edit automations as drafts, switch them on and off, file them in folders, read their run history and the step catalogue |
| [Messages](messages.md) | Send outbound messages and read conversation history |
| [Appointments](appointments.md) | Book, reschedule, cancel, and delete appointments |
| [Channels](channels.md) | Connect and disconnect messaging channels, buy numbers, and set which AI Agent answers new conversations on each channel |
| [Templates](templates.md) | Create, submit, and check the approval status of WhatsApp message templates |
| [Analytics](analytics.md) | Read daily message-event stats, credit usage, and AI cost rollups |
| [Webhooks](webhooks.md) | Register endpoints to receive real-time event notifications |
| [Team](team.md) | Manage team members, invitations, roles, permissions and departments |
| [API Keys](api-keys.md) | Inspect, rotate, and revoke your API key, check rate-limit usage, and create extra keys with limited access |

### Agents, Entry Points and Broadcasts

AI Agents, Entry Points and Broadcasts are all in the published OpenAPI specification, so you can browse their exact fields and run live requests against them in the [API explorer](reference.md). Each has its own guide: [AI Agents](agents.md), [Entry Points](entry-points.md) and [Broadcasts](broadcasts.md).


---

## Reading these docs as Markdown

Every page in this documentation has a plain-Markdown twin: take the page address and add `/index.md` to the end. So this page is also available at `https://docs.connect.bybloomlabs.com/api/getting-started/index.md`, and it comes back as plain text rather than a web page — handy when you want to paste a page into an AI assistant or pull it into a script.

For an AI assistant or a script that should read the whole set, there are two ready-made files:

- `https://docs.connect.bybloomlabs.com/llms.txt` — the index: every page with a one-line summary and a link to its Markdown twin, grouped the way the sidebar is.
- `https://docs.connect.bybloomlabs.com/llms-full.txt` — the entire documentation in one Markdown file. Each page starts with its title and a `Source:` line holding the page address, so an assistant can cite where an answer came from.

Both exist for every language too, under the language prefix (`https://docs.connect.bybloomlabs.com/nl/llms.txt`, `https://docs.connect.bybloomlabs.com/es/llms-full.txt`, and so on). Give your assistant the `llms.txt` address and it will fetch the pages it needs, or hand it `llms-full.txt` when it should have everything in context at once. They are rebuilt with every documentation change, so they never go stale.

To walk the pages yourself instead, `https://docs.connect.bybloomlabs.com/sitemap.xml` lists every page we publish. Fetching these addresses directly is the most reliable way to reach the documentation from code.

None of this needs an API key: the Markdown twins, the two `llms` files and the sitemap are the whole interface.

---

## Next steps

- [Authentication](authentication.md) — pick the right auth method for your integration.
- [Errors & Pagination](errors-and-pagination.md) — handle failures and page through results.
- [API Access](../integrations/api-access.md) — generate your key and see worked examples.
