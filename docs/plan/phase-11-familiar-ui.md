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
- [ ] Mobile Home
- [ ] Customer Stories tab (tag page done)
- [ ] Pipeline summary strip and stale highlight
- [ ] Tasks page and Task Score Card
- [ ] Leaderboard
- [ ] Activity dashboard panels
- [ ] Tests: `tests/test_activity.py` and `e2e/tests/home.spec.js` done; extend for the remaining items
