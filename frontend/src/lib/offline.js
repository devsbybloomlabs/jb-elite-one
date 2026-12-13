/**
 * Offline on the web (P11.1, extended in P20). Every field-day write (clock, post, comment, reaction, task tick, visit,
 * work order, expense) goes through `sendOrQueue`. With no connection it waits in this browser (IndexedDB, photos
 * included), stamped with `captured_at` (the moment the person did it) and an Idempotency-Key, and sends itself in
 * capture order when the connection is back. Nothing is dropped silently: a refusal (4xx) or a conflict reply (200 with
 * `conflict`) keeps the item in the outbox as "failed" with the plain reason and Retry / Remove.
 *
 * Optimistic apply: an item carries `kind` and a small `local` description. Screens read `usePending(kinds)` and merge
 * those in, so the action shows at once with a "Waiting to send" chip. When it is sent the item is deleted and
 * `useSentRefresh` fires, so the screen reloads and shows the server's record in its place.
 * The outbox is per signed-in person (`setOutboxUser`). Contract: docs/plan/phase-20-offline-first.md.
 * The last Home summary and feed are kept per person (`remember` / `recall`) so Home still opens offline.
 */
import { useEffect, useMemo, useState } from "react";
import { api, errorText } from "@/lib/api";

const DB = "jb_offline", STORE = "outbox";
const listeners = new Set();
const sentListeners = new Set();
let uid = null;

/** Who the outbox belongs to. Set by the shell once the person is known; other people's items are never shown or sent. */
export function setOutboxUser(id) {
  if (uid === (id || null)) return;
  uid = id || null;
  emit();
}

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
const mine = (it) => !it.user || it.user === uid; // items queued before P20 carry no owner
const when = (it) => new Date(it.captured_at || it.created).getTime();
// capture order, then the order they were queued (a claim and its submit can share one millisecond)
const order = (it) => it.seq ?? it.created ?? 0;
const all = () => tx("readonly", (s) => s.getAll()).then((x) => (x || []).filter(mine).sort((a, b) => when(a) - when(b) || order(a) - order(b)));
const put = (it) => tx("readwrite", (s) => s.put(it));
const del = (id) => tx("readwrite", (s) => s.delete(id));
const get = (id) => tx("readonly", (s) => s.get(id));

/**
 * A step that needs the answer of an earlier one (an expense claim needs the id of its receipt upload, "submit" needs
 * the claim's id) carries `dep: { on, pick, into: "field" | "path", field }`. When the earlier item is delivered, its
 * `pick` value is written into this item's JSON field, or into `{id}` in its path.
 */
async function resolveChildren(parent, data) {
  const kids = (await tx("readonly", (s) => s.getAll())).filter((k) => k.dep && !k.dep.done && k.dep.on === parent.id);
  for (const k of kids) {
    const v = data?.[k.dep.pick || "id"];
    const n = { ...k, dep: { ...k.dep, done: true } };
    if (k.dep.into === "path") n.path = k.path.replace("{id}", encodeURIComponent(v));
    else if (k.body.kind === "json") n.body = { ...k.body, data: { ...k.body.data, [k.dep.field]: v } };
    await put(n); // eslint-disable-line no-await-in-loop
  }
}

async function emit() {
  const items = await all().catch(() => []);
  listeners.forEach((fn) => fn(items));
}

const newId = () => (crypto.randomUUID && crypto.randomUUID()) || `${Date.now()}-${Math.random()}`;

/** True when the request never reached the server (no connection, DNS, CORS preflight blocked by the network). */
export const isNetworkError = (e) => !e?.response && (e?.code === "ERR_NETWORK" || e?.message === "Network Error" || !navigator.onLine);

/** Put `captured_at` on the payload (JSON object or FormData) unless the caller already did. */
export function stamp(form, at = new Date().toISOString()) {
  if (form instanceof FormData) {
    if (!form.has("captured_at")) form.append("captured_at", at);
    return { form, at: form.get("captured_at") };
  }
  const data = { ...(form || {}) };
  if (!data.captured_at) data.captured_at = at;
  return { form: data, at: data.captured_at };
}

function packBody(form) {
  return form instanceof FormData ? { kind: "form", entries: [...form.entries()].map(([k, v]) => [k, v, v?.name]) } : { kind: "json", data: form };
}
function unpackBody(b) {
  if (b.kind !== "form") return b.data;
  const body = new FormData();
  b.entries.forEach(([k, v, name]) => (v instanceof Blob ? body.append(k, v, name || "file") : body.append(k, v)));
  return body;
}

