---
title: Mobile App
summary: Using the JB Elite One phone app in the field: sign in, visits and check-in, service jobs and reports, working offline, location sharing and alerts.
roles: sales_rep, sales_manager, service_engineer, service_manager
primary: sales_rep, service_engineer
---
The JB Elite One phone app is for field staff. Sales reps and managers use it for customer visits; service engineers use it for their jobs and after-work reports. Everyone can see approvals, expenses and alerts. The app works with no signal and sends your changes when you are back online. Your super admin tells you where to install it.

## How to install the web app on your phone
Besides the store app, JB Elite One can be installed from the browser. Open it on your phone and look for the card **Put JB Elite One on your home screen** on **Home**. On Android tap **Install**; on an iPhone tap **Share** in Safari, **Add to Home Screen**, then **Add**. It opens full screen and works like an app. Clock-in needs camera and location: allow them when asked (the Home guide explains what to do if they are blocked). On an iPhone, push alerts only work once the app is on the Home Screen.

## How to sign in to the mobile app
1. Open the app. Enter your **Work email** and **Password** (the same as the web app) and tap **Sign in**.
2. If your account uses two-step sign-in, enter the 6-digit code from your authenticator app as the **Authentication code** and tap **Verify**.
3. The app opens on **Today**, which shows your planned visits, your jobs, approvals waiting for you and unread alerts. Tap any card to open it.

The tabs at the bottom depend on your role: **Today**, **Visits** (sales), **Jobs** (service), **Approvals**, **Expenses** and **Alerts**. The gear icon at the top right opens **Settings**.

![Mobile app: visits](img/mobile-app-1.jpg)

## How to check in at a customer visit
1. Open **Visits**. **Planned** lists your coming visits, soonest first; **Recent** lists the rest.
2. Tap the visit, then tap **Check in**.
3. The app gets your position, then opens the camera. Take a photo of the site. A photo is needed to check in.
4. After check-in the visit shows whether you are at the customer site. If you are outside the check-in radius, it says "Flagged for review" so your manager can see why.

## How to take notes and record a meeting
1. On a checked-in visit, type in **Meeting notes** and tap **Save notes**.
2. To record, first ask the customer. Only if they agree, tick **The customer agreed to recording**, then tap **Start recording**.
3. Tap **Stop and upload** when the meeting ends. The AI turns the audio into draft minutes, shown as **Summary (AI draft)**. You review the draft and click **Confirm and create follow-ups** on the visit in the web app (**Fieldwork**) before any follow-up is created.

## How to check out or cancel a visit
- When you leave, tap **Check out** on the visit.
- To cancel a planned visit, type a **Reason for cancelling** (for example, customer on leave) and tap **Cancel visit**.

