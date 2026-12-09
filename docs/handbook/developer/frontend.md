# Frontend

The React app in `frontend/`: one SPA that serves the staff platform and, under `/portal`, the customer portal.

Stack: React 19, react-router-dom 7, Tailwind 3.4, CRA built with craco (`yarn start`, `yarn build`, `yarn test`), axios, shadcn/ui on Radix, sonner toasts, recharts, Leaflet maps, GSAP motion. The `@` alias maps to `frontend/src` (`craco.config.js`). Run it as in [local-setup.md](local-setup.md).

## Structure

| Path | Holds |
|---|---|
| `src/App.js` | Routes, lazy page imports, `Protected` and `Guard` |
| `src/lib/api.js` | axios instance, token storage, error wording, portal client |
| `src/lib/auth.jsx` | `AuthProvider`, `useAuth()` (`status`, `modules`, `can`, `reload`) |
| `src/lib/useApi.js` | `useApi(path, params)` data hook and `useDebounced` |
| `src/lib/` | `format.js`, `companies.js`, `geo.js`, `leaflet.js`, `motion.js`, `utils.js` |
| `src/components/layout/` | `AppShell`, `Sidebar`, `Breadcrumb`, `CommandPalette`, `NotificationBell`, `nav.js` |
| `src/components/ui/index.jsx` | Wrappers: `Button`, `Input`, `Select`, `Alert`, `Badge`, `PageHeader`, `Empty` |
| `src/components/ui/shadcn/` | Generated shadcn primitives (alert, badge, button, checkbox, command, dialog, input, label, popover, select, sheet, sonner, switch, tabs) |
| `src/components/ui/DataTable.jsx` | Shared table |
| `src/components/biz.jsx` | Business building blocks (below) |
| `src/components/bloom/`, `connect/` | BloomEngage and BloomConnect embeds |
| `src/pages/<module>/` | One folder per module, mirroring the backend |
| `src/pages/portal/` | Customer portal (own shell) |

## Routing and guards

- Every module page is `lazy()` loaded and mounted at `<module>/*` inside `<Protected>` (renders `AppShell`).
- `Protected` handles auth states: `loading` (splash), `error` (server unreachable, "Try again"), `anon` (redirect to `/login?next=`), `mfa_setup` (redirect to `/mfa-setup`).
- `Guard module="x"` opens a page only when the role can view the module and `/api/meta/nav` lists it (so feature flags hide tabs). `admin` is always listed.
- Routes outside modules: `/home`, `/notifications`, `/approvals/:id?`, `/ai/reviews`, `/assistant`, `/account/work/*` and `/account/settings` (the Account page; `/me/*` redirects to `/account/work/*`), `/help/*`, `/m/:key` (placeholder for unfinished modules). Unknown paths go home, the first permitted module.
- The sidebar, search and breadcrumbs read `components/layout/nav.js`. A new module needs an entry there as well as a route in `App.js`.
- Search (`Spotlight.jsx`, Cmd/Ctrl+K and the phone search pill) reads `components/layout/routeIndex.js`: a static `[path, title, keywords]` list per module plus pages fetched at open (rules, guides, tax forms, accounts). Add every new page or section tab there, or search will not find it. Results are filtered by the person's module access.

## Auth tokens

| Session | localStorage key | Set by | 401 behaviour |
|---|---|---|---|
| Staff | `jb_token` | `setToken` in `lib/api.js` | clears token, redirects to `/login?next=` |
| Customer portal | `jb_portal_token` | `portalApi` in `lib/api.js` | clears token, redirects to `/portal/login?next=` (not on the public portal pages) |

- Requests carry `Authorization: Bearer <token>`. A 403 with detail `mfa_setup_required` redirects to `/mfa-setup`.
- Staff and portal JWTs are different kinds (`typ: "portal"`); neither works on the other side's routes.
- File and export downloads opened in a new tab can pass `?token=` (backend allows it only for `/api/export/` and `/api/files/`).
- axios timeout is 60 s. Validation errors are turned into plain wording in one place (`lib/api.js`), so pages show `err` text directly.

## UI conventions

