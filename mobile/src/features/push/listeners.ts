// Foreground alerts, and taps on a notification route into the app (MOB-04). The link comes from the notification's
// data (`{ link }`, a web path) and is mapped by lib/links.ts; unknown links are ignored.
import * as Notifications from "expo-notifications";
import { router, type Href } from "expo-router";
import { Platform } from "react-native";
import { linkToRoute } from "@/lib/links";

export function routeForData(data: unknown): string | null {
  const link = (data as { link?: unknown } | null | undefined)?.link;
  return typeof link === "string" ? linkToRoute(link) : null;
}

function open(data: unknown) {
  const route = routeForData(data);
  if (route) router.push(route as Href);
}

/** Returns a cleanup function. Safe to call on web (it does nothing there). */
export function initPushListeners(): () => void {
  if (Platform.OS === "web") return () => {};
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
  });
  const sub = Notifications.addNotificationResponseReceivedListener((r) => open(r.notification.request.content.data));
  // a tap that opened the app from closed: handle it once, then forget it
  void Notifications.getLastNotificationResponseAsync().then((r) => {
    if (r) { open(r.notification.request.content.data); Notifications.clearLastNotificationResponse(); }
  });
  return () => sub.remove();
}
