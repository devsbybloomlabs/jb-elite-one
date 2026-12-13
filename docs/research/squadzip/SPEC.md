# Squadzip: reference spec sheet

Captured 2026-12-02 from public sources only (squadzip.com homepage, Google Play listing, the 62 s YouTube explainer). No account or live app was used, so anything not visible in those sources is marked **unconfirmed**.

## 1. Overview

| | |
|---|---|
| Product | Squadzip, a mobile-first CRM and team-activity platform for sales and field teams |
| Tagline | "The Digital Extension of your Office"; "as easy as using social media" |
| Company | Digital Space Explorer, Inc., 5F Microlab Building, 1157 Rodriguez Ave, Bangkal, Makati City, Philippines |
| Backers | Kickstart Ventures, Plug and Play Tech Center |
| Press logos shown | Bloomberg Television, DealStreetAsia, e27, Yahoo, Tech in Asia, Entrepreneur |
| Platforms | Android app (`com.digitalspaceexplorer.squadzip`, 10K+ downloads, 4.7 stars from 225 reviews, rated 12+, "Users Interact, Shares Location"); web app (sign-in at `/v2/account/index`); iOS (stories show "via iOS" and the mockups have iPhone status bars; no App Store link on the site, so store listing **unconfirmed**) |
| Pricing | Not published. 30-day free trial and live demo by contact form; info@squadzip.com |
| Compliance | NPC (Philippines National Privacy Commission) registration seal on the homepage |
| Video | https://www.youtube.com/watch?v=qPz5V_qVShI (published 2020-11-25) |

Core idea: every work event is a **post ("story") in a social-style feed**, stamped with time and GPS location, tagged with **ziptags** (hashtag-like tags for activity types, people, companies and products). Reports, attendance, tasks and events are all post types. The pipelines, dashboards, client wiki and ticket scorecards are views over those tagged posts, so nobody fills in a separate form to feed analytics.

## 2. Modules

### 2.1 Time and attendance
- One-tap **Clock-In / Clock-Out** button on the home screen; shows last clock-out time, last known location with accuracy ("accuracy: 28m") and a "View Attendance Log" link.
- Attendance is also a post type: composer titled "Attendance" with "(You are clocking in) Post an optional message", visibility selector (lock icon, "Everyone"), and "Updating your location" status while GPS resolves.
- Home screen also shows today's itinerary progress ("0/6 Itineraries Completed Today") with checkable items.
- After clocking in, the feed shows a "Clocked-In" post (`#Remote_Work` ziptag) with location, accuracy and "Posted via Android".
- **Home screen tiles:** counts for Unfinished Tasks (18), deals not updated recently ("50 of 100 Deals have not been updated yet"), and Expenses for approval (25), above the feed composer. Bottom/top nav: Search, Notifications, Squads, More.
- Evidence: `images/site/sec_1_img_1.png`, `sec_1_img_2.png`, `sec_1_img_3.png`, `images/video/09-t16s-time-and-attendance-post.png`.

### 2.2 Reminders, itinerary and events
- Daily objectives and itinerary surfaced per user. Explainer frame shows "Gretchen's objectives for Friday" with a scheduled meeting event and a "View Event" button, plus created-by and a GPS "near" line.
- Evidence: `images/video/03-t4s-mobile-daily-objectives-event.png`.

