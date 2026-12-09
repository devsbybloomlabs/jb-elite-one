# P15: BugSmash fixes, mobile-first shell, SquadZip-style mobile feed, true-to-paper BIR forms

Started 2026-12-09 from Angelo's BugSmash reports and review. Goal: "everything just works, and the UI
accommodates what I mean to do." Visuals first; tests and docs after approval.

## 15A BugSmash reports (project V1, pins found through the widget API)
- [x] #10 Sidebar personal group too big: move My Space, Help Desk, tour, Report a bug, theme into the account
      popup card; account settings opens from that card, not a separate button beside it.
- [x] #11 Account and security settings more comprehensive (profile, password, MFA and devices, sessions,
      notifications, theme and language, privacy and location consent, connected devices).
- [x] #12 Pipeline reads as a kanban pipeline (done in the P14 board rebuild; check against Bloom Connect feel).
- [x] #15 Clicking a pipeline card without a quotation prompts to create one; never jumps to the customer page.
- [x] #22 AI review queue shows what is being approved: the source record, the AI's proposal, its reasons and
      confidence, the before/after, and links.
- [x] #2 / #9 PWA install call to action (see 15B).

## 15B Mobile shell
- [x] Keep the burger; fold the top-right icons (JB AI, theme, help, notifications, account) into one button that
      opens a sheet with those shortcuts.
- [x] Facebook-style bottom tab bar on phones for the most used areas (role aware), with safe-area padding.
- [x] PWA: valid manifest, icons, install prompt (Android/Chrome `beforeinstallprompt`) and iOS "Add to Home
      Screen" steps, shown only in the mobile view, dismissible.

## 15C Mobile Home feed, SquadZip style in the JB brand
- [x] Composer row ("What's happening?") with Task, Event, Expenses, Templates shortcuts; three summary tiles;
      dense posts with name, role, action, time, place link, device; clock card with photo, last known location,
      Click to Clock-In, itineraries; offline banner and full-screen post composer.

## 15D BIR forms true to paper
- [x] Each form's screen, PDF and print mirror the current official BIR layout (boxes, part headings, item
      numbers), researched from bir.gov.ph.

## 15E Finance side list scrolls to the bottom (Settings reachable at every window height).

## 15F Full UX pass
- [x] Walk every role's main flows on desktop and phone, light and dark; fix every rough edge found.

## P16 (2026-12-09, from Angelo's phone review)
- [x] 16A Search palette finds every page (every sub-page, rule key, tab, report, tax form, guide), obvious search on phones, JB AI opens as a palette-style popup modal, no info tips on tab buttons (titles only) and one consistent tab pill style, profile/clock panel reachable from the bottom bar and avatar sheet.
- [x] 16B Integrations hub v2 like Bloom One: paste keys in the app (encrypted, masked, take effect without restart), every integration incl. Microsoft 365, Teams, Anthropic, OpenAI, OpenCode, OpenRouter, Bloom, Expo push, maps, banks, couriers, email; step-by-step setup and doc links per card; Save, Test, per-integration monitoring.

## Status (documented 2026-12-09)
15A to 15E and P16 are built and merged. 15F (the full UX pass) is an ongoing habit, not a finished item: each later
phase (P17 to P19) ran its own phone pass, so it stays unticked. Not done: BugSmash pin #12 was checked against the
rebuilt board but never compared side by side with Bloom Connect. The PWA install call to action shows on Home only.