- **Wrappers first.** Pages import `Button`, `Input`, `Select`, `Alert`, `Badge` from `components/ui/index.jsx`, not from `ui/shadcn/` directly. Toasts use `sonner`.
- **Adding a shadcn component:** `npx shadcn@2.3.0 add <name>` (Tailwind v3 version; `components.json` style new-york, JS not TS, aliases to `@/components/ui/shadcn`).
- **`components/biz.jsx`** is shared by module pages: `SectionTabs`, `Status` and `statusLabel`, `FormDialog`, `useAction` (busy and toast around a call), `KeyVals`, `Figure`, `Tile`, `Card`, `Money`, `SkuPicker`, `CustomerPicker`, `FileInput`, `FileLink`, `TextArea`, `toMinor` and `fromMinor`.
- **Pickers search server-side.** The dev database holds hundreds of customers, so never load a fixed page into a dropdown.
- **Money** is minor units on the wire; convert with `toMinor` and `fromMinor`.
- Brand: JB blue `#1F99DD` on black and white; logo in `assets/` and `frontend/public/jb-logo.png`.
- **Names:** the modules show JB Elite One's own names (Home Base, Command Deck, Deal Room, Treasury and so on) with the plain name as a subtitle. One mapping in `lib/brand.js` (`brandName`, `plainOf`), mirrored in the module labels in `backend/app/core/rbac.py`: change both. Module keys never change. The assistant is JB AI (files still `Ace*.jsx`).
- **Info tips:** `components/ui/InfoTip.jsx` reads `lib/glossary.js`, whose data is in `lib/glossary-data/{columns,pages,actions,figures}.js` (`[what, how, action]` or `{title, text, how, action}`, lower-case keys). Add an entry for every new figure, column or key action. Tabs carry no tip.
- **Light and dark:** light mode has depth (grey page, white outlined cards with a soft shadow, bordered inputs); dark keeps the tone-step look with no outlines or resting shadows. Use the `white`/`ink-*` classes, `bg-inset` and `bg-panel`, not literal colours.
- **Controls:** `ui/NativeSelect.jsx` is the one select; `lib/tabs.js` (`tabClass`, `TAB_ROW`) is the one tab pill, laid out by `ui/motion/TabRow.jsx`; `ui/AdaptiveSheet.jsx` is a dialog on desktop and a bottom sheet on phones; `lib/useSwipeDismiss.js` makes any sheet swipe-dismissable; `ui/SwipeRow.jsx` swipes to approve or reject; `lib/scrollLock.js` (`useScrollLock(open)`) freezes the page behind every overlay (ref-counted; the guided tour uses the soft form); `lib/pullToRefresh.js`; `lib/haptics.js` (one on/off pref).
- **Undo:** `lib/undo.js` `deferWithUndo` runs an approve or reject behind a toast; the request goes out when the time is up (or when the tab closes). Tests must wait it out.
- **Me and clock:** `components/layout/MeSheet.jsx` is mounted once; call `openMe()`. `lib/clock.jsx` is the one clock (`useClock().begin("in" | "out")`) behind the top-bar button, `components/attendance/ClockFeedCard.jsx`, the Me sheet and the attendance page; `LocationHelp.jsx` explains allowing location per platform.
- **Live data:** `lib/live.js` `useLive(types, fn)` over `/api/events/stream`; `lib/runtimeConfig.js` for settings admins save in the hub.
- **PWA:** `public/manifest.json`, `public/sw.js` (bump the `jb-shell-vN` cache name when the shell changes; also handles push), `InstallCard.jsx` (Home, phones), `index.html` (`black-translucent` status bar).

## Customer portal shell

`pages/portal/Portal.jsx` is its own shell with its own routes, sign-in and token (`AuthPages.jsx`, `Orders.jsx`, `Machines.jsx`, `Pricing.jsx`, `Tickets.jsx`, `Users.jsx`, `ui.jsx`). Sections show or hide by the `portal_visibility` rule returned by the API. The portal never reuses the staff `AuthProvider`.

## Maps and embeds

- `MapView.jsx` (with `PlaceButton.jsx` and `lib/leaflet.js`) uses Leaflet with OpenStreetMap tiles by default; override with `REACT_APP_MAP_TILES_URL` or the tile address saved in the hub. Locations open inside the app, with the clock-in photo where there is one; there are no links out to OpenStreetMap.

> **Warning** Tiles from tile.openstreetmap.org are for dev and demo only. CARTO now needs a key. Pick a licensed tile source before go-live.

- Bloom embeds read `REACT_APP_ENGAGE_EMBED_URL` and `REACT_APP_CONNECT_EMBED_URL`. `frontend/scripts/connect-proxy.js` is a local-demo proxy that lets the CEO dashboard frame the real Bloom Connect app (untracked in git, never deploy it).

## BugSmash review widget

