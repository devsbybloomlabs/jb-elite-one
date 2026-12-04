// Expo push token for this phone (MOB-04): ask once with an explanation, register with /api/devices, and remove the
// token on sign-out. Web and builds without an EAS project id skip quietly and report "Push not set up on this build".
import Constants from "expo-constants";
import * as Notifications from "expo-notifications";
import { Alert, Platform } from "react-native";
import { request } from "@/lib/api";
import { storage } from "@/lib/storage";
import { setPushStatus, PushStatus } from "./status";

export const TOKEN_KEY = "jb_push_token_v1";
export const ASKED_KEY = "jb_push_asked_v1";
export const CHANNEL = "default";

export function projectId(): string | undefined {
  return (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas?.projectId
    ?? (Constants as { easConfig?: { projectId?: string } }).easConfig?.projectId;
}

export const pushSupported = () => Platform.OS !== "web" && !!projectId();

async function ensureChannel() {
  if (Platform.OS !== "android") return;
  await Notifications.setNotificationChannelAsync(CHANNEL, {
    name: "Alerts", importance: Notifications.AndroidImportance.HIGH, lightColor: "#1F99DD",
  });
}

/** Register this phone. `ask` lets it show the system permission prompt; otherwise it only refreshes a granted one. */
export async function enablePush({ ask }: { ask: boolean }): Promise<PushStatus> {
  if (!pushSupported()) return setPushStatus("not_set_up");
  let perm = await Notifications.getPermissionsAsync();
  if (!perm.granted) {
    if (!ask) return setPushStatus("off");
    perm = await Notifications.requestPermissionsAsync();
    if (!perm.granted) return setPushStatus("denied");
  }
  try {
    await ensureChannel();
    const { data: token } = await Notifications.getExpoPushTokenAsync({ projectId: projectId() });
    await request("/devices", {
      json: { token, platform: Platform.OS === "ios" ? "ios" : "android", app_version: Constants.expoConfig?.version },
    });
    await storage.set(TOKEN_KEY, token);
    return setPushStatus("on");
  } catch (e) {
    return setPushStatus("error", e instanceof Error ? e.message : null);
  }
}

/** Sign-out: forget this phone's token on the server, then here. */
export async function disablePush(): Promise<void> {
  const token = await storage.get(TOKEN_KEY);
  if (token) {
    try { await request("/devices/unregister", { json: { token } }); } catch { /* offline: the server drops it on the next send */ }
    await storage.remove(TOKEN_KEY);
  }
  setPushStatus(pushSupported() ? "off" : "not_set_up");
}

/** After sign-in: explain first, then ask (once). Already-granted phones just refresh their token. */
export async function maybePromptPush(): Promise<void> {
  if (!pushSupported()) return void setPushStatus("not_set_up");
  const perm = await Notifications.getPermissionsAsync();
  if (perm.granted) { await enablePush({ ask: false }); return; }
  if (perm.canAskAgain === false) return void setPushStatus("denied");
  if (await storage.get(ASKED_KEY)) return void setPushStatus("off");
  await storage.set(ASKED_KEY, "1");
  Alert.alert(
    "Turn on alerts?",
    "JB Elite can alert this phone about approvals, jobs and visits, even when the app is closed. You can change this in Settings at any time.",
    [
      { text: "Not now", style: "cancel", onPress: () => void setPushStatus("off") },
      { text: "Turn on", onPress: () => void enablePush({ ask: true }) },
    ],
  );
}
