# P21: Role first screens, arrival, finish and the lead studio (2026-12-10)

Ask (Angelo): every role gets a calm first screen like the CEO's Simplified view (Keynote-like simplicity), a quotation
PDF, the offline branches merged; on top of that, an arrival that feels like joining a premium tech company, a
motion and finish pass across the app, and for department leads a dashboard generated from what they ask to see plus a
straight report of the day, week or month.

Decisions (2026-12-10, confirmed):
- **Landing:** every role lands on its own first screen (rep `/today`, managers "My department today", HR People Hub
  Overview, CEO Command Deck); the Home feed is one tap away. This replaces "every role lands on /home" (P11), so
  CLAUDE.md is updated when 21.0 lands.
- **Purchasing and logistics managers:** their team figures come from modules they already open (late POs, on-time
  deliveries, supplier delays); no Scoreboard access and no RBAC change.
- **Order:** E, 21.0, A, B, C, D, F, H1, G, H2, I (changed 2026-12-10: the effects foundation H1 moves ahead of the
  arrival G, because G is built from its pieces).
- **Quote PDF:** server-side reportlab PDF plus a print view; terms from a PLACEHOLDER rule, editable per quote.
- **Finish ask (2026-12-10, second round):** an iOS-style glass finish (Liquid Glass look), the React Bits components
  named below, a luxurious welcome after sign-in, a compact branch menu people can switch on, an admin-only personal
  background, and one control that turns animations and effects down or off for people who prefer that or whose
  device is slow. Detail in "H1/G/H2 detail" below.

Design approach:
- **One pattern:** today's few numbers, then at most 3 "things that need you" (each a link to a list filtered to exactly
  that item), then the role's common tasks as shortcuts. Extracted from `pages/dashboard/Simple.jsx` into a shared
  `components/today/` kit; Simple becomes its first consumer.
- **One registry:** every number and "needs you" item comes from one backend registry of sections
  (`app/modules/today/`), each section naming the module and action it needs. Role screens, the lead studio and the
  summaries all read it, so the AI never invents a number and a role never sees one it can't open.
- **One definition each:** before any screen, the duplicated definitions found in the scan are folded back to one
  (list in 21.0). Numbers on first screens match Command Deck and Scoreboard because they call the same functions.