- `src/lib/bugsmash.js` (npm `bugsmash-widget`) loads only when `REACT_APP_BUGSMASH_ENABLED=true` and `REACT_APP_BUGSMASH_PROJECT_ID` are set; optional `REACT_APP_BUGSMASH_VERSION`. Started in `AppShell` (staff only, never the portal) with the signed-in user's name and email, so reviewers are never asked their name.
- Its floating button is hidden. **Report a bug** in the sidebar's personal group opens `components/layout/ReportBugDialog.jsx`: a short form (type, what happened, optional screenshot by file or paste). **Send report** posts a page-level BugSmash comment through `sendReport`: the text (as HTML paragraphs), page address, name and email, a context line (role, release from `/api/health`, browser) and a snapshot of the visible page built the same way as the widget's pin capture, with the dialog left out (`capturePage` / `snapshotHtml`). BugSmash stores comments without a snapshot but does not list them in its app. **Point at it on the page** closes the form and starts pin mode with the text pre-filled (`pinWithText`, a MutationObserver on the widget's shadow root).
- `sendReport` and the version lookup call `api.bugsmash.io/api/v2/feedback/widget/{versions,add-review}`, the endpoints the widget itself uses. They need no auth but are not a documented public API: if BugSmash changes them, Send shows an error and pinning still works.
- `BugSmash.init` awaits a network call before it registers its instance, so a `destroy()` during that wait does nothing. `startBugSmash` runs every init and destroy in order on one promise chain, otherwise StrictMode leaves a second, unthemed widget whose launcher covers Sign out.
- The widget has no theming options, so one style inside each open shadow root (`#bugsmash-widget-root`) hides the launcher and swaps its accent for JB blue and Manrope. If a widget update changes its markup, the style matches nothing and the stock launcher and colours come back.

> **Warning** The widget sends a copy of the page DOM to BugSmash, and JB pages hold finance, HR and payroll data. Enable it only for a bounded review window and keep it off at go-live.

## Motion components

Animated pieces live in `components/ui/motion/` (adapted from Aceternity UI and React Bits to the JB theme: `white`/`ink-*` classes, one accent in JB blue). Every one renders its end state under `prefers-reduced-motion`, keeps existing test ids and accessible names, and stays under about 600 ms unless it is ambient. Their CSS is in `index.css` (look for the component name). Only `MultiStepLoader` uses the `motion` library, so it loads as its own chunk on the pages that run long jobs; everything else is CSS and a few lines of JS.

| Component | What it does | Where | Reduced motion |
|---|---|---|---|
| `TabRow` (`useTabSlide`, `TabPill`) | One pill slides to the open tab; fades the edge that still has tabs past it; scrolls the open tab into view | Every tab row: `SectionTabs`, Radix `TabsList`, Control Room, Treasury, Tax forms, statements, ledger, AI reviews, tag pages, portal | Pill jumps, no slide |
| `Button` `state` + `StatefulButton`, `useTick` | Busy spinner in place of the label, then a drawn tick (`StateTick`) | Approve and Reject on the Sign-off Desk, Submit claim, File report, clock card and row after a clock change, JB AI "Done" | Tick shows without drawing |
| `SlideCommit` | Slide knob on the clock-in button (touch only; a tap still clocks in) | Home clock card | Knob jumps back |
| `CountUp` | The one number in a formatted value counts up on first view | `Figure`, `Tile`, Command Deck headline cards and simplified tiles | Value shows at once |
| `TextGenerate` | Words fade up out of a light blur (all text in the DOM from the start) | JB AI answers, the morning brief | Plain text |
| `ShinyText` | A light sweep on a status line | "JB AI is working" | Plain text |
| `CyclingPlaceholder`, `Vanish` (`VanishInput.jsx`) | Rotating example placeholders; sent words break up on a canvas over the cleared input | JB AI input (modal and page), Search input (placeholders only) | First placeholder stays, no vanish |
| `MultiStepLoader` + `useSteps` | Floating step card while a long request runs (shows after 350 ms, never blocks) | Payroll compute and new run, depreciation run, BIR recalculate, import check and import | No slide |
| `FileDrop`, `useFileDrop` | Drop zone around a real file input (label, picker, camera and `setInputFiles` unchanged) | Machine data upload, Control Room imports, receipt buttons on New claim | No lift |
| `AvatarStack` | Overlapping faces with a springy name card that leans with the pointer (CSS only) | Home "Who's in today" | No spring or lean |
| `Timeline` | Rail draws down, dots pop in turn, the waiting step pulses | Sign-off Desk approval trail, expense claim approvals, ticket machine history | Static |
| `useSpotlight` (`Spotlight.js`, class `jb-spotlight`) | JB blue light under the pointer, dark mode and mouse only | Command Deck headline cards and simplified tiles | Light without fade |
| `WorldMap` (`worldDots.js`) | Dotted map (pre-generated from dotted-map, no runtime library), arcs from head office | Command Deck "Our offices" (lazy chunk) | Arcs drawn, no pulse |
| `MovingBorder` | A light runs round one call to action | New claim (no claims yet), New task (no tasks) | Still ring |
| `useArrivals` | Rows that arrive at the top slide in | Alerts page, Home feed | They just appear |
| `HoldButton` | Hold to confirm on touch screens (Enter or Space held works too); an ordinary click with a mouse | Phone sheets for Mark payroll paid and Mark a BIR form filed (`FormDialog hold`), JB AI Confirm card | Fill still shows |
| `CodeSlots` | Six boxes over one real one-time-code input | MFA on sign-in, MFA setup, Account security | No pop or blink |
| `useEdgeFade` | Mask fade at the scroll edge that has more under it | Phone bottom sheet (`AdaptiveSheet`) | Same |
| `AuroraBackdrop` | Slow JB blue aurora, CSS only; still on phones, reduced motion and Save-Data | Sign-in page | Still |
| `Box spring` (`feed/ItineraryRows.jsx`) | A ticked task box springs and the tick draws | Home itinerary rows | No spring |

## Tests and motion notes

- E2E lives in `e2e/` ([testing.md](testing.md)); there is a Playwright axe contrast check (`a11y.spec.js`).
- Recent commits tuned layout performance (memoised outlet, sidebar width by one CSS transition, chart redraws held during the sidebar tween). Keep new heavy pages cheap to re-render while the sidebar animates.