### 2.3 Configurable reports (stories)
- Report templates are configurable per team and work scenario; each takes about two minutes or less.
- Template fields seen: ziptag section header (`#Service_Activity_Report`, `#Sales_Activity`), checkbox groups (Touchpoint Type: face to face, phone call, video call, email, SMS), a company/person picker (company ziptag, "Contact Person(s)", "Client Name (use person ziptag)"), Progress (`#Advance`, `#continuation`), free-text Remarks, and tagging of other users.
- Composer toolbar: Documents, Photos, Tag User, Ink (handwriting), Events/Tasks; "Preview Location" link; Story/Post button; visibility dropdown.
- Story header: avatar, name with role and department, "wrote a story", lock icon (visibility), timestamp, "Near <address> (accuracy: 13m)", "Tagged: <person> and 4 others", "via Android".
- **Offline posting is real:** an orange banner reads "You are offline, but you can still post. For more accurate geolocation, please turn on your Wi-Fi." (sync mechanism **unconfirmed**).
- Other templates seen: `#Daily_Activity_Report` (company ziptag, contact person ziptag, account classification checkboxes such as Key Account), meeting minutes (`#Internal_Meeting`, medium of meeting such as video conference, agenda, attendees, remarks with topics discussed and actionable items), `#Service_Activity_Report`, and a `#Customer_Support` task for a company.
- Evidence: `images/play-store/screenshot-1.png`, `images/site/sec_2_img_1.png`, `sec_2_img_3.png`, `sec_2_img_4.png`, `sec_3_img_2.png`, `images/video/06-*`, `10-*`, `11-*`, `12-*`.

### 2.4 Ziptags
- A ziptag is a page of its own (e.g. "# Meeting (Ziptag)", created at, posts 74, comments 139, created by) with tabs **Posts** and **User Dash**, a "What's happening?" composer, quick actions (Templates, Task, Event, Expense Report, Attendance) and a "Filter Feed" dropdown.
- Types seen: activity (`#phone_call`, `#Meeting`, `#lead_generated`, `#lost_order`), person (user icon), company/client (building icon), product ("Dispenser", tag icon).
- Evidence: `images/play-store/screenshot-2.png`, `images/play-store/screenshot-3.png`.

### 2.5 Private company wiki (client history)
- Reports are filed automatically into a searchable knowledge base, organised by client, contact, product, opportunity and activity.
- Client profile screen (e.g. "Groovelux_Corporation"): header band with Opportunities and Projects counts, owner, "Visible to: Everyone", address; tabs **Stories**, **Intel Dash**, **Filter**; feed of stories and comments below.
- Explainer lists the wiki facets: Reports, Interactions, Photos, Files, Entire Client Histories.
- Contact profile (e.g. "Mike_Powell"): contact info (phone, email), visible-to, created-by, involvement (opportunities, projects), Posts and Intel Dash tabs, quick actions Log a call, Video call, Calendar.
- Company profile side menu: Person, Companies, Products, Opportunities, Groups, Projects, Tag, Events.
- Files are shared as cards in a story (spreadsheet and slide-deck files with "More Info" and "Download" buttons).
- Evidence extras: `images/site/sec_4_img_1.png`, `sec_4_img_3.png`, `group_220.png`.
- A logged call story shows: company, contact person, products discussed (product SKUs), discussion points, call started and ended times, call duration, channel ziptags (`#phone_call with <company> via #Cellular_Call`, `#Viber_Call`).
- Evidence: `images/video/15-*` to `18-*`, `24-*`, `images/site/group_257.png`.

### 2.6 Pipelines (sales and project)
- Kanban board of opportunity cards by stage, e.g. LEAD ACQUIRED, EVALUATION OF DOCUMENTS, VIEWING SET, PROPOSAL SENT, APPROVED, CONTRACT SIGNING (one deployment) and UNIT VIEWING DONE, PROPOSAL SENT, NEGOTIATION, UNIT RESERVED, UNIT CLOSED (real-estate deployment). Stage names are configurable per team.
- Summary strip: **Won / Lost / Active** counts, "Total Pass Through Rate" by date range, "Show Summary", "Export to XLS", "View Logs" buttons, filters for owner, date range and tag.
- Each column has "View All" and "Add an Opportunity"; cards show the opportunity name, owner avatar, dates, expected close date and a highlight for stale items (orange outline).
- Evidence: `images/video/07-*`, `images/site/group_222.png`.

