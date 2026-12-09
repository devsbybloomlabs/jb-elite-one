// Settings an admin saves in Control Room > Integrations that the web app needs at run time (map tiles, Bloom embed
// addresses). The build-time REACT_APP_* values stay as the starting point; the server's saved values replace them
// after sign-in, and anything that shows a map or an embed re-renders when they arrive.
import { useSyncExternalStore } from "react";
import { api } from "@/lib/api";

const trim = (u) => (u || "").replace(/\/$/, "");

let state = {
  tilesUrl: process.env.REACT_APP_MAP_TILES_URL || "",
  connectEmbed: trim(process.env.REACT_APP_CONNECT_EMBED_URL),
  engageEmbed: trim(process.env.REACT_APP_ENGAGE_EMBED_URL),
  vapidKey: "",
};
const listeners = new Set();

export const getRuntime = () => state;

export function useRuntime() {
  return useSyncExternalStore((fn) => { listeners.add(fn); return () => listeners.delete(fn); }, getRuntime);
}

export async function loadRuntimeConfig() {
  try {
    const { data } = await api.get("/meta/runtime-config");
    const next = {
      tilesUrl: data.map_tiles_url || "",
      connectEmbed: trim(data.connect_embed_url),
      engageEmbed: trim(data.engage_embed_url),
      vapidKey: data.vapid_public_key || "",
    };
    if (JSON.stringify(next) !== JSON.stringify(state)) {
      state = next;
      listeners.forEach((fn) => fn());
    }
  } catch {
    /* keep the build-time values */
  }
}