let lastSeq = 0;
const nextSeq = () => (lastSeq = Math.max(Date.now() * 1000, lastSeq + 1)); // strictly increasing within this browser
const record = (o) => ({ user: uid, kind: o.kind || "other", local: o.local || null, method: o.method || "post", tries: 0, created: Date.now(), seq: nextSeq(), ...o });

/**
 * Queue a write. `form` is a FormData (photos kept as Blobs) or a plain object sent as JSON.
 * `kind` + `local` let screens show it at once (see usePending); `method` defaults to post.
 */
export async function enqueue({ label, path, form, kind, local, method = "post", dep }) {
  const { form: f, at } = stamp(form);
  const id = newId();
  await put(record({ id, key: id, label, path, kind, local, method, dep, body: packBody(f), captured_at: at, status: "waiting", reason: null }));
  emit();
  return id;
}

/**
 * Send a write now, or queue it when there is no connection. Always stamps `captured_at`.
 * Returns { queued: true, id } or { data, conflict? }. A conflict reply (200 with `conflict`) also lands in the outbox,
 * as a flagged item with the plain reason, so the person can see why.
 */
export async function sendOrQueue({ label, path, form, key, kind, local, method = "post", headers }) {
  const { form: f, at } = stamp(form);
  const idem = key || newId();
  if (!navigator.onLine) return { queued: true, id: await enqueue({ label, path, form: f, kind, local, method }) };
  try {
    // `headers` go with this live try only (a step-up); anything the queue must keep goes in the form
    const r = await api[method](path, f, { headers: { ...headers, "Idempotency-Key": idem } });
    if (r.data?.conflict) {
      await put(record({ id: idem, key: idem, label, path, kind, method, body: packBody(f), captured_at: at, tries: 1, status: "conflict", reason: r.data.conflict }));
      emit();
      return { data: r.data, conflict: r.data.conflict };
    }
    return { data: r.data };
  } catch (e) {
    if (isNetworkError(e)) return { queued: true, id: await enqueue({ label, path, form: f, kind, local, method }) };
    throw e;
  }
}

let flushing = null;
/**
 * Send everything waiting, in the order it was captured. A refusal (4xx) or a conflict reply keeps the item with its
 * reason (and calls `onRefused`); a network error or server hiccup stops the run and keeps the rest waiting.
 */
export function flush(onRefused) {
  if (flushing || !navigator.onLine || !uid) return flushing;
  flushing = (async () => {
    // a step whose earlier step was still waiting is held back, then sent on a second pass once that one is delivered
    for (let pass = 0, held = true; held && pass < 3; pass++) {
    held = false;
    for (const stale of await all()) {
      const it = await get(stale.id); // fresh: an earlier step may just have filled in what this one needs
      if (!it || it.status === "failed" || it.status === "conflict") continue;
      if (it.dep && !it.dep.done) {
        const parent = await get(it.dep.on);
        if (!parent) { await put({ ...it, status: "failed", reason: "The step before this one was removed, so it cannot send." }); continue; }
        if (parent.status === "failed" || parent.status === "conflict") { await put({ ...it, status: "waiting", reason: "Waiting for the step before it to be accepted." }); continue; }
        held = true; // not delivered yet: never send a step before the one it depends on
        continue;
      }
      await put({ ...it, status: "sending" });
      emit();
      try {
        const r = await api[it.method || "post"](it.path, unpackBody(it.body), { headers: { "Idempotency-Key": it.key || it.id } });
        if (r.data?.conflict) {
          await put({ ...it, status: "conflict", reason: r.data.conflict, tries: it.tries + 1 });
          onRefused?.(it, r.data.conflict);
        } else {
          await resolveChildren(it, r.data);
          await del(it.id);
          sentListeners.forEach((fn) => fn({ item: it, data: r.data }));
        }
      } catch (e) {
        const code = e?.response?.status;
        if (isNetworkError(e) || !code || code >= 500 || code === 401 || code === 408 || code === 429) {
          await put({ ...it, status: "waiting", tries: it.tries + 1 });
          return; // connection trouble: the rest keeps waiting for the next try
        }
        const why = errorText(e);
        await put({ ...it, status: "failed", reason: why, tries: it.tries + 1 });
        onRefused?.(it, why);
      }
    }
    }
  })().finally(() => { flushing = null; emit(); });
  return flushing;
}

/** Try one failed item again (a refused one gets a new Idempotency-Key; a conflict replays the same send). */
export async function retryItem(id, onRefused) {
  const it = (await all()).find((x) => x.id === id);
  if (!it) return undefined;
  await put({ ...it, status: "waiting", reason: null, key: it.status === "failed" ? newId() : it.key });
  await emit();
  return flush(onRefused);
}

