// Background location control (MOB-06). Updates run only while the phone is clocked in (the server then keeps only
// points inside working hours). Pure JS: safe to import from the background task, which has no React tree.
import * as Location from "expo-location";
import { Platform } from "react-native";
import { getToken, request, setToken } from "@/lib/api";
import { secure } from "@/lib/secure";
import { Consent, KV, clearBuffer, readConsent, recordAndSend, Point, saveConsent } from "./buffer";

export const LOCATION_TASK = "jb-location-sharing";
const SHIFT_TITLE = "JB Elite is sharing your location while you're at work";
const SHIFT_BODY = "Clock out in Settings when you finish.";

export type ConsentInfo = {
  eligible: boolean; granted: boolean; version: string; text: string; min_interval_s: number; max_batch: number;
};

export type StartResult = "started" | "running" | "web" | "no-permission";

/** Phones only: the browser has no background location (the app shows that instead of failing). */
export const nativeTracking = () => Platform.OS === "ios" || Platform.OS === "android";

export async function backgroundAvailable(): Promise<boolean> {
  if (!nativeTracking()) return false;
  try { return await Location.isBackgroundLocationAvailableAsync(); } catch { return false; }
}

export async function backgroundPermissionGranted(): Promise<boolean> {
  if (!nativeTracking()) return false;
  return (await Location.getBackgroundPermissionsAsync()).granted;
}

/** Foreground first, then background ("Always"). Call only after the user has read why. */
export async function requestLocationPermissions(): Promise<{ foreground: boolean; background: boolean }> {
  if (!nativeTracking()) return { foreground: false, background: false };
  const fg = await Location.requestForegroundPermissionsAsync();
  if (!fg.granted) return { foreground: false, background: false };
  const bg = await Location.requestBackgroundPermissionsAsync();
  return { foreground: true, background: bg.granted };
}

export async function startTracking(): Promise<StartResult> {
  if (!nativeTracking()) return "web";
  if (!(await backgroundPermissionGranted())) return "no-permission";
  if (await Location.hasStartedLocationUpdatesAsync(LOCATION_TASK)) return "running";
  await Location.startLocationUpdatesAsync(LOCATION_TASK, {
    accuracy: Location.Accuracy.Balanced,
    timeInterval: 60_000,
    distanceInterval: 50,
    pausesUpdatesAutomatically: false,
    showsBackgroundLocationIndicator: true,
    foregroundService: { notificationTitle: SHIFT_TITLE, notificationBody: SHIFT_BODY, notificationColor: "#1F99DD" },
  });
  return "started";
}

export async function stopTracking(): Promise<void> {
  if (!nativeTracking()) return;
  if (await Location.hasStartedLocationUpdatesAsync(LOCATION_TASK)) await Location.stopLocationUpdatesAsync(LOCATION_TASK);
}

// ---- server calls -------------------------------------------------------------------------------------------------

export async function loadConsent(): Promise<ConsentInfo> {
  return (await request<ConsentInfo>("/location/consent")).data;
}

/** Records the agreement on the server, then on this phone (where the background task reads it). */
export async function agreeConsent(userId: string, info: ConsentInfo, kv?: KV): Promise<void> {
  await request("/location/consent", { json: { granted: true, version: info.version } });
  await saveConsent({ userId, granted: true, version: info.version, maxBatch: info.max_batch }, kv);
}

/** Stops here first, so the phone stops at once even when the server cannot be reached. */
export async function withdrawConsent(userId: string, version: string, kv?: KV): Promise<"server" | "phone-only"> {
  const c = await readConsent(kv);
  await saveConsent(c ? { ...c, granted: false } : null, kv);
  await clearBuffer(kv);
  await stopTracking();
  try {
    await request("/location/consent", { json: { granted: false, version } });
    return "server";
  } catch {
    return "phone-only";
  }
}

export async function recordedToday(): Promise<number> {
  return (await request<{ count: number }>("/location/me?hours=24")).data.count;
}

/** Today's clock state from HR self-service: true when clocked in and not yet out, null when it could not be read. */
export async function fetchClockedIn(): Promise<boolean | null> {
  try {
    const { data } = await request<{ today: { time_in?: string | null; time_out?: string | null } | null }>("/hr/me/attendance");
    return !!data.today?.time_in && !data.today?.time_out;
  } catch {
    return null;
  }
}

export async function clock(action: "in" | "out") {
  return (await request<{ time_in?: string | null; time_out?: string | null }>("/hr/me/clock", { json: { action } })).data;
}

/** Start while clocked in with consent on this phone; stop otherwise. Offline (state unknown) leaves things as they are. */
export async function syncTracking(userId: string, clockedIn: boolean | null): Promise<StartResult | "stopped" | "unchanged"> {
  if (clockedIn === null) return "unchanged";
  const c: Consent | null = await readConsent();
  if (!clockedIn || !c?.granted || c.userId !== userId) {
    await stopTracking();
    return "stopped";
  }
  return startTracking();
}

// ---- used by the background task ----------------------------------------------------------------------------------

export function toPoint(loc: Location.LocationObject): Point {
  return {
    lat: loc.coords.latitude,
    lng: loc.coords.longitude,
    accuracy_m: loc.coords.accuracy ?? null,
    at: new Date(loc.timestamp).toISOString(),
  };
}

const SESSION_KEY = "jb_mobile_token"; // the session token (lib/auth.tsx), read because the task runs with no React tree

async function postPings(points: Point[]) {
  if (!getToken()) setToken(await secure.get(SESSION_KEY));
  await request("/location/pings", { json: { points } });
}

/** Called by the task for every batch the OS delivers. Never sends without consent (recordAndSend checks it). */
export async function handleLocations(locations: Location.LocationObject[], kv?: KV) {
  const c = await readConsent(kv);
  if (!c?.granted) {
    await stopTracking();
    return;
  }
  await recordAndSend({ userId: c.userId, points: locations.map(toPoint), maxBatch: c.maxBatch || 200, send: postPings, kv });
}
