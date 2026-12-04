# JB Elite public website

Static Next.js (App Router, TypeScript, Tailwind) site for the JB Elite public pages (P8b, WEB-01, WEB-02, WEB-03, WEB-05).
Output is a fully static export in `out/`, so it runs on any static host.

## Run

```bash
cd website
cp .env.example .env.local   # optional; defaults work for local dev
yarn install
yarn dev                     # http://localhost:3012
```

The contact and RFQ form posts to the backend at `NEXT_PUBLIC_API_URL` (default `http://localhost:8011`). Start the backend first, or the form shows the generic retry message.

## Build and serve

```bash
yarn lint
yarn typecheck     # tsc --noEmit
yarn build         # writes out/
yarn serve         # serves out/ on http://localhost:3012
```

## Environment variables

| Name | Default | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_API_URL` | `http://localhost:8011` | Backend base URL; the form posts to `/api/public/inquiry` |
| `NEXT_PUBLIC_PORTAL_URL` | `http://localhost:3011/portal/login` | Target of every "Customer portal" link |
| `NEXT_PUBLIC_SITE_URL` | `http://localhost:3012` | Base for canonical URLs, sitemap, robots and JSON-LD |

These are build-time values. Rebuild after changing them. None is a secret.

## Where content lives

All copy, product names, service list, contact details and image slots are in `content/`. Every client-supplied value is marked `PLACEHOLDER` in the file:

- `content/site.ts`: name, tagline, description, address, phone, email, hours, navigation
- `content/home.ts`: home hero, pillars, teasers, closing band
- `content/about.ts`: story, values, partner list (empty until confirmed)
- `content/products.ts`: product taxonomy, product names, summaries, image captions
- `content/services.ts`: service list and intro
- `content/contact.ts`: contact intro, RFQ intro, country list

Image slots are drawn placeholders (`components/ImageSlot.tsx`). When the client supplies photographs, put them in `public/` and swap the slot for `next/image`. Logo: `public/jb-logo.png` (copied from `assets/jb-logo-source.png`).

## Routes

`/`, `/about`, `/products`, `/products/test-handlers`, `/products/equipment`, `/products/spare-parts`, `/services`, `/contact` (`?type=rfq` opens the quote tab; `&product=<name>` prefills the first item), and a custom 404. `app/sitemap.ts` and `app/robots.ts` are generated at build time.

## Form behaviour (WEB-05)

- Two modes: "Contact us" (message of at least 5 characters) and "Request a quote" (add up to 50 part/quantity rows, or describe the need).
- Client validation mirrors the backend limits; the backend remains the authority. A 422 response maps its `detail` onto the matching field.
- A hidden `website` honeypot is sent empty. The backend answers the same 202 for accepted and dropped requests.
- Success shows the backend message. Any other failure shows a generic retry message.

## Deploy notes

- Static export (`output: "export"`, unoptimised images). Deploy the `out/` folder to any static host.
- Staging is planned on Vercel with the root directory set to `website`. Set the three `NEXT_PUBLIC_*` variables in the project settings before building.
- The backend must allow the site origin in `CORS_ORIGINS` for the form to work from a deployed domain.
- The domain (WEB-04) is out of scope; staging only.

## Tests

The Playwright spec lives at `e2e/tests/website.spec.js` (repo root `e2e/`). Run it against the static export:

```bash
cd e2e
E2E_SITE_URL=http://localhost:3012 E2E_API_URL=http://localhost:8011 \
  npx playwright test website --project=desktop
```

It needs `yarn build && yarn serve` in `website/` and the backend running with `DEMO_LOGIN=true` (the lead-queue check signs in as a staff user). The inquiry endpoint is capped at 10 requests per IP per hour, so the spec sets a unique `X-Forwarded-For` per test.