/** Throw an item away (the person chose to). */
export async function removeItem(id) {
  await del(id);
  emit();
}

/** Live list of everything in this person's outbox, in capture order. */
export function useOutbox() {
  const [items, setItems] = useState([]);
  useEffect(() => {
    listeners.add(setItems);
    emit();
    return () => listeners.delete(setItems);
  }, []);
  return items;
}

/** Items of the given kinds a screen should show in place (waiting, sending or failed; a conflict is already on the server). */
export function usePending(kinds) {
  const items = useOutbox();
  const k = [].concat(kinds).join("|");
  return useMemo(() => items.filter((it) => it.status !== "conflict" && k.split("|").includes(it.kind)), [items, k]);
}

/** Run `fn({item, data})` each time any item has been delivered; returns the unsubscribe. The outbox sheet uses it to
 *  show a delivered tick for a moment before the row goes (P21 H2). */
export function onSent(fn) {
  sentListeners.add(fn);
  return () => sentListeners.delete(fn);
}

/** Run `fn({item, data})` each time an item of these kinds has been delivered, so the screen can reload. */
export function useSentRefresh(kinds, fn) {
  const k = [].concat(kinds).join("|");
  useEffect(() => {
    const h = (e) => { if (k.split("|").includes(e.item.kind)) fn(e); };
    sentListeners.add(h);
    return () => sentListeners.delete(h);
  }, [k, fn]);
}

const urlCache = new Map();
/** Object URLs for the photos waiting in an item (so a pending post or report shows them at once). */
export function pendingPhotos(it, field = "photos") {
  if (it.body?.kind !== "form") return [];
  return it.body.entries.filter(([k, v]) => k === field && v instanceof Blob).map(([, v], i) => {
    const key = `${it.id}:${field}:${i}`;
    if (!urlCache.has(key)) urlCache.set(key, URL.createObjectURL(v));
    return urlCache.get(key);
  });
}

/** "Sent offline, delivered 11:40 AM" for a record the server marked offline (or "" when it was sent live). The stamp
 * is `offline` on posts, comments and reports, and per action elsewhere: `checkin_offline`, `checkout_offline` (visits,
 * work orders), `clock_in_offline`, `clock_out_offline` (attendance). */
export function offlineNote(rec, field = "offline") {
  const o = rec?.[field];
  if (!o) return "";
  if ((o.flags || []).includes("clock_skew")) return "The phone clock was ahead, so the time it reached us is kept";
  const at = deliveredAt(o, rec);
  return at ? `Sent offline, delivered ${at}` : "Sent offline";
}

/** "Delivered 2:15 AM" (or with the date when not today) for a key/value row labelled "Sent offline"; "" if sent live. */
export function offlineDelivered(rec, field = "offline") {
  const o = rec?.[field];
  if (!o) return "";
  if ((o.flags || []).includes("clock_skew")) return "Phone clock was ahead; time of arrival kept";
  const at = deliveredAt(o, rec);
  return at ? `Delivered ${at}` : "Yes";
}

function deliveredAt(o, rec) {
  const at = o.received_at || rec.received_at;
  if (!at) return "";
  const d = new Date(at), today = new Date().toDateString() === d.toDateString();
  return new Intl.DateTimeFormat("en-PH", today ? { hour: "numeric", minute: "2-digit" } : { dateStyle: "medium", timeStyle: "short" }).format(d);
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

/** Sign-out on a shared computer: drop this person's unsent changes and saved list copies, and ask the service worker
 *  to forget cached pages. Returns how many unsent changes were dropped. */
export async function forgetUser(userId) {
  let dropped = 0;
  try {
    const items = (await tx("readonly", (s) => s.getAll())) || [];
    const theirs = items.filter((it) => !it.user || it.user === userId);
    dropped = theirs.length;
    await Promise.all(theirs.map((it) => del(it.id)));
  } catch { /* no IndexedDB (private mode) */ }
  try {
    Object.keys(localStorage).filter((k) => k.startsWith(`jb_last:${userId}:`)).forEach((k) => localStorage.removeItem(k));
  } catch { /* storage blocked */ }
  try { navigator.serviceWorker?.controller?.postMessage({ type: "signed-out" }); } catch { /* no worker */ }
  setOutboxUser(null);
  return dropped;
}

/** How many changes this person still has waiting to send. */
export async function unsentCount() {
  try { return (await all()).length; } catch { return 0; }
}

/** Register the service worker that keeps the app itself loadable offline. */
export function registerServiceWorker() {
  if (!("serviceWorker" in navigator) || process.env.REACT_APP_OFFLINE === "off") return;
  window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
}
