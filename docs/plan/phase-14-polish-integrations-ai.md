# P14: Polish, integrations hub, multi-provider AI and the tour

Started 2026-12-09 from the client feature-request gap check (Angelo's list). Builds in parallel tracks, then the
tour on top of the merged result.

## Tracks

### 14A Look, names and tips (UI shell)
- [ ] Light mode gets depth like Facebook: cards and panels get a hairline outline and a soft resting shadow, the
      page background sits one step darker than cards, inputs and buttons get visible borders. Dark mode keeps the
      P11 tone-step look. This overrides the P11 "no outlines or resting shadows" rule for light mode only.
- [ ] Descriptive info popups everywhere: every figure, tile, chart, table heading, tab, filter and key action gets
      an "i" with a title, what it means, how it is worked out, and what to do about it (not one short line).
- [ ] Own-twist feature names in one mapping (`frontend/src/lib/brand.js` + backend module labels), with the plain
      name kept as a subtitle/tooltip so nobody gets lost.

### 14B Clock in/out and in-app maps
- [ ] One-tap clock in / clock out from the top bar and the Home card for every employee (photo and location when
      the `attendance_capture` rule asks for them), with a clear clocked-in timer.
- [ ] Locations open inside the app: feed posts, attendance rows and clock-in photos show an in-app map (Leaflet)
      with the pin where the photo was taken; no more external OpenStreetMap links.
- [ ] CEO dashboard toggle: Simplified (today's summary) vs Full view, remembered per user.

### 14C BIR forms in Finance
- [ ] Finance > Tax forms: auto-filled BIR forms (1601-C, 1604-C, 2316, 0619-E, 1601-EQ, 2307, 2550Q, 1702Q)
      from payroll and the books, editable before filing, exported to PDF and Excel and printed on a BIR-style
      layout. Form layouts are PLACEHOLDER until the client's accountant confirms them.

### 14D Integrations hub
- [ ] Admin > Integrations lists every connection (Microsoft 365 mail and Teams, Bloom Connect/Engage, AI
      providers, banks, couriers, push, maps, payroll tools, market feed, machine exports, FX), its mode
      (mock/live), which settings are present (names only), and a Test button.
- [ ] Monitoring: scheduled health checks, last success/failure, latency, a history list and alerts when a live
      connection fails. Modeled on Bloom One's integrations page.

### 14E Multi-provider AI and the in-app agent
- [ ] Providers: Anthropic, OpenAI and OpenCode (OpenAI-compatible endpoint) beside the mock, chosen per task by a
      routing rule with automatic fallback on failure; usage logged per provider.
- [ ] The AI agent can reach every feature: a tool catalog built from the API routes, run as the signed-in user
      (same RBAC), with writes confirmed through the AI gateway. A global assistant (command bar + page) works on
      the mock too. Intelligence and the AI assistant verified working end to end.

### 14F Interactive tour (after A-E merge)
- [ ] Role-aware guided tour (first sign-in prompt, restart from Help), steps that point at the real controls,
      covering Home, clock-in, the main modules, tips and the assistant.

## Client inputs
Logged in `docs/CLIENT-BLOCKERS.md`: BIR form layouts and RDO/TIN details, AI provider keys and spend limits,
product and offers data.
