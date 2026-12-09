/** Profile photos for everyone, loaded once: which people have one and its version, shared by every avatar on screen. */
import { useEffect, useSyncExternalStore } from "react";
import { api, avatarUrl, getToken } from "@/lib/api";

let map = {};
let loaded = false;
let inflight = null;
const listeners = new Set();
const emit = () => listeners.forEach((l) => l());

export function refreshAvatars() {
  if (!getToken()) return Promise.resolve();
  inflight = api.get("/activity/avatars").then((r) => { map = r.data.items || {}; loaded = true; emit(); }).catch(() => {}).finally(() => { inflight = null; });
  return inflight;
}
const subscribe = (l) => { listeners.add(l); return () => listeners.delete(l); };
const snapshot = () => map;

/** The photo URL for a user id, or null (then show initials). Loads the shared map on first use. */
export function useAvatarUrl(userId) {
  const m = useSyncExternalStore(subscribe, snapshot);
  useEffect(() => { if (!loaded && !inflight) refreshAvatars(); }, []);
  return userId && m[userId] ? avatarUrl(userId, m[userId]) : null;
}
