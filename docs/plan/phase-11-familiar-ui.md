# P11 Familiar UI (Squadzip reference)

JB Elite staff work in Squadzip today (research: [docs/research/squadzip/SPEC.md](../research/squadzip/SPEC.md)). To cut retraining, the whole company gets the same patterns in JB branding: a home with clock-in, itinerary and tiles; a feed of GPS-stamped stories; ziptags; configurable two-minute reports; pipeline summary; task scorecard; leaderboard.

**Scope basis.** The SOW does not name Squadzip. Schedule B Sec. 6 item 1 has JB Elite provide "access to its current platforms and interface screenshots, for workflow and user interface reference", so P11 delivers existing feature IDs in the form staff know. It adds no new IDs. If the client pushes back on timing, the feed and tags are the Change Order candidate.

**Design rules.** JB palette and Manrope; taste-skill house rules for new surfaces (one accent, tone steps instead of lines and resting shadows, no eyebrows or tracked caps, three type sizes, pill primary button). We do not copy Squadzip's look.

## Mapping

| Squadzip | Feature IDs | Today | P11 adds |
|---|---|---|---|
| Clock-in card, attendance post | HR-02, HR-08, MOB-03, MOB-06 | `/hr/me/clock`, web `hr/Me.jsx` | Home clock-in card with location and accuracy (web, mobile), feed post |
| Itinerary of the day, tiles | SAL-07, SAL-09, MOB-03 | Mobile Today count cards | Checkable itinerary, tiles (unfinished tasks, stale deals, approvals) |
| Configurable reports | SAL-08, SAL-09, SVC-06, MOB-05 | Fixed minutes schema | `report_templates` rule (PLACEHOLDER), template answers become tags |
| Ziptags | SAL-01, KPI-01 | None | `activity` tags: company, person, product, activity |
| Client wiki and feed | SAL-01, SAL-02 | Customer 360 tabs | Stories tab per customer, tag pages |
| Pipeline Won / Lost / Active, pass-through | SAL-03, KPI-03 | Column board | Summary strip, pass-through rate, stale highlight, XLS export |
| Activity dashboards | KPI-01 | KPI dashboards | Posts per day, top tags |
| Leaderboard | SAL-12, KPI-02 | Targets | Podium and attainment |
| Task Score Card | KPI-06 | Tasks inside Inbox | Tasks page, scorecard |
| Offline posting | MOB-05 | Outbox | Stories through the outbox |

## Checklist

- [x] Backend `activity/` module: posts, comments, tags, feed, stats; module hooks post through `activity/service.post` (visit check-in and report, clock, deal stage, task done; backfill in `seed/p11.py`)
- [x] Report templates rule and composer
- [x] Web Home (default landing) and StoryCard feed
- [x] Mobile Home (Today tab; clock-ins and stories through the offline queue)
- [x] Customer Stories tab, tag pages, and reports on the visit page
- [x] Pipeline summary strip, pass-through by stage, stale highlight, XLS export
- [x] Tasks (Inbox & Tasks) with new tasks, statuses and the Task Score Card
- [x] Leaderboard (KPI targets)
- [x] Activity dashboard panels (KPI dashboard)
- [x] Tests: `tests/test_activity.py` (20), `e2e/tests/home.spec.js` (6), P11 test in `mobile-field.spec.js`, `mobile/__tests__/home.feed.test.ts`; help guide `home-feed.md`

## P11.1 (2026-12-08)

- [x] Clock-in with a geo-tagged photo (rule `attendance_capture`, PLACEHOLDER: photo and location required for sales and service roles). Web camera dialog burns name, time, place and accuracy into the photo; mobile uses the front camera through the offline queue with the capture time. HR > Attendance shows the photo and place.
- [x] Presence: heartbeat every minute, avatar dots, Who's in today (web and mobile); times, accuracy and photo for HR and managers only
- [x] Draggable pipeline (dnd-kit; keyboard from the grip; PO received refused; Lost asks why)
- [x] Light and dark mode for the whole web app (theme tokens; header switch; saved in users.prefs.theme)
- [x] Info tip next to every figure, tile and chart (`components/ui/InfoTip.jsx`, `lib/glossary.js`)
- [x] CEO Performance panel in tabs, at most four headline figures each
- [x] Pagination: every DataTable pages long lists; server paging (`usePagedApi`) on Tasks, Customers, Visits, Tickets
- [x] Offline on the web (service worker, IndexedDB outbox, last Home and feed)
- [ ] Mobile light theme (follow-up)

