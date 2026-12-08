/**
 * Offline on the web (P11.1, Squadzip: "you are offline, but you can still post"). Clock-ins and posts made with no
 * connection wait in this browser (IndexedDB, photos included) and send themselves, in order, when it is back. Each
 * carries an Idempotency-Key, so a send that was cut off half way never posts twice (the backend middleware replays).
 * The last Home summary and feed are kept per person so Home still opens offline.
 */
import { useEffect, useState } from "react";
import { api, errorText } from "@/lib/api";

const DB = "jb_offline", STORE = "outbox";
const listeners = new Set();

function db() {
  return new Promise((res, rej) => {
    const r = indexedDB.open(DB, 1);
    r.onupgradeneeded = () => r.result.createObjectStore(STORE, { keyPath: "id" });
    r.onsuccess = () => res(r.result);
    r.onerror = () => rej(r.error);
  });
}
async function tx(mode, fn) {
  const d = await db();
  return new Promise((res, rej) => {
    const t = d.transaction(STORE, mode);
    const out = fn(t.objectStore(STORE));
    t.oncomplete = () => res(out?.result ?? out);
    t.onerror = () => rej(t.error);
  });
}
const all = () => tx("readonly", (s) => s.getAll()).then((x) => (x || []).sort((a, b) => a.created - b.created));

async function emit() {
  const items = await all().catch(() => []);
  listeners.forEach((fn) => fn(items));
}

/** True when the request never reached the server (no connection, DNS, CORS preflight blocked by the network). */
export const isNetworkError = (e) => !e?.response && (e?.code === "ERR_NETWORK" || e?.message === "Network Error" || !navigator.onLine);

/** Queue a write. `form` is a FormData (photos kept as Blobs) or a plain object sent as JSON. */
export async function enqueue({ label, path, form }) {
  const id = (crypto.randomUUID && crypto.randomUUID()) || `${Date.now()}-${Math.random()}`;
  const body = form instanceof FormData ? { kind: "form", entries: [...form.entries()].map(([k, v]) => [k, v, v?.name]) } : { kind: "json", data: form };
  await tx("readwrite", (s) => s.put({ id, label, path, body, created: Date.now(), tries: 0 }));
  emit();
  return id;
}

/** Send a write now, or queue it when there is no connection. Returns { queued } or the server's data. */
export async function sendOrQueue({ label, path, form, key }) {
  const idem = key || (crypto.randomUUID && crypto.randomUUID()) || `${Date.now()}`;
  if (!navigator.onLine) { await enqueue({ label, path, form }); return { queued: true }; }
  try {
    const r = await api.post(path, form, { headers: { "Idempotency-Key": idem } });
    return { data: r.data };
  } catch (e) {
    if (isNetworkError(e)) { await enqueue({ label, path, form }); return { queued: true }; }
    throw e;
  }
}

let flushing = null;
/** Send everything waiting, oldest first. A refusal (4xx) is dropped with its reason; a network error stops the run. */
export function flush(onRefused) {
  if (flushing || !navigator.onLine) return flushing;
  flushing = (async () => {
    for (const it of await all()) {
      let body;
      if (it.body.kind === "form") {
        body = new FormData();
        it.body.entries.forEach(([k, v, name]) => (v instanceof Blob ? body.append(k, v, name || "file") : body.append(k, v)));
      } else body = it.body.data;
      try {
        await api.post(it.path, body, { headers: { "Idempotency-Key": it.id } });
        await tx("readwrite", (s) => s.delete(it.id));
      } catch (e) {
        if (isNetworkError(e)) break;
        await tx("readwrite", (s) => s.delete(it.id));
        onRefused?.(it, errorText(e));
      }
    }
  })().finally(() => { flushing = null; emit(); });
  return flushing;
}

/** Live list of waiting writes. */
export function useOutbox() {
  const [items, setItems] = useState([]);
  useEffect(() => {
    listeners.add(setItems);
    emit();
    return () => listeners.delete(setItems);
  }, []);
  return items;
}

export function useOnline() {
  const [on, setOn] = useState(navigator.onLine);
  useEffect(() => {
    const up = () => setOn(true), down = () => setOn(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => { window.removeEventListener("online", up); window.removeEventListener("offline", down); };
  }, []);
  return on;
}

/** Keep the last answer for a key, per signed-in person, so a page can show it offline. */
export function remember(userId, key, data) {
  try { localStorage.setItem(`jb_last:${userId}:${key}`, JSON.stringify({ at: Date.now(), data })); } catch { /* full or private */ }
}
export function recall(userId, key) {
  try { return JSON.parse(localStorage.getItem(`jb_last:${userId}:${key}`))?.data ?? null; } catch { return null; }
}

/** Register the service worker that keeps the app itself loadable offline. */
export function registerServiceWorker() {
  if (!("serviceWorker" in navigator) || process.env.REACT_APP_OFFLINE === "off") return;
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}