![Mobile app: an engineer's jobs](img/mobile-app-2.jpg)

## How to work a service job
1. Open **Jobs**. **My jobs** lists the work orders booked for you, and **Open tickets** shows your open tickets.
2. Tap a job to see the customer and address, the **Machine** and serial, and the **Problem**.
3. When you leave for the site, tap **En route**.
4. On arrival, tap **Check in with photo**. Take an arrival photo; the app adds your location. The job moves to on site.

## How to file the after-work report
1. On an on-site job, tap **File after-work report**.
2. Fill in **What you found** and **What you did**. **Root cause (optional)** helps the team spot repeat faults.
3. Pick the **Severity**: minor, major or critical.
4. Under **Parts used**, type in **Find a part** and tap the part to add it, then set the quantity. With no signal, part search does not work; type the SKU in the part line instead.
5. Under **Outcome**, choose **Fixed** or **Not fixed**. If not fixed, describe the **Follow-up needed** so your service manager can book it.
6. Enter the **Customer sign-off name** (the person at the site who accepted the work) and tap **File report**.
7. Back on the job, tap **Add report photo** to attach more photos.

## How offline mode works
Every change you make (check-in, notes, recording, check-out, en route, report, photos) is saved on the phone first, then sent in order when you have a connection.
- While waiting, you see "Saved offline, will sync" on the screen, and a count such as "2 to sync" at the top of the app.
- Lists open from your last sync with an "Offline" banner, so you can still see your visits and jobs.
- Steps for the same visit or job always go in order. A report never arrives before its check-in.
- Nothing is sent twice, even if the connection drops mid-send.

## How to fix a change that did not sync
If the server refuses a change (for example, the job was reassigned), it stays on the phone marked **needs attention**, and the top of the app shows "1 to fix".
1. Tap the count at the top, or open **Settings** > **Pending sync**.
2. Read the reason shown under the item.
3. Tap **Retry** (or **Try again** on the visit or job) once the problem is fixed, or **Remove** to drop the change.

When everything has gone through, **Pending sync** says "Everything is synced."

![Mobile app: settings, work hours and location sharing](img/mobile-app-3.jpg)

## How to share your location at work
Location sharing lets dispatch see where field staff are during working hours.
1. Open **Settings**. Under **Share location at work**, read the text and tap **Read and agree**.
2. Tap **Agree and continue**. Your phone then asks for location access. Choose "Always" (iPhone) or "Allow all the time" (Android), otherwise nothing is shared.
3. Under **Work hours**, tap **Clock in** when you start work. Sharing runs only while you are clocked in (or inside your working hours) and stops when you tap **Clock out**.
4. **Recorded today** shows how many points were sent today. Tap **Refresh** to update it.
5. To stop at any time, tap **Stop sharing**.

Nothing is recorded outside work hours or without your agreement. Location sharing is for sales reps, sales managers, service engineers and service managers. Who can share and how long points are kept (default 30 days) are PLACEHOLDER rules your admin confirms before go-live. Background location only works in the phone app, not in a browser.

## How to turn on push notifications
1. After your first sign-in, the app asks "Turn on alerts?". Tap **Turn on**, then allow notifications on the phone.
2. If you tapped **Not now**, open **Settings** > **Notifications** and tap **Turn on alerts**.
3. Tapping a notification opens the matching job, visit or approval. The **Alerts** tab lists the same notifications as the web bell; tap **Mark all read** to clear them.

You get phone alerts for approvals, tickets, jobs, visits (including a reminder before a planned visit), maintenance schedules, orders, shipments, expense claims and cash advances. The list is a PLACEHOLDER rule your admin can change.

## What the statuses mean
| Status | Meaning |
|---|---|
| Planned | Visit booked, not started. |
| Checked in | You are at the visit. |
| Completed | Visit checked out. |
| Cancelled | Visit or job cancelled. |
| scheduled | Job booked for you. |
| en route | You are on your way. |
| on site | Checked in at the job. |
| completed | Job report filed and the job is done. |
| needs attention | A change the server refused. See Pending sync. |

## FAQ
### Why can't I check in to a visit?
Check-in needs your location and a site photo. If the app says location or camera is off, allow them for JB Elite in the phone's Settings. Only planned visits can be checked in.

### My report says "Saved offline, will sync". Is it safe?
Yes. It is stored on the phone and sends by itself when you have signal. Keep the app installed and signed in until the count at the top disappears.

### Settings says "Alerts are blocked". What do I do?
You declined notifications in the phone's settings. Turn them on for JB Elite in the phone's Settings app.

### Does the app track me all the time?
No. Location is only shared after you agree, and only while you are clocked in or inside your working hours. You can tap **Stop sharing** at any time.

### What happens to my location consent when I sign out?
Sharing stops and the consent is removed from that phone. Agree again after you sign back in.

## Who to ask
- Your visits and sales work: your Sales Manager.
- Your jobs, reports and follow-ups: your Service Manager.
- Sign-in, the app not syncing, or alerts not arriving: your super admin or Bloom DevLabs support.
