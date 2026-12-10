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

Animated pieces live in `components/ui/motion/` (adapted from Aceternity UI and React Bits to the JB theme: `white`/`ink-*` classes, one accent in JB blue). Every one reads `useEffects()` (`lib/effects.js`, see "Motion and effects" below) and renders its end state at Light and Off (Auto turns Light when the OS asks for reduced motion), keeps existing test ids and accessible names, and stays under about 600 ms unless it is ambient. Their CSS is in `index.css` (look for the component name). Only `MultiStepLoader` uses the `motion` library, so it loads as its own chunk on the pages that run long jobs; everything else is CSS and a few lines of JS.

| Component | What it does | Where | Light and Off |
|---|---|---|---|
| `TabRow` (`useTabSlide`, `TabPill`) | One pill slides to the open tab; fades the edge that still has tabs past it; scrolls the open tab into view | Every tab row: `SectionTabs`, Radix `TabsList`, Control Room, Treasury, Tax forms, statements, ledger, AI reviews, tag pages, portal | Pill jumps, no slide |
| `Button` `state` + `StatefulButton`, `useTick` | Busy spinner in place of the label, then a drawn tick (`StateTick`) | Submit claim, File report, clock card and row after a clock change, JB AI "Done" | Tick shows without drawing |
| `CountUp` | The one number in a formatted value counts up on first view | `Figure`, `Tile`, `TodayFigure` (every first-screen figure: /today, People Hub Overview, Command Deck Simplified tiles and slide tiles), Command Deck headline cards | Value shows at once |
| `TextGenerate` | Words fade up out of a light blur (all text in the DOM from the start) | JB AI answers, the morning brief | Plain text |
| `CyclingPlaceholder`, `Vanish` (`VanishInput.jsx`) | Rotating example placeholders; sent words break up on a canvas over the cleared input | JB AI input (modal and page), Search input (placeholders only) | First placeholder stays, no vanish |
| `MultiStepLoader` + `useSteps` | Floating step card while a long request runs (shows after 350 ms, never blocks); the step being worked on is a quiet `LatticeLoader` | Payroll compute and new run, depreciation run, BIR recalculate, import check and import | No slide, lattice still |
| `FileDrop`, `useFileDrop` | Drop zone around a real file input (label, picker, camera and `setInputFiles` unchanged) | Machine data upload, Control Room imports, receipt buttons on New claim | No lift |
| `AvatarStack` | Overlapping faces with a springy name card that leans with the pointer (CSS only) | Home "Who's in today" | No spring or lean |
| `Timeline` | Rail draws down, dots pop in turn, the waiting step pulses; an item's `mark` (a `StatusMark`) replaces its dot | Sign-off Desk approval trail and expense claim approvals (with Status Marks), ticket machine history (dots) | Static |
| `useSpotlight` (`Spotlight.js`, class `jb-spotlight`) | JB blue light under the pointer, dark mode and mouse only; the one hook behind `SpotlightCard` and `MagicBento` | Command Deck headline cards | No light (Full only since P21 H2) |
| `WorldMap` (`worldDots.js`) | Dotted map (pre-generated from dotted-map, no runtime library), arcs from head office | Command Deck "Our offices" (lazy chunk) | Arcs drawn, no pulse |
| `useArrivals` | Rows that arrive at the top slide in | Home feed (the Alerts page moved to `AnimatedList`) | They just appear |
| `HoldButton` | Hold to confirm on touch screens (Enter or Space held works too); an ordinary click with a mouse | Irreversible deletes (P21 H2): Void invoice and Cancel PO (`FormDialog hold`, phone sheets), Delete draft claim, Remove a portal domain and Deactivate a user (`useConfirm` `hold: true`); Mark a BIR form filed; JB AI Confirm card | Fill still shows |
| `CodeSlots` | Six boxes over one real one-time-code input | MFA on sign-in, MFA setup, Account security | No pop or blink |
| `useEdgeFade` | Mask fade at the scroll edge that has more under it | Phone bottom sheet (`AdaptiveSheet`) | Same |
| `AuroraBackdrop` | Slow JB blue aurora, CSS only; still on phones, reduced motion and Save-Data | Sign-in page | Still |
| `RubberSegment` (after React Bits) | 2 to 4 option radio group whose thumb stretches as it moves; `pressed` makes it a group of `aria-pressed` buttons (every one a tab stop, arrows still move), `fit` sizes options to their words | Radio: Settings > Appearance (Theme, Motion and effects, Menu, Background), Your summary period (/today, lead studio). Pressed: Command Deck Simplified/Full (`ceo-view-*`), Home feed filter (desktop and phone, 5 options, scrolls), Team activity 7/30/90 days, Deal Room All/My deals, AI review queue Assigned to me/Everyone's | Thumb jumps |
| `SquishSwitch` (after React Bits) | Switch whose knob squashes on toggle; `role="switch"`, `data-state` | Every shadcn `Switch` (`shadcn/switch.jsx` re-exports it) | No squash |
| `GlideSelect` (after React Bits) | Listbox select in a glass menu with a gliding highlight; typeahead, Home/End | `NativeSelect` on desktop (hover + fine pointer) for 12 options or fewer; phones keep the native picker | Menu appears, no pop |
| `StatusMark` | Pending / running / done / failed ring with a drawn tick or cross | Task status in the Tasks list (`lib/taskMark.js`) and the Home itinerary tick (`feed/ItineraryRows.jsx` `Box`, desktop and phone); approval steps in `Timeline` (Sign-off Desk, expense approvals); outbox items in the offline sheet (waiting, sending, delivered for a moment, refused); JB AI steps (`ThoughtLine`); Control Room > Integrations health chip (tick connected, cross failing, dashed ring not tested or not set up; mock and optional keep their icon); JB AI and lead studio steps inside `ThoughtLine` | No spin, tick already drawn |
| `LatticeLoader` | 3x3 dot loader with a running clock, then "Done in 2.4 s"; `quiet` drops its status role | JB AI working row (`ace-working`, page, popup and drawer), the current step in `MultiStepLoader` | Cells still, clock counts |
| `PageLoad` (`useSlow`) | A `LatticeLoader` that shows only once a load passes 600 ms; same size before and after (row, or `overlay` over a skeleton) | `DataTable` while it has no rows (every big list), first-screen skeletons (`TodaySkeleton`: /today, People Hub Overview; Command Deck Simplified and slides), Your summary, lead studio preview | Cells still |
| `FuseButton` | Commit with a 6 s burning edge to Undo (the `deferWithUndo` time); commits on time-out, tab close or when it leaves the screen; `guard` stops a press, `cue` plays on the press, the end morphs into a check | Approve and Reject on the Sign-off Desk, Approve on expense approvals (claims, advances), task Done (Tasks list), Send reminder (sales invoice). A phone swipe on the Sign-off Desk and Reject with a reason on expense approvals keep the `deferWithUndo` toast (no button left to burn in) | "Undo (6)" countdown in words |
| `SlideCommit` (upgraded) | Slide knob to commit; spinner while the promise runs, Done pill only when it resolves `true`. `requireSlide` (payouts): a click only nudges the knob; a drag (mouse or finger) or Enter/Space commits | Clock card (`ClockFeedCard`); payouts through `FormDialog slide`: Mark payroll paid, Release cash advance (bank or petty cash), Replenish petty cash, Release an approved payment (`finance/ReleasePayment.jsx` on Payments and a purchase invoice) | Plain button; the dialog is the confirm |
| `ThoughtLine` | "Thinking" line with a ticking clock; folds into "Looked at N things, X s" and opens to its steps or `children`; `doneLabel` may be a function | JB AI answers (`ace-thought`: successful reads fold in, their read cards open from it; Confirm cards and failed reads stay in view), lead studio planner (`studio-thought`, "Picked 3 sections, 0.4 s") | Folded, no breathe, no tick |
| `SpecularButton` | Glass primary button with a rim light that follows the pointer | Ready for P21 H2 (not on a page yet) | Solid JB blue button |
| `SpotlightCard` | Card with a pointer-following glow (wraps `useSpotlight`) | First-screen cards (`NeedsYou`, `TodayList`, Your summary, Command Deck "What is going on"), Control Room > Integrations cards, Command Deck Management reports | No glow |
| `StarBorder` (`on` to switch it; the one ring, `MovingBorder` removed in P21 H2) | A star of light runs round the border of the one call to action | New claim (no claims yet), New task (no tasks), Install app card's Install button | Still border |
| `Box` (`feed/ItineraryRows.jsx`) | The itinerary tick as a `StatusMark` (44 px target): ring, arc for a task in progress, a check that draws and springs when ticked | Home itinerary rows (phone and desktop "Today") | No spring, check already drawn |
| `StarBorder` (`MovingBorder` now renders it) | A star of light runs round the border | Wherever `MovingBorder` was (My claims empty state) | Still border |
| `AnimatedList` (`useListPop`) | Rows pop in with a stagger the first time they show or when they arrive; edge fade. `kind="listbox"` (default, options) or `kind="list"` (rows keep their own buttons) | Alerts page and the Notifications popover (`kind="list"`), morning brief highlights, the Sign-off Desk queue (`DataTable animateRows` uses `useListPop`) | Rows just there |
| `Stepper` (`Step`) | Numbered steps with slide between them, Back / Continue / Complete | Ready for P21 H2 (not on a page yet) | Swap in place |
| `MagicBento` (`BentoCard`; `plain` keeps the caller's look, `as` picks the element) | Bento grid of figure cards with glow and lazy particles on hover (desktop mouse, Full) | `FigureRow` and `TodayFigure`: /today, People Hub Overview, Command Deck Simplified tiles, Command Deck slide tiles, lead studio preview | Plain cards |
| `BranchedMenu` | Sections as a trunk, items as branches, a JB blue line to the open page | Sidebar Compact menu (`layout/BranchedNav.jsx`) | No grow or draw |
| `DotGrid`, `GhostFibers` (lazy canvases, `useCanvasLoop`) | Admin backgrounds: dot grid that leans from the pointer; drifting fibers | `layout/AppBackground.jsx` behind every staff page | Not mounted below Full |
| `GlassSurface` (`ui/glass/`) | Liquid glass: SVG displacement refraction on Chromium at Full, frosted CSS elsewhere | TopBar, BottomBar | Frosted (Light), solid (Off) |

First screens (P21 H2): `TodayScreen` (/today, People Hub Overview), Command Deck Simplified and the first view of a Command Deck slide rise in block by block with `useRiseIn({ selector: ":scope > *", deps: [!!data] })`, once when the data lands (a live reload does not replay it).

## Motion and effects (P21 H1)

One reader decides how much moves: `lib/effects.js` (`useEffects()`, `effectsLevel()`, `reducedMotion()`, `motionOff()`). A person picks **Auto**, **Full**, **Light** or **Off** in Account > Settings > Appearance; it applies at once, is saved in `users.prefs.effects` and mirrored in `localStorage.jb_effects`. Auto is Light when the OS asks for reduced motion, on low-end devices (Save-Data, deviceMemory <= 2, 4 cores or fewer) or when a 2 s frame probe after load has a median frame over 24 ms (remembered in `jb_effects_probe`; skipped in automated browsers unless `jb_force_probe` is set); otherwise Full.

- The level lands on `html[data-effects="full|light|off"]` before the first paint (inline script in `public/index.html`). CSS follows it: `frontend/scripts/postcss-effects.js` (wired in `craco.config.js`) copies every `@media (prefers-reduced-motion: reduce)` block under `html[data-effects=light|off]` and scopes `no-preference` blocks (so Tailwind `motion-reduce:` / `motion-safe:` follow the setting too). At Off a backstop in `index.css` sets `animation`, `transition` and `backdrop-filter` to none on everything; `document.getAnimations()` is empty (`p21-effects.spec.js` checks five modules).
- Code never calls `matchMedia("(prefers-reduced-motion)")` itself (haptics read `osReducedMotion` because sounds and haptics are their own pref). GSAP tweens use `dur()`/`travel()` from `lib/motion.js` (0 at Off); charts pass `isAnimationActive={!reducedMotion()}`; `MultiStepLoader` wraps its tree in `MotionConfig`.
- Glass: the `.glass` (sheets, dialogs, menus, popovers, selects, toasts, sidebar, drawer, Me, Search, JB AI) and `.glass-bar` (TopBar, BottomBar) classes read the `--glass-*` tokens in `index.css`. Full: blur (and refraction on the two bars in Chromium); Light: frosted bars only, everything else solid; Off: solid. `lib/theme.js` `syncThemeColor()` keeps `<meta name="theme-color">` matched to the bar.
- Compact menu: `prefs.nav` (`normal|compact`), Settings > Appearance > Menu or the toggle at the sidebar foot; `layout/BranchedNav.jsx` keeps the link text, hrefs and `data-tour` ids.
- Background: `prefs.background` (`none|dots|fibers`), offered only to roles in the PLACEHOLDER rule `appearance_backgrounds` (default `{"roles": ["super_admin"]}`; the API answers 403 otherwise and `/auth/me` returns `appearance.backgrounds`). Large screens and Full only.
- E2E: pick from a select with `pick(page, target, value)` in `e2e/support/helpers.js`; it handles both the native select and `GlideSelect`.
- Glass spike (headless Chrome for Testing, CDP CPU throttling): 60 fps on desktop, tablet and phone bars at 1x; 59.3 fps for the phone bars at 4x. Not yet measured on a real iPhone or Android device.

## Arrival: sign-in, welcome and onboarding (P21 G)

- **Sign-in** (`pages/Login.jsx`): the logo resolves out of a JB-blue glow over the aurora, then the `.glass` form rises in with the Specular "Sign in" button; with `DEMO_LOGIN` the demo accounts sit beside it, grouped by department (`groupByDepartment` in `lib/arrival.js`). Labels and button names are unchanged ("Work email", "Password", "Sign in", "Verify", "Authentication code"; demo buttons start with the role). CSS under "Arrival" in `index.css`: every base style is the end state, so Off shows it all at once and Light fades in 120 ms.
- **Welcome** (`components/arrival/Welcome.jsx`, mounted once in `App.js`): Login calls `queueWelcome(user, timezone, next)` (sessionStorage, taken once, so a reload or token refresh never shows it). While it shows, the session loads, then `/api/today` is primed for the page (`lib/prefetch.js`: `prime(path)`; `useApi` takes a primed answer once), the runtime config loads and the first screen's chunk is preloaded (`preloadRoute`). It leaves when that is done and 900 ms have passed (Full), at 2.5 s at the latest, or on a tap or Esc; Light has no minimum and a 300 ms fade; Off never shows it. The greeting and date use the company timezone (`/auth/me` and the sign-in answer return `timezone`). The installed app's cold start shows only the logo while the session loads (`Splash` in `App.js`).
- **Onboarding** (`components/onboarding/`: `OnboardingHost.jsx` in the shell decides, `Onboarding.jsx` and `chapters.jsx` load on demand): five Stepper chapters (welcome with role, team and manager from `/hr/me`; a preview of their own first screen; photo, theme, Motion and effects, menu, sounds and haptics, background where offered; notifications, location, the privacy notice and two-factor set-up, each explained before the browser asks; hand-off to `tour.start({ trimmed: true })`). Progress is `prefs.onboarding` `{step, done_at, skipped}` (`PATCH /auth/me/prefs`, merged field by field, `tests/test_onboarding_prefs.py`); `mergePrefs` in `lib/auth.jsx` keeps the session's copy in step. It opens after the welcome for anyone not done or skipped, resumes at the saved chapter, and replays with `openOnboarding()` (Me sheet "Replay getting started", Help Desk, `/help?welcome=1`). The tour no longer offers its own first-visit card.
- **Automated browsers**: neither shows under `navigator.webdriver` unless `localStorage.jb_force_welcome` / `jb_force_onboarding` is set (`e2e/tests/p21-arrival.spec.js` sets them), so other specs are unaffected.

## Polish (P21 H2)

- **Route transitions:** `App.js` uses `TransitionRouter` (`lib/routeTransition.jsx`) instead of `BrowserRouter`. A move to another module (first path segment changes) runs a View Transition: the old page fades out (120 ms) and the new one rises in (240 ms) on the `[data-route-content]` box in `AppShell`, while `html[data-route-transition]` is set. Skipped at Off, on Back/Forward, when the tab is hidden, while a scroll lock is held (`body[data-jb-lock]`) and in browsers without `startViewTransition`; Light is a plain 120 ms fade. The snapshot means the DOM never holds two pages, so there is no layout shift. `useRouteEnter` steps aside while a transition runs.
- **One spring:** `SPRING`, `SPRING_SHEET` and `SPRING_DIALOG` in `lib/motion.js` are the open/close curve and timing for Dialog, Sheet, AdaptiveSheet and swipe-dismiss. A new overlay uses one of these classes; do not add its own duration or curve.
- **Skeletons:** `components/ui/Skeleton.jsx` (`Skeleton`, `SkeletonRows`, `SkeletonCards`; `role=status`, static below Full). `DataTable` shows rows while `loading` and empty; the feed, notifications, the Today screen and the Command Deck use it too.
- **Press state:** the shared Button scales to 0.97 while pressed (`active:`); links do not.
- **Bars and focused fields:** `lib/keepInView.js` (installed once in `AppShell`) scrolls a focused field clear of the phone top bar, the bottom bar and anything marked `data-sticky-top` / `data-sticky-bottom`, using `visualViewport` so the keyboard counts. Mark a new sticky bar with one of those attributes; add `data-follow-bar` when it sits on top of the bottom bar and should slide down with it.
- **One clock prompt:** a page's own clock prompt attaches `useClockPromptRef()` (`lib/clock.jsx`); while one is in view the top-bar Clock in button hides (`useClockPromptShown()`). `ClockFeedCard` and the Today clock shortcut use it. `/home?clock=in` (manifest shortcut) opens the clock-in flow once.
- **404 and no access:** module routers end with `<Route path="*" element={<NotFound />} />` from `components/layout/RouteNotice.jsx`, never a redirect to the module's first tab; `NoAccess` names the module by its brand name. Both link to the person's landing (`lib/landing.js`).
- **Glass edge:** `.glass` and `.glass-bar` carry a 1 px specular top edge (`--glass-shine`) and rim (`--glass-rim`) in both themes.
- **Light-mode contrast:** muted text below `text-white/65` is lifted at token level in `index.css` (`:where(html.light)` block after the light tokens) so it passes 4.5:1 on white, the grey page and `ink-600`. Use the usual `text-white/40`..`/60` classes; do not add per-page light overrides. `a11y.spec.js` scans the main pages in the light theme.

## Tests and motion notes

- E2E lives in `e2e/` ([testing.md](testing.md)); there is a Playwright axe contrast check (`a11y.spec.js`).
- Recent commits tuned layout performance (memoised outlet, sidebar width by one CSS transition, chart redraws held during the sidebar tween). Keep new heavy pages cheap to re-render while the sidebar animates.
