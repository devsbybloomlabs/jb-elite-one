// Push status shown in Settings (MOB-04). Kept apart from the registration code so screens can read it without
// importing the native notification module.
export type PushStatus = "unknown" | "on" | "off" | "denied" | "not_set_up" | "error";

export const PUSH_STATUS_TEXT: Record<PushStatus, string> = {
  unknown: "Checking alerts...",
  on: "Alerts are on for this phone",
  off: "Alerts are off for this phone",
  denied: "Alerts are blocked. Turn them on in the phone's Settings app.",
  not_set_up: "Push not set up on this build",
  error: "Could not turn on alerts. Try again later.",
};

let current: PushStatus = "unknown";
let detail: string | null = null;
const listeners = new Set<(s: PushStatus, d: string | null) => void>();

export const pushStatus = () => ({ status: current, detail });

export function setPushStatus(s: PushStatus, d: string | null = null): PushStatus {
  current = s;
  detail = d;
  listeners.forEach((fn) => fn(s, d));
  return s;
}

export function subscribePush(fn: (s: PushStatus, d: string | null) => void) {
  listeners.add(fn);
  fn(current, detail);
  return () => { listeners.delete(fn); };
}