- **Leave and overtime approval (changed 2026-12-10: "keep HR and/or CEO as approver"):** the chain becomes department
  head, then HR (`authority_matrix` `leave`/`overtime` = `[dept_manager, hr_officer]`). The existing rule that nobody
  approves their own request does the rest, with no new engine code:
  - a staff member's leave: department head, then HR;
  - a department head's leave: HR only (their own step is dropped);
  - HR's own leave, or the HR head's: both steps are theirs, so it goes to the CEO (the chain's fallback);
  - overdue steps already escalate to the CEO after 48 h (`reminders.escalate_to_role`).

  A stored matrix moves only when its leave/overtime chains are still the untouched default (same pattern as the
  FIN-18 `admin_request` migration in `seed/rules.py`); an edited one is left alone. The comments in
  `rules/authority.py:47` and `seed/roles.py:63` are rewritten to match. Lands in 21.0.
- **On hold:** Operations overview (blocked, see below); statutory rates and BIR company details stay PLACEHOLDER.

## Phases (one branch and one PR each; never push to `main`)

Recommended order: E first (both offline branches merge cleanly today, 0 conflicts each, and they touch the same files
as A to C), then 21.0, A, B, C, D, F, then G, H, I.

- [x] **E Offline-first merge and test** (`p20-offline-backend`, `p20-offline-web`): rebase both on `main` (15 commits
      behind, `git merge-tree` shows 0 conflicts), run API and E2E suites, then test offline end to end: clock-out,
      posts, comments, tasks, visits, job reports and expense claims made offline keep their original time and show
      "Sent offline, delivered". Write up what passed and failed in `docs/qa/p20-offline-test-2026-12-xx.md` before
      opening the PRs. Add the missing P20 row to `docs/plan/README.md` and a Status section to `phase-20`.
- [x] **21.0 Foundations** (`p21-foundations`, small, lands before A; built 2026-12-10):
      - One definition each:
        - open tasks: `comms/tasks.ACTIVE`; Home's tile at `activity/router.py:381` uses it.
        - waiting on me: `core/approvals.waiting_on`; remove the copies at `activity/router.py:331` and
          `activity/brief.py:59`.
        - open quotation: `sales/quotations.OPEN` vs `dashboard/router.py:22` `OPEN_Q`. They disagree on `rejected`;
          proposal: rejected is not open.
        - open deal: export `OPEN_STAGES` from `sales/pipeline.py`.
        - open work order: `service/common.WO_OPEN`. Fixes the brief bug at `activity/brief.py:42`, which misses en
          route and on-site jobs.
      - Fix the audit's number disagreements on the same pass: SVC-1 (Deck vs Service Bay tickets and SLA), SVC-3
        ("waiting" must mean waiting on me), SVC-4 (funnel 266.7% vs 100%), SALES-8 (1991.7% attainment).
      - `mine=true` filters on `GET /opportunities` and `GET /quotations`.
      - A visit `overdue` flag: planned, `planned_at` before now, not checked in.
      - `today/registry.py` (section type, RBAC check, `build(user, day)`), `GET /api/today` (the caller's screen) and
        `components/today/` (`TodayScreen`, `TodayFigure`, `NeedsYou`, `Shortcuts`, `useCountUp`).
      - Fix label truncation: `truncate` becomes a 2-line clamp, checked at 375 px. This fixes "Waiting for your
        approv…" at `Simple.jsx:20`.
      - Shared `lib/landing.js`, the one map from role to landing path and phone tab, read by `App.js` and `BottomBar`
        (`ROLE_FIRST` moves there).
      - Leave and overtime chain to department head then HR, with the guarded migration (see Decisions). Tests in
        `test_hr.py`: staff leave has 2 steps, a department head's has HR only, an HR officer's goes to the CEO, and
        an edited stored matrix is not overwritten.
- [x] **A Sales rep first screen** (`p21-sales-rep-home`, built 2026-12-10: `today/sections/sales.py`):
      - Today's visits in time order, with the Overdue flag.
      - Open deals and quotes waiting on the next step. Next step is derived: draft not sent, approved not sent, sent
        with a follow-up due, quoted deal gone quiet.
      - Tasks due.
      - My KPIs vs target, from `/kpi/me`.
      - Shortcuts: clock in (`useClock().begin`), check in to the next visit, new quote, search customer (opens Search
        filtered to customers).
      - Lands at `/today` for `sales_rep`/`field_rep`; Fieldwork stays the phone tab. Fixes SALES-3, SALES-7, SALES-19.
- [x] **B Department manager "my department today"** (`p21-dept-today`, built 2026-12-10: `today/sections/department.py`, `today/team.py`) for salesmgr, service, purchasing, logistics and
      finance managers:
      - Team KPIs vs target: `kpi/router.department_dashboard`, scoped by `visible_departments`.
      - Workload per person. New `GET /api/today/team/workload` counts active tasks (`ACTIVE`), open jobs (the
        `open_jobs` count from `service/dispatch.py:65`) and open deals (`OPEN_STAGES`) per department member, using
        those existing functions.
      - Approvals waiting on me (`waiting_on`) and the department's issues (sections per department). Examples: late
        POs, late customer orders, past-SLA tickets, overdue invoices.
      - Wired into `lib/landing.js` and the phone tab.
- [x] **C HR overview at the top of People Hub** (`p21-hr-overview`, built 2026-12-10: `today/sections/hr.py`, `pages/hr/Overview.jsx`): `/hr` opens on Overview, with the tab strip
      below.
      - Headcount: `/hr/departments`.
      - In and out today: `/hr/attendance/board`.
      - Flagged clock-ins. New `GET /hr/attendance/flagged` reads `clock_in_status: flagged`; `/ai/reviews` gains an
        `action` filter for face checks.
      - Leave and overtime pending, each with `waiting_on`: who it waits on, view only.
      - Payroll run status and held inputs (`/hr/payroll/runs`, `/hr/payroll/inputs?status=pending`). Fixes FIN-23.
      - Contracts and probations ending in 30 days. New `probation_end` and `contract_end` fields on employees;
        probationary staff default to hire date + 6 months under the PLACEHOLDER rule `hr_probation_months`; logged
        in CLIENT-BLOCKERS.
- [x] **D Command Deck Full view as slides** (`p21-command-deck-slides`, built 2026-12-10: `dashboard/deck.py`, `pages/dashboard/Deck.jsx`): Full view becomes 4 slides (Sales, Money,
      Operations, People), each fitting one screen, moved between with `TAB_ROW` tabs, swipe on phones and arrow keys
      on desktop. Simplified stays the default. Every tile links to a filtered list (SVC-2), fixing the unfiltered
      links the scan found:
      - In `simple.py`: open orders, open tickets, late orders, late POs and stock.
      - In `Dashboard.jsx` `KPI_LINK`: sales_mtd with no date, open POs, deliveries and inventory.
      - In `CeoView.jsx`: the money tiles.

      The duplicate blocks in SVC-6 go.
- [x] **F Quotation PDF and print** (`p21-quote-pdf`, built 2026-12-10: `sales/quote_pdf.py`, `sales/terms.py`,
      `pages/sales/QuotePrint.jsx`, "Edit terms" on a draft through `PUT /quotations/{id}` with `terms` and no lines;
      validity days stay in the existing `quotation_validity_days` rule rather than a second copy in `quotation_terms`;
      VAT on the quote uses `finance/queries.sales_tax_rate`, the same rule invoices use): `GET /api/quotations/{id}/pdf` rendered with reportlab, reusing
      the `finance/bir_render.py` approach. It carries:
      - JB Elite logo. Copied into `backend/app/assets/` because Emergent deploys only backend/ and frontend/.
      - Line items, discount, totals, validity and terms.

      Two parts of it are PLACEHOLDER until the client confirms them:
      - The quote model has no terms, payment terms or VAT. They come from the rule `quotation_terms` (PLACEHOLDER),
        which can be overridden per quote.
      - Validity shows the date it was sent, or "30 days from issue" on drafts.

      A print view on `QuoteDetail.jsx` uses the invoice `document.css` pattern. Fixes SALES-4.
- [x] **H1 Effects foundation** (`p21-effects`, before G): the "Motion and effects" setting (Auto, Full, Light,
      Off) and the one reader every animation goes through, the glass surface on the app's chrome, the React Bits
      ports, the compact branch menu and the admin background. Starts with a half-day glass spike with a go/no-go.
      Detail below.
- [x] **G Arrival: sign-in, welcome and first-login onboarding** (`p21-arrival`, built 2026-12-10: `pages/Login.jsx`,
      `components/arrival/Welcome.jsx`, `components/onboarding/`, `lib/arrival.js`, `lib/prefetch.js`; spec
      `e2e/tests/p21-arrival.spec.js`):
      - Sign-in: a quiet, cinematic page. The logo resolves out of the JB-blue glow, then the glass form rises in
        with a Specular "Sign in" button. The demo-role grid is grouped by department.
      - Welcome after every sign-in: the luxurious pre-loader (detail below). It only covers real loading.
      - First login: a short full-screen onboarding of 5 "chapters" in the Stepper, skippable at any point.
        1. Welcome by name, with role, team and manager.
        2. "Your day starts here": a preview of their own first screen.
        3. Make it yours: photo, theme, Motion and effects, menu Compact or Normal, sounds and haptics (admins also
           pick a background).
        4. Permissions, each explained before the browser asks: notifications, location for clock-in, the privacy
           notice (`privacy_notice`), and 2FA. 2FA moves here, which fixes PLAT-20.
        5. Hand off to the existing spotlight tour (`lib/tour.jsx`), trimmed to the role's steps.
      - Progress is saved in a new `prefs.onboarding` (step, done_at) so it resumes on any device. It is skipped under
        `navigator.webdriver`. Replay from the Me sheet and Help.
- [x] **H2 Finish: rollout and polish** (built 2026-12-10 in three branches: `p21-finish-actions`, `p21-finish-screens`, `p21-finish-polish`):
      - The component placements in the table below, page by page.
      - Motion lives in `lib/motion.js`, which already wraps GSAP; `@gsap/react` is installed but unused.
      - Additions: a shared `Skeleton`, number count-up on figures, staggered rise-in on first screens
        (`useRiseIn`, which exists but is unused), route transitions with an exit, one spring for sheets, and press and
        success states (approve morphs into a check, with `cue("approve")`).
      - Every animation reads the effects level from `lib/effects.js` (which folds in `prefers-reduced-motion`).
      - Polish: the theme-color mismatch (PLAT-21), bars covering inputs (PLAT-10, SALES-21), duplicate clock-in
        prompts (PLAT-3, SALES-3, FIN-18) and the 404 page (PLAT-6).
      - Taste rules stay: one accent, tone steps in dark mode, P14 outlines in light mode only, no resting shadows in
        dark mode. The one exception is glass chrome, which gets a 1 px specular edge in both themes.
- [x] **I Lead studio: generated dashboard and intelligent summary** (`p21-lead-studio`, built 2026-12-10: `today/studio.py`, `today/facts.py`) for department leads (LEAD
      roles, HR and the CEO):
      - **Generated dashboard:** the lead types what they need to see today, or picks suggested chips. The planner
        maps the request onto registry sections the person may view.
        - With the mock, that mapping is keyword based. With a provider it runs as a new AI task, `lead_dashboard`
          (category `reasoning`), and returns a layout spec only: section keys, chart type, period and order.
        - Numbers always come from the registry and are rendered by fixed components. The AI never writes figures.
        - Views can be saved, renamed and pinned. They are stored in `dashboard_views` per user, and one can be set
          as the first screen.
      - **Intelligent summary:** `GET /api/today/summary?period=day|week|month` compares the period with the one
        before from registry facts, built template first, then optionally rewritten by a model (AI task
        `period_summary`). Every line cites `sources`, like `activity/brief.py` and `dashboard/advisor.py`.
        - Output: headline, what moved, what needs you, what to watch.
        - Shown on the lead's first screen. An optional weekly or monthly push and email digest follows the existing
          `ceo_daily_digest` job pattern.

## H1/G/H2 detail: effects, glass, components, welcome (2026-12-10)

### Motion and effects setting (H1)

One control in Account > Settings > Appearance, a Rubber Segment labelled "Motion and effects": **Auto** (default),
**Full**, **Light**, **Off**.

| Level | Glass | Ambient backgrounds and particles | Motion |
|---|---|---|---|
| Full | Refraction on Chromium, frosted blur on Safari and Firefox | On (where offered) | Everything |
| Light | Frosted blur on the top and bottom bars only, lower blur | Off | Fades of 120 ms or less, no travel, no springs |
| Off | None: solid surfaces, no `backdrop-filter` | Off, canvases never mounted | None: no animations or transitions, counters show the final value |

- **Auto** resolves per device, in this order:
  - The OS asks for reduced motion: Light (today's behaviour).
  - Save-Data, `deviceMemory <= 2` or `hardwareConcurrency <= 4`: Light.
  - A frame probe in the first 2 s after load: a median frame over 24 ms (under about 40 fps) drops this device to
    Light and remembers it in `jb_effects_probe`.
  - Otherwise Full.
- **Stored** in `prefs.effects` (`PrefsIn` pattern `^(auto|full|light|off)$`) so it follows the person, and mirrored
  in `localStorage.jb_effects` so it applies before sign-in and before `/auth/me` returns (no flash of motion).
  Applied as `html[data-effects="full|light|off"]`.
- **One reader:** new `lib/effects.js` (`useEffects()`, `effectsLevel()`, `reducedMotion()`, true for Light and Off).
  These all move to it:
  - The 7 JS files that call `matchMedia("(prefers-reduced-motion…)")` today: `lib/motion.js`, `haptics.js`,
    `pullToRefresh.js`, `useSwipeDismiss.js` and the motion components.
  - The `motion` library through `<MotionConfig reducedMotion>` at the root.
- **CSS:** the 21 `@media (prefers-reduced-motion: reduce)` blocks in `index.css` and Tailwind's `motion-reduce:` and
  `motion-safe:` variants must also follow the attribute:
  - A small PostCSS step in `craco.config.js` copies each reduce block under `html[data-effects="light"]` and
    `html[data-effects="off"]`.
  - `tailwind.config.js` redefines the two variants with `addVariant`.
  - Off adds one backstop rule: `html[data-effects="off"] *, ::before, ::after { animation: none !important;
    transition: none !important }`.
  - Safe because no code waits on `transitionend` or `animationend` (checked 2026-12-10). Any new handler needs a
    timer fallback.
- **Haptics and sounds** stay their own "Sounds and haptics" pref; Off does not mute them.

### Glass surface (H1)

- **Component:** `components/ui/glass/GlassSurface.jsx`, adapted from React Bits' Glass Surface. It refracts through
  an SVG displacement map on Chromium. On WebKit and Firefox, which can't run that filter on a backdrop, the component
  already detects the engine and falls back to frosted blur. So iPhone and Mac Safari get frosted glass, never broken
  glass.
- **Tokens:** `--glass-tint`, `--glass-blur`, `--glass-edge` and `--glass-shine` in `index.css`, for light and dark.
- **Used only on chrome that floats over content:**
  - TopBar, BottomBar and Sidebar.
  - Sheets: AdaptiveSheet, the Me sheet, Search, JB AI.
  - Menus and popovers, toasts, the sign-in card and the welcome.
- **Never on list cards, table rows or anything that scrolls in numbers:** blur there costs frames and hurts
  reading.
- **Readability:** text on glass keeps 4.5:1. The tint has an opacity floor per theme, and the axe spec runs with glass
  on.
- **PWA:** the `theme-color` meta follows the glass bar's resting colour (fixes PLAT-21). The installed iOS app
  already draws under the status bar (`black-translucent`), so the top bar's glass reaches the top edge.

### React Bits components: porting rules (H1)

- **Source:** all 19 named pieces exist on reactbits.dev (checked 2026-12-10). Copy each from its JS-TW registry entry
  (`https://reactbits.dev/r/<Name>-JS-TW.json`) into `components/ui/motion/`, the way `SlideCommit` and `HoldButton`
  were. Keep the "after React Bits' X" header comment.
- **License:** MIT + Commons Clause. Using the components inside JB Elite One is fine; the clause only forbids
  selling the components themselves. Note it in `docs/handbook/product/decisions.md`.
- **No new icon library:** `@hugeicons/*` (used by Magic Bento, Animated List, Stepper, Branched Menu, Glide Select,
  Fuse Button, Thought Line, Slide Commit) is swapped for `lucide-react`.
- **`motion` stays a lazy chunk:** Rubber Segment, Squish Switch, Status Mark, Thought Line and Slide Commit import
  `motion/react`. Their springs are rewritten in CSS or GSAP, because GSAP is already in the main bundle. If a port
  turns out too costly, fall back to `LazyMotion` with features loaded async.
- **Lazy chunks:** the canvas pieces load on demand: Ghost Fibers, Dot Grid, Magic Bento particles and the Glass
  Surface displacement builder.
- **Every port must:**
  - use the theme classes (`white`, `ink-*`) and one JB-blue accent;
  - keep existing test ids and accessible names, and keep the native role (`radiogroup`, `switch`, `listbox`,
    `button`);
  - work fully from the keyboard;
  - read `useEffects()` and render its end state under Light and Off.
- **Budget:** the main bundle grows by 25 KB gzip at most across H1 and H2. Measure with `source-map-explorer` and
  put before and after numbers in each PR.

### Where each component goes

| Component | Where | Replaces or joins | Light / Off |
|---|---|---|---|
| Glide Select | Desktop selects with 12 options or fewer (filters, status, period, company picker), through one switch inside `NativeSelect` so all 9 files get it | The desktop look of `NativeSelect`; phones keep the native picker (iOS wheel), long lists keep server-search pickers | Same menu, no glide |
| Fuse Button | Reversible one-step actions that show an Undo toast today: Approve and Reject on the Sign-off Desk, mark a task done, archive a post, send a reminder | The toast from `lib/undo.js` `deferWithUndo`. The timing (about 6 s, sent at the end or on tab close) is unchanged; the fuse burns inside the button | Plain "Undo" with a seconds count |
| Hold Button (exists) | Extended to irreversible deletes: void an invoice, delete a draft, cancel a PO, remove a portal domain, deactivate a user | Joins the existing confirm sheets on phones | Fill shows without rising |
| Slide Commit | Payouts, where money leaves: mark a payroll run paid, commission payout, release a cash advance, petty cash disbursement, release an approved direct payment. Approvals still come first; the slide only carries out the payout | Hold on "Mark paid" moves to Slide; the clock card's slide upgrades to the spin-then-done-pill version. Mouse drag on desktop, Enter or Space on the keyboard | A button plus the existing confirm |
| Lattice Loader | The JB AI working row, steps inside `MultiStepLoader`, the welcome's loading line, page loads over 600 ms | `ShinyText` on "JB AI is working" | Static cells and a clock |
| Rubber Segment | Every 2 to 4 option toggle: Command Deck Simplified and Full, day, week and month periods, feed People and System, theme, Motion and effects, menu Compact and Normal | The theme radio grid in `Settings.jsx` and similar segment rows | Thumb jumps |
| Status Mark | Task status (Not started ring, In progress arc, Done check) in task lists and the itinerary; approval steps in `Timeline`; offline outbox items (queued, sending, delivered); integration card health | The task checkbox glyph and status dots | Final glyph, no morph |
| Squish Switch | Every on/off toggle: the shadcn `Switch` wrapper (3 files), notification and sound settings, boolean rules in Control Room | `Switch` | Plain switch |
| Thought Line | JB AI agent steps (live steps with a running clock fold into one line such as "Looked at 3 things, 4.2 s"); the lead studio planner (I) | The current JB AI step list | Folded line, no clock tick |
| Specular Button | Glass hero buttons only: Sign in, the welcome's "Let's go", onboarding Next. One per screen at most | Primary button on those screens | Plain primary button |
| Magic Bento | Command Deck Simplified tiles and the number row on role first screens (A to C). Particles on Full and desktop only | Current tile grid | Grid with no glow or particles |
| Animated List | Alerts page and Notifications popover, Sign-off Desk queue, morning brief items | `useArrivals` where both apply (one way to do it) | Rows just appear |
| Stepper | The onboarding chapters (G); later the payroll new-run and import wizards | Nothing yet | Steps change without the slide |
| Star Border | The single primary call to action on empty states, the Install app card | `MovingBorder` (keep one of the two, not both) | Still ring |
| Spotlight Card | First-screen cards, integration cards, report cards. Desktop mouse only | Wraps the existing `useSpotlight` | No light |
| Branched Menu | Sidebar in Compact mode (below) | Nothing; Normal stays the current sidebar | No grow or line draw |
| Ghost Fibers, Dot Grid | Admin background (below) | Nothing | Not mounted |

### Compact menu (H1)

- **Setting:** `prefs.nav`, `normal` (default) or `compact`. Shown as a Rubber Segment in Appearance and a small
  toggle at the sidebar's foot.
- **Compact:** a Branched Menu over `nav.js` `NAV_SECTIONS`.
  - Sections form a trunk; opening one sprouts its modules, and a line draws to the open page.
  - The sidebar is narrower and keeps only one section open at a time.
  - It still shows only the modules the person can open.
- **Phone drawer:** follows the same choice.
- **Keyboard:** arrow keys move, Enter opens. Link text, `href`s and test ids stay the same, so the specs that click
  navigation keep working.

### Admin background (H1)

- **Setting:** Settings > Appearance > Background: None (default), Dot grid or Ghost fibers. Stored in
  `prefs.background`.
- **Who:** offered only to roles in the new rule `appearance_backgrounds` (PLACEHOLDER, default `["super_admin"]`).
  Admins can add roles, such as the CEO, in Control Room. `PATCH /auth/me/prefs` refuses the value for anyone else.
- **Rendering:** behind the main content at low intensity, under the glass bars (where the glass shows best).
- **Limits:**
  - Desktop (lg and up) and Full only.
  - Paused when the tab is hidden.
  - Device pixel ratio capped at 1.5.
  - A lazy chunk.

### Welcome pre-loader (G)

- **When:** after each sign-in. A full-screen glass layer over the aurora:
  - the logo resolves from the glow;
  - "Good morning, {first name}" (time of day in the company `TIMEZONE`), with role and today's date;
  - a Lattice Loader line, "Getting your day ready".
- **It only covers real work:** during it the app prefetches `/auth/me`, `/api/today`, the runtime config and the
  role's first-screen chunk.
  - It leaves when that work is done and at least 900 ms have passed (Full), with a hard cap of 2.5 s.
  - A tap or Esc skips it.
  - Light shows a 300 ms fade. Off shows no welcome at all.
- **When it is not shown:**
  - On reloads or token refresh (a `sessionStorage` flag); it is shown once per sign-in.
  - On an installed-app cold start with a valid token: logo only, and only while loading.
  - Under `navigator.webdriver`, unless `localStorage.jb_force_welcome` is set (one spec does that).

### Making sure it works

- **Sitewide, not a showcase** (user, 2026-12-10): every effect applies across the whole staff app.
  - The glass is one shared class on all chrome in every shell: bars, sidebar, sheets, dialogs, popovers, selects
    and toasts.
  - Every animation, including CSS keyframes, reads `lib/effects.js` through a `data-effects` attribute on `<html>`.
  - The admin background sits behind every page.
  - A change in Appearance applies at once, with no reload.
  - `e2e/tests/p21-effects.spec.js` walks five modules and checks the chrome and the attribute on each. With
    effects Off, it checks that no animations run.

- **Glass spike first** (half a day on a throwaway branch, before the rest of H1): Glass Surface on the TopBar,
  BottomBar and one sheet.
  - Run on: Chrome desktop, Mac Safari, iPhone Safari and the installed app, and Android Chrome (a real mid-range
    phone, or DevTools at 4x CPU).
  - Go if scrolling holds 55 fps or more on desktop and 45 fps or more at 4x CPU on Full.
  - Otherwise refraction stays on the two bars and sheets use frosted blur.
  - The result goes in the H1 PR.
- **New spec `e2e/tests/p21-effects.spec.js`:**
  - Off: `document.getAnimations()` is empty after interactions, there is no canvas, and the bars compute
    `backdrop-filter: none`.
  - Light: no canvas and no travel.
  - The choice survives a reload and a second browser (prefs).
  - Auto with Playwright `reducedMotion: "reduce"` resolves to Light.
  - Compact menu: every visible module is still reachable.
  - Background: only the allowed roles see it, and the API refuses others.
- **Unit tests (Jest and RTL) per component:** the keyboard path and the end state under Off.
- **Full E2E suite twice:** once as now, and once with `E2E_EFFECTS=off` (storage state sets `jb_effects`). This
  proves no test or feature depends on animation timing. The Fuse Button keeps the `deferWithUndo` timing the specs
  already wait out.
  - The 7 `selectOption` calls move to a `pick()` helper that works on the native `<select>` and the Glide Select
    alike.
- **Accessibility:** the axe spec (`a11y.spec.js`) runs in light and dark with glass on, at Full and at Off.
- **Performance:** Lighthouse on `/login` and one first screen before and after. The score may drop 5 points at most.
  Bundle numbers go in each PR.
- **Manual:**
  - `qa-tester` on H1, G and H2.
  - Screenshots at Full, Light and Off in both themes.
  - The device list from the spike.

## Backend endpoints

| Endpoint | New or reused | Phase |
|---|---|---|
| `GET /api/today` | new; assembles registry sections for the caller | 21.0 |
| `/activity/home`, `/kpi/me`, `/opportunities/board?mine`, `/comms/tasks?mine` | reused inside sections | A |
| `/opportunities?mine`, `/quotations?mine`, visit `overdue` | new filters and flag | 21.0 |
| `/kpi/dashboard` (`department_dashboard`), `/approvals/inbox` | reused | B |
| `GET /api/today/team/workload` | new, built from existing counters | B |
| `/hr/departments`, `/hr/attendance/board`, `/hr/leave`, `/hr/overtime`, `/hr/payroll/*` | reused | C |
| `GET /hr/attendance/flagged`, `/ai/reviews?action=` | new | C |
| `/dashboard/ceo`, `/dashboard/simple` | reused; links fixed | D |
| `GET /api/quotations/{id}/pdf` | new | F |
| `PATCH /auth/me/prefs` gains `effects`, `nav`, `background` (role-checked) | extended | H1 |
| `PATCH /auth/me/prefs` gains `onboarding` | extended | G |
| `POST /api/today/studio/plan`, `GET/POST/DELETE /api/today/views` | new | I |
| `GET /api/today/summary?period=` | new | I |

New RBAC rules for the `today` module: a section is shown only when `can(section.module, section.action)`, and lists
are always scoped to the caller (own items, or the departments they head). The agent `DENY` list in
`ai/agent/catalog.py` gets `today/studio` writes.

## Files touched (main ones)

- **Backend:**
  - New `app/modules/today/`: `registry.py`, `sections/`, `router.py`, `summary.py`, `studio.py`.
  - Changed: `sales/quotations.py`, `sales/pipeline.py`, `field/visits.py`, `activity/router.py`, `activity/brief.py`,
    `dashboard/simple.py`, `dashboard/router.py`, `hr/employees.py`, `hr/time.py`, `modules/ai/router.py`,
    `auth/router.py` (prefs), `ai/router.py` (`task_categories`), `seed/rules.py` (new PLACEHOLDER rules),
    `seed/roles.py` (the comment).
- **Frontend:**
  - New `components/today/*`, `pages/today/`, `pages/hr/Overview.jsx`, `pages/sales/QuotePrint.jsx`,
    `components/onboarding/*`, `lib/landing.js`, `lib/effects.js`, `components/ui/glass/GlassSurface.jsx`, the React
    Bits ports in `components/ui/motion/`, `components/layout/BranchedNav.jsx`, `components/layout/AppBackground.jsx`,
    `components/arrival/Welcome.jsx`.
  - Changed: `pages/dashboard/Simple.jsx`, `Dashboard.jsx`, `CeoView.jsx`, `App.js`, `BottomBar.jsx`, `Login.jsx`,
    `lib/motion.js`, `lib/haptics.js`, `lib/pullToRefresh.js`, `lib/useSwipeDismiss.js`, `lib/undo.js`, `index.css`,
    `tailwind.config.js`, `craco.config.js`, `Sidebar.jsx`, `TopBar.jsx`, `BottomBar.jsx`, `AdaptiveSheet.jsx`,
    `NativeSelect.jsx`, `pages/account/Settings.jsx`, `public/index.html` (theme-color), `lib/tour.jsx`, `routeIndex.js` (every new page), `glossary-data/figures.js` (every new number),
    `lib/brand.js` and `core/rbac.py` together if a module is added.

## Testing

- **API (pytest):**
  - One test file per phase: `test_today.py`, `test_hr_overview.py`, `test_quote_pdf.py`, `test_lead_studio.py`.
  - RBAC: every role's `/api/today` holds only modules it can view.
  - Isolation: a rep never sees another rep's visits or deals; a manager sees only their own department's workload;
    HR sees no sales numbers.
  - Parity: a first-screen number equals the same figure from `/dashboard/simple`, `/kpi/dashboard` or
    `/service/sla`.
  - The studio planner (mock) never returns a section the user can't view.
- **E2E (Playwright):** `p21-*.spec.js` with feature IDs in titles, run at 1440 and 375 px in light and dark, for the
  demo logins `ceo@`, `rep.ph@`, `fse.ph@`, `purchasing@`, `logistics@`, `hr@`, `salesmgr@`, `service@` and
  `finance@`. Onboarding is skipped under webdriver, with one spec that turns it on.
- **Manual:**
  - `qa-tester` on each phase.
  - Screenshots per role go into each PR.
  - A truncation check at 375 px.
  - A reduced-motion check for G and H.

## On hold

- **Operations overview:** blocked on the client. It is unclear whether "Operations Engineer" means `service_engineer`,
  supply-chain staff (purchasing and logistics) or a new role. No role and no screen until they answer. Logged in
  CLIENT-BLOCKERS.
- **Statutory rates and BIR company details:** stay PLACEHOLDER until the accountant confirms them.

## Carried from P20 (UX review, 2026-12-10)

Small UI items found while testing offline, outside P20's scope. Fold them into the phase that owns the screen:
- The review queue shows the raw kind "expense_claim" in one row (Sign-off Desk, phase with D or F).
- Home's "Done for today" card truncates the times on narrow phones (21.0 / A).
- HR attendance cards truncate long place names (HR first screen).
- The flagged banner on a work order has an amber outline, against the no-outline rule in dark mode (service first screen).

## Status (documented 2026-12-10)
Go-ahead given 2026-12-10 ("just do everything"). Built and merged into the local integration branch `p21-live`:
every phase, E, 21.0, A to I, H1 and H2. Not built: archive a post and a commission payout slide (neither feature exists in the app; commissions are paid through payroll).
At hand-off the suites were green: API 900 of 900, E2E 454 of 454, Jest 82 of 82. A `qa-tester` round on H1, G and H2
found 13 bugs, all fixed (commit 8149b90). On request, `p21-live` was fast-forwarded into the local `main` (9c8a1df),
but the push to GitHub was refused; see "Things to know" below.

2026-12-10: second-round ask folded in (leave and overtime approver chain, H split into H1 and H2, glass, React
Bits components, welcome, compact menu, admin background, Motion and effects setting). When H1 lands, CLAUDE.md gains
the effects and glass rules and the motion table in `docs/handbook/developer/frontend.md` gains the new components.

## Open decisions (hand-off, 2026-12-10)

Each item is built with a default so nothing waits on it; the answer changes a setting or a small piece of code.
- **Onboarding for existing users:** onboarding shows once to everyone whose `prefs.onboarding` is not done or skipped,
  which includes every existing user, not only new ones. Default: keep it. Alternative: mark everyone done before
  go-live so only new users see it.
- **Two-factor sign-in:** offered during onboarding, not forced. Go-live still needs `MFA_ENFORCE=true` on staging and
  production.
- **Welcome wording:** the greeting after sign-in (time of day in the company `TIMEZONE`, then the person's first
  name) needs the client's approval of the wording.
- **Not built:** "archive a post" and a commission payout slide. Neither feature exists in the app (commissions are
  paid through payroll), so the client must say whether they want them added as new features.
- **Quotation terms:** the quote PDF reads its terms from the PLACEHOLDER rule `quotation_terms` until the client
  sends their standard terms.
- **PDF font:** the quote PDF (F) uses Helvetica, which cannot print non-Latin names (for example Chinese or Korean
  customer names). Fix when needed: bundle a Unicode font such as Noto Sans and register it in reportlab.
- **Real-device checks:** glass, haptics and the installed iPhone app are checked only in desktop Chrome and phone
  emulation. They still need a pass on a real iPhone and Android phone.

## Things to know (hand-off, 2026-12-10)

- **Push to GitHub refused:** `origin` is `https://github.com/devsbybloomlabs/jb-elite-one.git`, and git signs in as
  `theryanslvdr`, who has no write access (403). The SSH alias `github-bloomlabs` in CLAUDE.md is not set up on this
  Mac. The owner account `devsbybloomlabs` is signed in to `gh` but not active. To push, do one of these:
  - Run `gh auth switch -u devsbybloomlabs && git push origin main`, then `gh auth switch -u theryanslvdr`.
  - Give `theryanslvdr` write access to the repo.
  - Set up the `github-bloomlabs` SSH alias.
- **Old addresses:** H2c made unknown sub-paths show Page not found. Old sub-paths that saved links or backend links
  still use (for example `/intel/forecast`, `/sales/pipeline`, `/service/reports`, `/logistics/orders`) forward to the
  right page through `<Moved to=...>` routes in `RouteNotice.jsx`, keeping the query. A route that is renamed later
  needs a `Moved` alias too.
- **Backend reload:** a `--reload` restart hung while a browser held the live `/api/events/stream` open. The run
  command now has `--timeout-graceful-shutdown 3` (in CLAUDE.md).
- **iCloud:** the repo sits in the iCloud-synced Documents folder. iCloud puts empty `Icon` files inside `.git`
  (the last one broke `git fetch` with "bad object refs/Icon"; they are safe to delete) and hard-links
  `.git/logs/HEAD`, which blocks agents that work in separate copies of the repo. Moving the repo out of the synced
  folder stops both.
- **Known cosmetic issue (outside P21):** on a phone in light mode, the filter sheet's glass body looks grey next to
  its solid white footer.
- **Dev data:** E2E specs change the admin and QA prefs and restore them. One QA user (`usr_logofc`) was left at
  `{effects: "auto"}`, the closest restore possible. A test run without `SEED_ADMIN_PASSWORD` set locks nine demo
  accounts for 15 minutes (login lockout); clear `login_attempts` in the dev DB to undo it.
