// Read caches for offline screens (MOB-05). The last good answer is kept per signed-in user and path, so a phone
// shared by two people never shows one person's screens to the other; sign-out removes every cached screen.
import { NetworkError, request } from "./api";
import { storage } from "./storage";

const PREFIX = "jb_cache:";
let cacheUser: string | null = null;

/** The user whose screens are cached; null while signed out (nothing is read from or written to the cache). */
export function setCacheUser(userId: string | null) { cacheUser = userId; }

export const cacheKey = (userId: string, path: string) => `${PREFIX}${userId}:${path}`;

/** Read with an offline fallback: the last good answer for this user and path. */
export async function cachedGet<T = any>(path: string): Promise<{ data: T; stale: boolean }> {
  const user = cacheUser;
  try {
    const { data } = await request<T>(path);
    if (user) await storage.set(cacheKey(user, path), JSON.stringify(data));
    return { data, stale: false };
  } catch (e) {
    if (e instanceof NetworkError && user) {
      const raw = await storage.get(cacheKey(user, path));
      if (raw) return { data: JSON.parse(raw) as T, stale: true };
    }
    throw e;
  }
}

/** Remove every cached screen, for every user (sign-out). */
export async function clearCache(): Promise<void> {
  for (const k of await storage.keys()) if (k.startsWith(PREFIX)) await storage.remove(k);
}
