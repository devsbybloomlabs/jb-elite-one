# Flow audit: P11 Home and two-minute reports (2026-12-07)

**Goal:** every staff member clocks in on Home and, where asked, posts the day's activity (field reps: a two-minute report per visit or call) without help, so managers see the day in one feed as they did in Squadzip.
**Roles and entry points:** sales rep (web and phone), logistics officer, accountant; Home, composer, report templates, tag page, Tasks. **Rendered:** yes, from the dev DB (synthetic test rows), with three skeptical personas reading only the screens and the help guide.

## Fixed (commits 7675c66..2102cee)
| Finding | Who | Lens | Fix |
|---|---|---|---|
| The phone app had no report templates and no photo, so reps would keep filing reports in Squadzip | Rep | Next action | Templates and a photo on the Today composer |
| No consent text at Clock in; unclear whether colleagues see the location | Accountant | Data fear | Line at Clock in (web and phone) saying who sees it; guide says the same |
| Home did not say what it is for; no help link | Logistics | Cold entry, stall path | Purpose line and "How Home works" link |
| Jargon: story, ziptag, "Everyone / My team / Only me and tagged"; the guide assumed Squadzip | Logistics, accountant | Language | Plain audience names, "Posting is optional", guide defines post and tag |
| Tags differed from the buttons ("Moved forward" became #Advance) | Rep | Consistency | Tags now match button labels |
| Other departments' posts flooded the feed | Logistics | Redundancy, noise | All posts / My department / Mine and tagging me filter |
| No way to close a report form except reselecting "Report" | Rep | UI | Close report |
| "8%" on the task score card had no label | Logistics | Language | "Completed of the N tasks created in this period" |

## Design decisions for JB Elite (logged in CLIENT-BLOCKERS)
- Location at clock-in for office staff: keep for everyone, or make it optional for non-field roles. Data Privacy Act notice and retention for attendance location need HR and DPO sign-off.
- Is posting expected daily (and from which roles), and does a Home report replace the Squadzip report from go-live?
- Likes or reactions on posts (Squadzip has them; not built).
- Should automatic posts (deal moves, finished tasks) sit in a separate tab instead of the main feed?

## What the personas would have sent
> Rep: "Do I still have to post my daily report on Squadzip, or only on JB Elite One? ... I'll send the visit photos on Viber until you confirm."
> Accountant: "Does clock-in capture my location? Is it saved, for how long, and who can see it? ... Until I hear back I will clock in only through My HR."
> Logistics: "I do not understand the words story, ziptag and touchpoint. Can you tell me what I must do each day on Home?"

## Known-misses regression
| KM | Result | Evidence |
|---|---|---|
| KM-1 meeting order | n/a | No step waits on a meeting |
| KM-2 cold entry | Pass after fix | Purpose line and help link on Home |
| KM-3 effort honesty | Pass | Report fields are optional; "Posting is optional" |
| KM-4 sensitive asks | Pass after fix | Location visibility stated at Clock in; finance and payroll actions never post to the feed, and finished-task posts reach only the person and comms managers |
| KM-5 ownership | Pass | Clock-in and posting are each person's own |
| KM-6 next action | Pass after fix | Report reachable in two taps on the phone |
| KM-7 consistency | Pass after fix | Tags match buttons; guide matches screen labels |
| KM-8 stall path | Pass after fix | Help link; guide has FAQ and who to ask |

## Not checked
Demo data noise (hundreds of test tasks, duplicate titles with codes) comes from test runs, not the product; the real Today list and task names depend on JB Elite's data.
