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
  only while clocked in (Settings > Work hours). Points are buffered on the phone and sent in batches to
  `/api/location/pings`. Nothing is recorded or sent without consent.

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
- [ ] Clock out. Updates stop (the notification disappears). No new points after clock-out.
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
- The consent text and version are served by `GET /api/location/consent`. A new text needs a new version on the server.