### 2.7 Dashboards and analytics
- Posts & Comments time series (posts vs comments per day, weekday seasonality visible).
- "Ziptags used in posts & comments": donut chart plus ranked top-15 list with counts and a "View All" button, with a ziptag type filter.
- "Ziptags created and used" time series.
- Remember-date-range checkbox; info "i" tooltips on each panel.
- Sales **leaderboard** podium (top 3 with scores, Target, ranked list below).
- Exportable reports ("analytics and exportable reports" in the voiceover; XLS export seen on pipelines).
- Field heat map: tablet view shows a map (Makati / Forbes Park) with green-centred heat blobs, so location-stamped posts feed a heat layer.
- Evidence: `images/video/05-*`, `21-*` to `23-*`, `images/play-store/screenshot-3.png`, `images/site/group_220.png`, `group_222.png`.

### 2.8 Task and ticketing
- "Unfinished Tasks" screen with **Task Score Card**: completion-rate donut (66%), on hold and abandoned percentages, average time to complete, counts by status (Not Started, In Progress, Completed, Late, On Hold, Abandoned), "Tasks Average Breakdown" bar (average response time, resolution time, on-hold time).
- **Task create form:** status (Not Started), "Add Start Date & Time" toggle with date and time, optional due date, company ziptag, assignee tags; task posts show an "In Progress" status chip, assignee and due date, and an unfinished-tasks list with a count.
- **Ranked list with targets:** `#Proposal_Sent` view lists users with "Target for period" (182) and percent attainment bars (for example 102%, 97%, 91%).
- **Expenses:** "Expense Report" is a post type and the home tile shows expenses awaiting approval; approval flow details **unconfirmed**.
- Evidence: `images/video/26-*`, `27-*`, `images/site/sec_2_img_2.png`, `sec_3_img_1.png`, `sec_4_img_2.png`.

### 2.9 Communication integrations
- Explainer frames list face-to-face visits, voice calls, SMS/chat and email, video calls, and time and attendance as capture channels, plus "voice and video call integration" (stories logged against a company and contact).
- Which providers are integrated beyond the Viber and Cellular ziptags seen is **unconfirmed**.
- Evidence: `images/video/13-*`, `14-*`, `25-*`.

## 3. UI and design language (observed)
- **Metaphor:** social network. Feed of "stories", avatars, comments, "What's happening?" composer, tag/mention everything, lock icon for audience.
- **Mobile layout:** top app bar with back arrow and screen title (and search or gear on the right), underline tabs (Posts / User Dash; Stories / Intel Dash / Filter), blue text links for every ziptag and address, grey pill "chips" for filters and section headers, full-width rounded primary button (blue, white label).
- **Colour:** white surfaces, medium blue (about `#1F7AB8`) for links, buttons and headers, light-blue marketing backgrounds, charts in a red, pink, purple, green, orange palette on light grey panels. Profile bands use a darker steel blue.
- **Typography:** humanist sans (Lato-like) in product and marketing; dense small text on web dashboards.
- **Web app:** dark top bar with search, avatar, notifications and apps grid; wide light dashboard panels with an info icon on each chart title; horizontal Kanban with coloured stage headers.
- **Location is always visible:** every post shows "Near <address> (accuracy: N m)" in link style, even when accuracy is poor (one demo post shows 362512.0 m).
- Evidence: all `images/play-store/` and `images/video/` frames.

