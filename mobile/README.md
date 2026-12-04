# JB Elite One mobile

Expo SDK 58 app (expo-router, TypeScript) for field staff. Run it with `npx expo start`; build with EAS. The web
build is for testing only.

## Mobile service (P9: MOB-03 to MOB-06)

- **Jobs** (`src/app/(tabs)/jobs`, `src/features/jobs`): work orders assigned to the signed-in engineer. En route,
  check-in with GPS and a camera photo, the after-work report (parts search, severity, fixed or follow-up, sign-off),
  and report photos. Every write goes through the offline outbox in order, so it works with no signal.
- **Push** (`src/features/push`): asks for notification permission after sign-in with an explanation, registers the
  Expo token with `/api/devices`, and removes it on sign-out. Taps route through `lib/links.ts`.
- **Background location** (`src/features/location`): consent is shown in Settings with the server's text. Updates run
  only while clocked in (Settings > Work hours; one clock-in per day, so after clocking out it reads "Clocked out for
  today"). Points are buffered on the phone and sent in batches to `/api/location/pings` with an Idempotency-Key per
  batch; the server stores each point once. Nothing is recorded or sent without consent. Settings shows "Sharing on
  this phone" from the phone's own state and the server's agreement on its own line ("Turn on sharing on this phone"
  when the server has it but this phone does not). Stopping goes through the offline queue. A 403 from the server or a
  new consent version stops sharing, empties the buffer and asks for agreement again.
- The background task is defined in `index.ts` (the app's `main`), before `expo-router/entry`, so a background launch
  finds it. The session token is stored readable after first unlock so the task can send while the phone is locked.

## Session and offline queue

- An expired session (401) never loses queued changes: sending pauses and sign-in says "Sign in again to send N saved
  changes". The same user carries on; a different user must discard the unsent changes first. Sign-out with unsent
  changes asks first ("Sign out anyway").
- Cached screens are stored per user and removed on sign-out.
- Pending sync: Remove works for any item not being sent; an item that fails 8 times, or whose photo is gone, is parked
  with the reason. "Submit claim" without signal queues the create and then the submit.
- A push-token removal from an offline sign-out is sent once online; a rotated push token is registered again. A token
  moving to whoever signed in last on a shared phone is by design.

Web-test environment variables: `EXPO_PUBLIC_API_URL` (default `http://localhost:8011`).

Web build and E2E:

```bash
cd mobile && EXPO_PUBLIC_API_URL=http://localhost:8011 npx expo export -p web --output-dir dist-service
npx -y serve dist-service -l 3015 -s
cd ../e2e && E2E_API_URL=http://localhost:8011 E2E_MOBILE_SERVICE_URL=http://localhost:3015 \
  npx playwright test tests/mobile-service.spec.js --project=desktop
```

## Device checklist

Web cannot show push or background location. Run these on a physical iPhone and Android phone with a development
build (`eas build --profile development`). Expo Go does not include these native modules.

Push (MOB-04)

- [ ] Set `EAS_PROJECT_ID` so `extra.eas.projectId` is set. Without it Settings says "Push not set up on this build".
- [ ] Sign in: the alert explanation appears once, before the system prompt. "Not now" leaves alerts off and Settings
      offers "Turn on alerts".
- [ ] Settings shows "Alerts are on for this phone". `GET /api/devices/mine` lists the phone's token.
- [ ] Send a test notification from the backend (`PUSH_MODE=expo`) with `data.link` set to `/service/work-orders/<id>`.
      The phone shows it in the foreground and in the background.
- [ ] Tap a notification from the lock screen while the app is closed. It opens that job. Repeat for an approval link.
- [ ] Android: the notification uses the "Alerts" channel (Settings > Apps > JB Elite > Notifications).
- [ ] Sign out, then check `/api/devices/mine` no longer lists the phone. A later sign-in registers it again.
- [ ] Deny the permission: Settings shows "Alerts are blocked" and no token is registered.

Background location (MOB-06)

- [ ] Agree in Settings. The foreground prompt comes first, then "Always" on iOS and "Allow all the time" on Android.
      Deny "Always": Settings says location is off and nothing is recorded.
- [ ] Clock in. The Android foreground-service notification reads "JB Elite is sharing your location while you're at
      work". iOS shows the blue location bar.
- [ ] Walk or drive for 5 minutes. `GET /api/location/me?hours=1` shows points at about one-minute spacing. Settings
      "Recorded today" goes up.
- [ ] Airplane mode for 5 minutes, then turn it off. Buffered points arrive (check the server count) and no point is
      duplicated.
- [ ] Clock out. Updates stop (the notification disappears). No new points after clock-out. Settings says "Clocked out
      for today" and offers no second clock-in.
- [ ] Lock the phone while clocked in for 10 minutes. Points keep arriving (the task reads the token after first unlock).
- [ ] Stop sharing in Settings. Updates stop at once and the phone buffer is empty.
- [ ] Sign out while sharing. Updates stop and the consent is removed on the phone.
- [ ] Kill the app while clocked in. The background updates keep running and the server keeps only in-hours points.
- [ ] Battery: with sharing on for a full shift, check the OS battery report and note the drain in the QA log.

Jobs (MOB-03, MOB-05) on a device

- [ ] Check in with the camera and location on. The photo arrives in the report (`checkin.photo`).
- [ ] Airplane mode: en route, check-in and the report show "Saved offline, will sync". Back online, they arrive once,
      in order.
- [ ] Force-close the app while offline with queued steps. Reopen it: the steps are still listed under "Waiting to
      sync" and send after reconnecting.

## Notes

- Push and background location are PLACEHOLDER until JB Elite confirms what should alert and how long location is kept
  (`devices/rules.py`, `location_tracking` rule).
- The consent text and version are served by `GET /api/location/consent`. A new text needs a new version on the server;
  phones that agreed to the old one stop sharing and ask again.
