# P23 The SOP day (JBE-ADM-008, 2026-12-12)

JB Elite sent its internal Squadzip process (Ref. JBE-ADM-008 Rev 1.0, effective 2025-07-01). Every staff day follows it:
**itinerary, clock in, tasks, templates, pipeline, stories, clock out.** P23 makes JB Elite One follow that order so
staff can keep the SOP unchanged when they leave Squadzip. Research: `docs/research/squadzip/SPEC.md` plus the
2026-12-12 changelog notes below; gap map in this file.

Branch `p23-sop-day`. No new Annex B-1 IDs (HR-02, SAL-07, the P11 Home and Squadzip parity).

## Decisions (asked 2026-12-12)

| Question | Answer |
|---|---|
| How closely to follow the SOP | Match its flow and order, in our own design (not Squadzip's look) |
| Clock photo | Live camera only (no gallery file), stamped with name, time and place |
| Clock-out checks | A soft end-of-day checklist: shows what is left, lets them clock out anyway, keeps the gaps for managers |

## What Squadzip has that the SOP leans on (public sources, 2026-12-12)

- Changelogs: "Required Attendance Photo" (v19, Apr 2025), "Upgraded Squadzip camera" and "Upgraded itinerary creation"
  (v15.0.5), "Template search" and "Recently used templates" (v15.0.5), "Required Remarks" (v20.1, Apr 2026),
  "Cloud backup for offline posts" (v20, Dec 2025), "Bookmarking ziptags", "Quicktags in comments".
- Not public: itinerary screens, the camera's stamp, any end-of-day check, the template builder. Ask JB Elite for screen
  recordings of itinerary, clock-in and templates (logged in `docs/CLIENT-BLOCKERS.md`).

## Gap map (before P23)

| SOP step | Before P23 | P23 phase |
|---|---|---|
| 1 Itinerary | No itinerary of your own: Home listed today's planned visits and tasks due today; no date picker, no meetings or activities, no review and submit | A |
| 2 Clock in | No nudge to plan first; the place name only after the clock; stamp had coordinates, not the place; the web fallback could pick a gallery file | B |
| 3 Tasks | No attachments, no remarks on a status change, no requirements | D |
| 4 Templates | No templates screen (only the composer picker), no recently used, required text fields only failed at the server, no photo fields, no builder (rule JSON) | E |
| 5 Pipeline | No duplicate warning, notes text only, no remarks with a stage change | F |
| 6 Stories | No event ziptag; nothing reminds people to tag | G |
| 7 Clock out | One tap, no selfie, no place shown, no end-of-day check | C |
| Managers | No view of who followed the day (planned, clocked, posted, filed, clocked out) | H |
| Phone app | No itinerary planning, no clock-out selfie, no stamp | I |

## A. Itinerary (SOP step 1)

- [x] Collection `itinerary` (one row per planned item): `user_id`, `date` (company calendar day), `kind` visit | meeting | activity, `title`, `customer_code`/`customer_name` (optional; required for visit), `location` (words) and optional `lat`/`lng`, `start`/`end` (HH:MM), `description`, `status` planned | done | skipped | cancelled, `done_at`, `visit_id` (linked field visit), `history` (every change after submit: who, when, what), `company_id`.
- [x] Collection `itinerary_days`: `user_id`, `date`, `submitted_at`, `updated_after_submit` count.
- [x] API `/api/itinerary` (`modules/itinerary/`): `GET ?date=` (my day: my entries, plus my planned visits and tasks due that day, as now), `POST` entry, `PATCH /{id}`, `POST /{id}/done|skip|cancel`, `POST /days/{date}/submit`, `GET /team?date=` for managers (same audience as presence details).
- [x] A visit entry for someone who may plan field visits also plans the field visit (`field/visits.plan_for`), so checking in at the customer ticks it; a planned visit made in Fieldwork shows in the itinerary as before.
- [x] Dates: today up to 60 days ahead (rule `itinerary`); past days read-only except ticking.
- [x] Web: `/itinerary` page (side menu > Itinerary): day picker (yesterday, today, next days, any date), list in time order, Add sheet (kind, title, customer picker, location, start/end, description), edit, tick, skip, Review and submit. Changes after submit say "Updated after you submitted at 08:12".
- [x] Home: "Plan your day" card before the clock-in when today has no submitted itinerary; the itinerary card links to the page.
- [x] Offline: add, edit, tick and submit go through `sendOrQueue` with `captured_at`.

## B. Clock in, as the SOP says (step 2)

- [x] Rule `sop_day` (PLACEHOLDER): `itinerary_first` nudge | off, `clock_out_photo_roles` (default the photo roles), `eod_check` on | off, `eod_items` (which checks show).
- [x] Clock-in with no submitted itinerary today: the sheet first says "Plan your day first" with **Plan my day** and **Clock in anyway** (nudge, never a block; the attendance row keeps `itinerary_submitted` false for managers).
- [x] The clock sheet shows the place in words before submitting (`POST /geo/place` returns office, customer or address for the fix), and the stamp burned into the photo carries the place.
- [x] Live camera only for photo roles: no gallery file. When the camera cannot open the sheet says how to allow it (Safari, Chrome, installed app) and offers Try again. `photo_source: live` saved.
- [x] After submitting, a success view says what was recorded: time, place, photo thumbnail ("Clocked in at 08:14, At JB Elite Makati").

## C. Clock out, as the SOP says (step 7)

- [x] `GET /api/itinerary/eod` (my day so far): itinerary items not done, my tasks due today still open, stories posted today, reports (template posts) filed today, deals updated today (people who own open deals), clock-in time.
- [x] Clock-out opens the **End of day** sheet first (rule `eod_check`): each item is a row with a link (Update itinerary, Open tasks, Write a story, File a report, Update a deal); **Clock out** stays available (soft). The gaps go on the attendance row as `eod` {items, open counts, at}.
- [x] Clock-out selfie for `clock_out_photo_roles`: same live camera and stamp; place shown before submit; success view.
- [x] Server: `need_photo` for out follows the rule; old clients without the photo still get a clear 422.

## D. Tasks (step 3)

- [x] Task detail sheet: title, note, requirements, customer, due, status, history.
- [x] `requirements` (checklist of up to 15 lines) and `needs_photo` on a task; done is refused (422, says what is missing) until every requirement is ticked and, when asked, a photo is attached.
- [x] `POST /comms/tasks/{id}/files` (photos and PDFs, max 6) and served back; remarks with every status change (`StatusIn.remarks`), kept in `history`.
- [x] The "Completed" feed post carries the remarks and the photos.

## E. Templates (step 4)

- [x] `/templates` page (Home Base > Templates): search, **Recently used** (my last 5), the templates for my role first, then the rest; picking one opens the composer with it.
- [x] Template `roles` (optional list) and field type `photo` (`min` count; the composer's photos count).
- [x] Composer checks required fields before sending (names the missing field), including photo fields.
- [x] Control Room > Templates: a form builder over the `report_templates` rule (fields: text, long text, checkbox group, company, photo; required; options with ziptags; roles), validated server-side.

## F. Pipeline (step 5)

- [x] `POST /opportunities` with `check_duplicates` (the form sends it) warns about likely duplicates (same customer, open, similar title): 409 `possible_duplicate` with the matches; the form shows them with **Open** and **Create anyway**.
- [x] Deal update in one form: stage, value, expected close, next step date, remarks (required with a stage change only when rule `pipeline_update` says so; off until JB Elite confirms), attachments (photos and PDFs) on the deal note.
- [x] Deal attachments listed on the deal sheet.

## G. Stories (step 6)

- [x] Event ziptag type (`event:`) with a picker; tag types shown as chips (activity, person, company, product, event).
- [x] Composer nudge: a story with no ziptag shows "Add a ziptag so this files under the right customer or activity" with suggestions (never blocks).
- [ ] ~~Story location shown before posting~~ dropped: it would ask for location before the person chose to post; the place still shows on the posted story.

## H. Manager day check (SOP compliance)

- [x] **Day check** at `/day-check` (People Hub tab and search; HR or team managers): per person for a day: itinerary submitted (time), clocked in (time, place, photo), stories, reports, task updates, deal updates, end-of-day gaps, clocked out (time, place, photo). Filters: department, only gaps. Export.
- [x] Per person day timeline (click a row): every event of the day in order.
- [ ] Home Base "Day check" tile for managers: not built; Day check is in search and People Hub instead.

## I. Phone app (Expo)

- [x] Today tab: Plan your day card and an itinerary screen (add, tick, skip, submit).
- [x] Clock-out photo for the rule's roles and the end-of-day check; the server stamps app photos with name, time and place (`hr/stamp.py`, `photo_source=app`).

## J. Docs and tests

- [x] Help guides: `itinerary.md`, `home-feed.md` (clock in and out by the SOP, templates page, ziptags), `hr-payroll.md` (Day check), `sales.md` (duplicates, remarks).
- [x] `routeIndex.js`, glossary entries, CLAUDE.md, plan README, `CLIENT-BLOCKERS.md` (screen recordings, SOP rule values).
- [x] API tests per phase (`tests/test_p23_*.py`); E2E `p23-sop-day.spec.js` walks the SOP day end to end. Older clock specs go past the new sheets with `passDayGate` / `closeClockRecorded` (`e2e/support/helpers.js`).

## Not done in P23

- Story location preview before posting (dropped, see G).
- A Day check tile on Home for managers.
