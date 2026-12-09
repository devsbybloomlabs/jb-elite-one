/** The unread notification count, polled once for the whole shell (bell, avatar dot and the bottom bar all read it). */
import { useEffect, useSyncExternalStore } from "react";
import { api, getToken } from "@/lib/api";

let count = 0;
let users = 0;
let timer = null;
const listeners = new Set();

export async function refreshUnread() {
  if (!getToken()) return;
  try {
    const next = (await api.get("/notifications/unread-count")).data.total;
    if (next !== count) { count = next; listeners.forEach((l) => l()); }
  } catch { /* offline: keep the last count */ }
}

const subscribe = (l) => {
  listeners.add(l);
  return () => listeners.delete(l);
};

export function useUnread() {
  useEffect(() => {
    users += 1;
    if (users === 1) { refreshUnread(); timer = setInterval(refreshUnread, 30000); }
    return () => {
      users -= 1;
      if (users === 0) { clearInterval(timer); timer = null; }
    };
  }, []);
  return useSyncExternalStore(subscribe, () => count, () => 0);
}
