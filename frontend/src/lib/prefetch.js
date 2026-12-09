/**
 * Prefetch for the welcome (P21 G). While the welcome shows after sign-in, the app fetches what the first screen will ask
 * for, so the welcome covers real work and the page opens filled:
 *
 *   prime("/today")           GET now; the first useApi("/today") within PRIME_MS takes this answer instead of asking again
 *   preloadRoute("/today")    load the route's code chunk (the same import() App.js makes lazily, so webpack shares it)
 *
 * A primed answer is used once and only by a plain GET with no params.
 */
import { api } from "@/lib/api";

const PRIME_MS = 15000;
const primed = new Map();

export function prime(path) {
  const p = api.get(path).catch(() => null);  // a failure is not cached: the page asks again itself
  primed.set(path, { at: Date.now(), p });
  return p;
}

/** The primed response for `path` (once), or null. */
export function takePrimed(path) {
  const hit = primed.get(path);
  if (!hit) return null;
  primed.delete(path);
  if (Date.now() - hit.at > PRIME_MS) return null;
  return hit.p;
}

// first path segment -> the page chunk App.js loads lazily for it
const CHUNKS = {
  today: () => import("@/pages/today/Today"),
  home: () => import("@/pages/home/Home"),
  hr: () => import("@/pages/hr/Hr"),
  dashboard: () => import("@/pages/Dashboard"),
};

export function preloadRoute(path) {
  const load = CHUNKS[String(path || "").split("/")[1]];
  return load ? load().catch(() => null) : Promise.resolve(null);
}
