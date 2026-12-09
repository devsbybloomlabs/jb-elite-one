# P18: Delight and trust (approved 2026-12-09)

- [ ] 18A Swipe to approve/reject with Undo (Sign-off Desk, expense approvals), pull to refresh (feed, approvals,
      notifications, lists on phones), live updates over server-sent events (feed, approvals, notifications, presence),
      light haptics and subtle sounds on key actions (clock in, approve, post), respecting reduced motion and a mute pref.
- [ ] 18B Web push for the installed app (VAPID keys in the integrations hub, subscribe on install, approvals,
      assignments, mentions, reminders), office-area clock-in reminder (in app when inside a geofence and not clocked
      in, plus a shift-start push), AI morning brief on Home (today's visits, overdue items, what needs you; mock when no key).
- [ ] 18C Selfie check on clock-in: face present check on the device, and a match check against the profile photo
      through the AI gateway (vision provider when configured, mock otherwise) that flags doubtful clock-ins for HR
      review instead of blocking; rule `clockin_face_check` (PLACEHOLDER).
- [ ] 18D Clean demo database: one command to rebuild the dev/demo database with clean, realistic data (no test junk),
      realistic people photos and clock-in photos, dates relative to today; never runs against staging or production.