## 4. Gaps and unknowns
- Offline sync behaviour, conflict handling and what "create offline" stores.
- Role and permission model (only the per-post visibility dropdown is visible).
- Whether the web and mobile apps share one codebase; iOS availability.
- Pricing, limits, integrations list, API or export formats beyond XLS.
- Real-time features (the explainer's "monitor" claim) and notification behaviour.
- All screenshots are marketing mockups with demo data (dates from 2018 to 2023), so shipped UI may differ.

## 5. Comparison with JB Elite One

| Squadzip | JB Elite One today | Worth borrowing? |
|---|---|---|
| Clock-in with last known location and accuracy | HR attendance (P5), visit GPS check-in with distance to customer pin (SAL-07) | Show GPS accuracy next to every location stamp; one-tap clock-in card on the mobile home screen |
| Itinerary of the day with checkable items | Visit plans and tasks (P3) | "Today" card with progress counter per rep |
| Configurable report templates, about two minutes | Visit minutes with AI summary (SAL-08, SAL-09) | Template picker per team; checkbox touchpoint types make later analytics free |
| Ziptags (hashtags for activity, person, company, product) | Typed records, no free tagging | Optional tags on visits, minutes and tasks, with a tag page showing posts and a user dashboard |
| Social feed on every client | Customer 360 and visit list | Chronological stories and comments feed on the customer page, with photos and files tabs |
| Pipelines Kanban with Won/Lost/Active and pass-through rate | Pipeline (P1 Sales) | Pass-through rate by stage and date range; stale-card highlight |
| Posts-per-day and top-tags dashboards | KPI dashboards (P5) | Activity volume chart and top activity types as a rep-activity health check |
| Sales leaderboard podium | Targets and commission forecast (SAL-12) | Light leaderboard for the sales manager view |
| Heat map from location-stamped posts | Visit heat map and territories (SAL-11) | JB Elite already goes further (PO matching, penetration, missed opportunities) |
| Task Score Card (completion rate, average response and resolution time) | Service ticket SLA metrics (P6) | Similar scorecard exists; reuse the donut-plus-breakdown layout on the service dashboard |

JB Elite's advantages: ERP depth (RFQ to delivery, finance ledger, payroll), AI agents, visit-to-PO matching. Squadzip's advantage is a very light capture flow aimed at field staff.

## 6. Sources and files
- Homepage: https://squadzip.com (images in `images/site/`, converted from WebP to PNG).
- Google Play: https://play.google.com/store/apps/details?id=com.digitalspaceexplorer.squadzip (`images/play-store/`: app icon plus 3 screenshots).
- Explainer: https://www.youtube.com/watch?v=qPz5V_qVShI (transcript in `transcript.md`; 22 selected frames in `images/video/`, named `NN-t<seconds>s-<content>.png`). Fetched with Apify `starvibe/youtube-video-transcript` (transcript) and `streamers/youtube-video-downloader` (video, frames cut locally with ffmpeg).

## 7. Online research 2026-12-13

Public material found beyond sections 1 to 6. No account or live app was used. Squadzip publishes no help center or how-to pages, so screen layouts below that are not in the earlier frames come from changelogs and press text and are marked **inferred** where the source gives no layout. Screenshots in `images/online/android-0..2.png` (from the soft112 Android listing) repeat the Play Store set: View Story (service activity report), the `#Meeting` ziptag page and the analytics tablet view.

Sources: App Store listing https://apps.apple.com/us/app/squadzip/id1190063387 (version history 19.0.2 to 20.2.6); Android listing https://squadzip.soft112.com/ (changelog 15.0.5 to 20.2.12); Inquirer, "Customer relationship management goes high tech" https://business.inquirer.net/265481/customer-relationship-management-goes-high-tech; Plug and Play APAC, "Using Squadzip to Better Implement Strategy" https://www.plugandplayapac.com/post/using-squadzip-to-better-implement-strategy; Squadzip LinkedIn playbook "The Sales x Activity Matrix"; Manila Standard (403, not readable); Kickstart Ventures and Dealroom profiles (company facts only).

### 7.1 Version history facts (what the product added, in order)
- 15.0.5 (2023): redesign; template search; **recently used templates**; recent searches; auto-deletion of offline items and drafts; upgraded camera; story box; post earmarking; **itinerary creation**; bookmarking of ziptags.
- 18.0.0 (Dec 2024): **Report Grid** (reports as a table).
- 19.0.0 (Apr 2025): **attendance photo now required**.
- 19.2.0 (Oct 2025): image editing options; continuous photo scrolling from post to comments.
- 20.0.0 (Dec 2025): **cloud backup for offline posts**.
- 20.1.0 (Apr 2026): **Required Remarks**, **Auto-Approve Target Ziptag Fields**, **Quicktags in comments**.
- Traditional Chinese (Taiwan) localization (19.1.0).

### 7.2 Screens, layout, fields, buttons
- **Home (mobile):** tiles (Unfinished Tasks, deals not updated, Expenses for approval), clock card (Clock-In / Clock-Out, last clock-out, last location with accuracy, View Attendance Log), itinerary progress "n/N Itineraries Completed Today", then the composer "What's happening?" with quick links **Templates, Task, Event, Expense Report, Attendance**, a **Filter Feed** pill and the feed. Bottom or top nav: Search, Notifications, Squads, More. Search opens with recent searches (15.0.5).
- **Story card:** avatar, name (role - department), "wrote a story", lock icon (visibility), timestamp, "Near <address> (accuracy: Nm)", "Tagged: <person> and N others", "via Android/iOS"; ziptag header chip, a checked-option list, key-value fields, Remarks block, "Tagging:" list of people; a caret menu on the header; likes, comments below. **Quicktags** in comments (type to tag in a reply).
- **Composer:** title is the template or post type; toolbar Documents, Photos, Tag User, Ink, Events/Tasks; "Preview Location"; visibility dropdown; Story/Post button; template picker has search and a "recently used" list. Required fields (including Remarks, when the admin marks it so) block posting.
- **Attendance:** type Attendance; photo required (selfie); location resolved first ("Updating your location"); optional message; visibility. After posting the feed shows the "Clocked-In" post.
- **Itinerary:** a day plan the user creates ahead (visits, meetings, calls); items are checkable, progress counted on Home, an event has a "View Event" button; managers compare planned itineraries with actual activity (LinkedIn playbook "Monitoring sheet export").
- **Ziptag page:** header (icon by type, name, created at, created by, posts and comments counts, bookmark and gear), tabs Posts and User Dash, composer and quick links, Filter Feed. Types: Person, Company, Product, Group, Deal (Opportunity or Project), Event, Regular. Tagging a person makes that person's page. Bookmarked ziptags are a user shortcut list.
- **Pipeline:** Kanban per stage, Won / Lost / Active strip, pass-through rate per stage, stale highlight, a **reason for loss** prompt when a deal is marked lost (40% pricing in the example), targets entered per individual and rolled up to team and organization.
- **Team and manager views:** team dashboards of key activities, individual user profile pages with a User Dash, **Ranking dashboard** (points per key activity, higher value for proposals and orders than visits), leaderboard podium, loss reports by team or person, the **Sales x Activity Matrix** (target achievement vs activity points; four groups: Underutilized, Ineffective Hard Workers, Quota Achievers, Low Effort High Achievers), a monitoring sheet export (planned vs actual), an XLS export, managers see where reps are.
- **Report Grid (18.0):** the reports of one template as a table, one row per post (inferred).
- **Notifications:** bell with tagged-in, comment and mention items (inferred; the web app has the bell in the dark top bar).
- **Profile:** user page like a ziptag (name, role, department, posts, User Dash); settings from the More tab (inferred).

### 7.3 Flows step by step
1. **Start of day:** open Home, see tiles and "0/N Itineraries Completed". Create today's itinerary if empty (itinerary creation, 15.0.5), then tap Clock-In. Photo is required (19.0), the app waits for the location ("Updating your location"), the person adds an optional message and posts; the feed gets a Clocked-In story.
2. **Doing a visit:** tick the itinerary item; tap Templates (recent ones first, or search), pick e.g. `#Sales_Activity`; fill the checkboxes (Touchpoint Type), company ziptag, contact person ziptag, progress, remarks (required when marked), add photos and tag users; Post. Offline: an orange banner says posting still works; the post is backed up to the cloud (20.0) and sent later; drafts and sent offline items auto-delete.
3. **Feed and stories:** everyone with access sees the story; people like and comment, with quicktags in comments; tapping any blue ziptag opens its page with every related story and a User Dash.
4. **Tasks:** Task quick link opens a create form (status Not Started, optional start and due date, company ziptag, assignee tags); the task shows as a post, assignee updates its status; Unfinished Tasks screen with the Task Score Card.
5. **Pipeline:** open or create an opportunity ziptag (deal), move it through stages, when marked lost choose a reason; the pass-through rate and loss report update.
6. **End of day / manager review:** clock out (photo, location), managers open the team dashboard, ranking and matrix, compare plan and actual, export the monitoring sheet.
