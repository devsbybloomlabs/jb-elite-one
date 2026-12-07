// BugSmash review widget: pinned feedback for staff review rounds (staff app only, never the portal).
// Off unless REACT_APP_BUGSMASH_ENABLED=true AND a project id is set. The widget serializes the page DOM
// and sends it to BugSmash, and JB pages hold finance, HR and payroll data, so only enable it for a
// bounded review window and keep it off at go-live.
//
// The widget has no public "open" API, no option to hide its floating button and no theming options
// (only projectId, version, locale, position, user). It renders into an OPEN shadow root
// (#bugsmash-widget-root), so we add one style there that hides its launcher and swaps its accent
// (#4c5eff) for JB blue and Manrope, and we open it by clicking its own trigger from the sidebar's
// "Report a bug" item. If a future widget version changes that markup, the style simply matches
// nothing: the default launcher and colours come back and feedback still works.
import { BugSmash } from "bugsmash-widget";

const ROOT_ID = "bugsmash-widget-root";
const STYLE_ID = "jb-bugsmash-theme";

const JB = "#1F99DD";
const JB_GLOW = "rgba(31,153,221,0.45)";

// Every widget rule that carries its accent, restated in JB colours (black text on JB blue, as in the app).
export const THEME_CSS = `
  :host { font-family: "Manrope", ui-sans-serif, system-ui, sans-serif; }
  .bs-pin-number { font-family: inherit; }
  .bs-trigger-wrap { display: none !important; }
  .bs-viewport-border { border-color: ${JB}; box-shadow: inset 0 0 0 1px rgba(31,153,221,0.15); }
  .bs-highlight { outline-color: ${JB}; background: rgba(31,153,221,0.06); }
  .bs-pin { background: ${JB}; border-color: #0f0f10; }
  .bs-pin-number { color: #000; }
  .bs-pin:hover { box-shadow: 0 4px 14px ${JB_GLOW}; }
  .bs-submit-btn, .bs-name-submit { background: ${JB}; color: #000; }
  .bs-name-modal { background: #141414; color: #fff; border: 1px solid rgba(255,255,255,0.1); }
  .bs-name-input:focus { border-color: ${JB}; }
`;

/** Widget config from env, or null when BugSmash is off. `user` skips the widget's name prompt. */
export function bugsmashConfig(env = process.env, user = null) {
  const projectId = env.REACT_APP_BUGSMASH_PROJECT_ID;
  if (env.REACT_APP_BUGSMASH_ENABLED !== "true" || !projectId) return null;
  const config = { projectId, position: "bottom-left" };
  if (env.REACT_APP_BUGSMASH_VERSION) config.version = env.REACT_APP_BUGSMASH_VERSION;
  if (user?.name) config.user = user.email ? { name: user.name, email: user.email } : { name: user.name };
  return config;
}

export const bugsmashEnabled = (env = process.env) => Boolean(bugsmashConfig(env));

const widgetRoots = (doc) => [...doc.querySelectorAll(`#${ROOT_ID}`)].map((h) => h.shadowRoot).filter(Boolean);
const widgetRoot = (doc) => widgetRoots(doc).find((r) => r.querySelector(".bs-trigger")) || null;

/**
 * Hide the floating button and apply the JB theme on every widget root (a stray second instance must
 * never show the stock launcher). True when the widget's markup was found.
 */
export function applyTheme(doc = document) {
  const roots = widgetRoots(doc).filter((r) => r.querySelector(".bs-trigger"));
  for (const root of roots) {
    if (root.querySelector(`#${STYLE_ID}`)) continue;
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = THEME_CSS;
    root.appendChild(style);
  }
  return roots.length > 0;
}

/** Start feedback mode. Returns "opened", "paused" (comments paused on that BugSmash version) or "missing". */
export function openBugSmash(doc = document) {
  const btn = widgetRoot(doc)?.querySelector(".bs-trigger");
  if (!btn) return "missing";
  if (btn.disabled) return "paused";
  btn.click();
  return "opened";
}

// BugSmash.init awaits a network call before it registers its instance, so a destroy() made during that
// wait does nothing and the next init adds a second widget (StrictMode runs effects twice; the shell
// restarts it when the user loads). Every init and destroy therefore runs in order on one chain: a destroy
// always follows the init it cancels, and an init cancelled before it starts never runs.
let lifecycle = Promise.resolve();

/**
 * Esc fix. In pin mode the widget swallows every keydown at the window (capture phase) unless the event
 * comes from inside the widget, its own Esc handler included. Opened from its own launcher, focus sits
 * inside the widget; opened from our sidebar or form, focus is on the page, so Esc did nothing. Inside
 * the comment box, editor extensions (Grammarly) can also eat Esc before the widget sees it. This
 * listener is registered before the widget's blocker (same target and phase run in order), so while pin
 * mode is on it takes every Esc first and presses the widget's own exit button.
 */
// Pin mode (and its comment box) shows the blue viewport frame; the exit button hides while the box is open.
const pinModeOn = (doc) => {
  const frame = widgetRoot(doc)?.querySelector(".bs-viewport-border");
  return Boolean(frame) && getComputedStyle(frame).display !== "none";
};

export function escapeBridge(doc = document) {
  return (e) => {
    if (e.key !== "Escape") return;
    if (!pinModeOn(doc)) return;
    const exit = widgetRoot(doc)?.querySelector(".bs-exit-btn");
    if (!exit) return;
    e.preventDefault();
    e.stopImmediatePropagation();
    exit.click();
  };
}

/** Load the widget when enabled. Returns a cleanup function (always safe to call). */
export function startBugSmash(env = process.env, user = null, doc = document) {
  const config = bugsmashConfig(env, user);
  if (!config) return () => {};
  const onKey = escapeBridge(doc);
  const win = doc.defaultView;
  win.addEventListener("keydown", onKey, true);
  let live = true;
  lifecycle = lifecycle
    .then(() => (live ? BugSmash.init(config) : undefined))
    .then(() => { if (live) applyTheme(doc); })
    .catch(() => { /* widget failed to load: nothing to theme */ });
  return () => {
    if (!live) return;
    live = false;
    win.removeEventListener("keydown", onKey, true);
    lifecycle = lifecycle.then(() => {
      try { BugSmash.destroy(); } catch { /* widget already gone */ }
    });
  };
}

/** Resolves once every queued init/destroy has run (tests and callers that must wait for the widget). */
export const bugsmashSettled = () => lifecycle;

// ── Form reports (Report a bug dialog) ──────────────────────────────────────────────────────────────
// The package exports only init/destroy, so a report without a pin posts to the same endpoints the
// widget uses (api.bugsmash.io /api/v2/feedback/widget/...). They need no auth but are not a documented
// public API: if BugSmash changes them, sendReport throws and the dialog says so; pinning still works.
const API = "https://api.bugsmash.io/api/v2/feedback/widget";

export const REPORT_TYPES = [
  { value: "broken", label: "Something's broken" },
  { value: "looks", label: "Looks wrong" },
  { value: "idea", label: "Idea" },
];
const typeLabel = (v) => REPORT_TYPES.find((t) => t.value === v)?.label || REPORT_TYPES[0].label;

// Same rules as the widget: a number, "V2" or a version name picks that version, else the latest one.
export function matchVersion(versions, wanted) {
  if (!versions?.length) return null;
  const w = wanted == null ? "" : String(wanted).trim();
  if (!w) return versions.find((v) => v.isLatest) ?? versions[0];
  const n = /^\d+$/.test(w) ? Number(w) : /^v(\d+)$/i.test(w) ? Number(w.slice(1)) : null;
  if (n != null) return versions.find((v) => v.versionNo === n) ?? null;
  return versions.find((v) => v.versionName?.trim().toLowerCase() === w.toLowerCase()) ?? null;
}

const paused = (p) => (typeof p === "boolean" ? p : typeof p === "number" ? p === 1
  : typeof p === "string" ? ["1", "true"].includes(p.trim().toLowerCase()) : false);

let versionCache = null;
/** The target BugSmash version: `{ id, paused }`. Cached for the session. */
export function resolveVersion(env = process.env, fetchImpl = fetch) {
  if (!versionCache) {
    const url = `${API}/versions?projectId=${encodeURIComponent(env.REACT_APP_BUGSMASH_PROJECT_ID)}`;
    versionCache = fetchImpl(url)
      .then((r) => { if (!r.ok) throw new Error(`BugSmash versions: HTTP ${r.status}`); return r.json(); })
      .then((j) => {
        const v = matchVersion(j.data, env.REACT_APP_BUGSMASH_VERSION);
        if (!v) throw new Error("BugSmash version not found");
        return { id: v.id, paused: paused(v.pauseComment) };
      })
      .catch((e) => { versionCache = null; throw e; });
  }
  return versionCache;
}
export const _resetVersionCache = () => { versionCache = null; };

/** The comment text: type, what happened, then one context line. */
export function reportText({ type, text, context }) {
  const body = `[${typeLabel(type)}] ${text.trim()}`;
  return context ? `${body}\n\n${context}` : body;
}

// ── Page snapshot ────────────────────────────────────────────────────────────────────────────────────
// BugSmash's app lists only comments that carry a page snapshot (checked 2026-12-06: form reports without
// one were stored but never shown). This mirrors the widget's own capture (bugsmash-widget 1.1.0): the
// page HTML with absolute URLs and inlined CSS rules (cap 2M chars), gzipped and base64-encoded, plus the
// viewport. Our own dialog and the scroll lock it puts on <body> are left out of the snapshot.
const CSS_CAP = 2e6;

function absolute(u, base) {
  if (!u || u.startsWith("data:") || u.startsWith("blob:")) return u;
  try { return new URL(u, base).href; } catch { return u; }
}

function inlineCss(doc) {
  let css = "";
  for (const sheet of Array.from(doc.styleSheets || [])) {
    let rules;
    try { rules = Array.from(sheet.cssRules || []); } catch { continue; } // cross-origin sheet
    for (const r of rules) {
      if (css.length + r.cssText.length > CSS_CAP) return css;
      css += `${r.cssText}\n`;
    }
  }
  return css;
}

/** The page as BugSmash's widget would send it, minus `exclude` (body-level nodes, e.g. our dialog). */
export function snapshotHtml(doc = document, exclude = []) {
  const win = doc.defaultView;
  const base = win.location.href;
  const clone = doc.documentElement.cloneNode(true);
  // Body children map 1:1 between page and clone, so drop excluded ones by index.
  const kids = Array.from(doc.body.children);
  const cloneKids = Array.from(clone.querySelector("body").children);
  const drop = new Set(exclude.map((el) => kids.indexOf(el)).filter((i) => i >= 0));
  drop.add(kids.findIndex((el) => el.id === ROOT_ID));
  cloneKids.forEach((el, i) => { if (drop.has(i)) el.remove(); });
  const body = clone.querySelector("body");
  body.removeAttribute("data-scroll-locked");
  body.style.removeProperty("pointer-events");
  clone.querySelectorAll("[aria-hidden]").forEach((el) => { if (el.id === "root") el.removeAttribute("aria-hidden"); });
  // Same URL fixes as the widget: the snapshot renders on BugSmash's side.
  const live = Array.from(doc.querySelectorAll("img"));
  const copies = Array.from(clone.querySelectorAll("img"));
  live.forEach((img, i) => { if (copies[i] && img.currentSrc) { copies[i].setAttribute("src", img.currentSrc); copies[i].removeAttribute("srcset"); } });
  for (const el of Array.from(clone.querySelectorAll("*"))) {
    for (const a of ["href", "poster", "src"]) { const v = el.getAttribute(a); if (v) el.setAttribute(a, absolute(v, base)); }
    const ss = el.getAttribute("srcset");
    if (ss && !ss.includes("data:")) el.setAttribute("srcset", ss.split(",").map((part) => {
      const [u, ...rest] = part.trim().split(/\s+/);
      return u ? [absolute(u, base), ...rest].join(" ") : part;
    }).join(", "));
  }
  const doctype = doc.doctype ? new win.XMLSerializer().serializeToString(doc.doctype) : "<!DOCTYPE html>";
  const css = inlineCss(doc);
  const head = `<base href="${base}"><style>.annotation-dot { display: none !important; }</style>${css ? `<style data-bugsmash-runtime>${css}</style>` : ""}`;
  const html = doctype + clone.outerHTML;
  return /<head>/i.test(html) ? html.replace(/<head>/i, `<head>${head}`) : doctype + head + clone.outerHTML;
}

async function gzipBase64(text) {
  const stream = new Blob([text]).stream().pipeThrough(new CompressionStream("gzip"));
  const bytes = new Uint8Array(await new Response(stream).arrayBuffer());
  let bin = "";
  for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
  return btoa(bin);
}

/** The capture fields the widget sends with a pin, for the whole visible screen. */
export async function capturePage(doc = document, exclude = [], compress = gzipBase64) {
  const win = doc.defaultView;
  const viewport = {
    width: win.innerWidth, height: win.innerHeight, devicePixelRatio: win.devicePixelRatio,
    scrollX: win.scrollX, scrollY: win.scrollY, aspectRatio: win.innerWidth / win.innerHeight,
  };
  return {
    html: await compress(snapshotHtml(doc, exclude)),
    boundingBox: { top: win.scrollY, left: win.scrollX, width: win.innerWidth, height: win.innerHeight },
    viewport,
    screenshotEnvironment: { colorScheme: win.matchMedia?.("(prefers-color-scheme: dark)").matches ? "dark" : "light" },
  };
}

const escapeHtml = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
/** Plain text to the paragraph HTML the widget's editor sends. */
export const toHtml = (text) => text.split(/\n+/).filter((l) => l.trim()).map((l) => `<p>${escapeHtml(l)}</p>`).join("");

/**
 * Post a form report to BugSmash with a snapshot of the visible page, so it shows in BugSmash like a pin.
 * `exclude`: body-level nodes to leave out of the snapshot (the open dialog). Resolves with the number.
 */
export async function sendReport({ type, text, file, user, context, exclude = [] }, { env = process.env, fetchImpl = fetch, win = window, doc = document, compress } = {}) {
  const version = await resolveVersion(env, fetchImpl);
  if (version.paused) throw new Error("paused");
  const anchor = doc.querySelector("main") || doc.body;
  const rect = anchor.getBoundingClientRect();
  const form = new FormData();
  const add = (k, v) => form.append(k, String(v));
  add("projectId", env.REACT_APP_BUGSMASH_PROJECT_ID);
  add("projectVersionId", version.id);
  add("text", toHtml(reportText({ type, text, context })));
  add("feedbackByName", user?.name || "JB Elite staff");
  if (user?.email && /^\S+@\S+\.\S+$/.test(user.email)) add("feedbackByEmail", user.email);
  add("url", win.location.href);
  add("screenSize", `${win.innerWidth}x${win.innerHeight}`);
  add("status", "A");
  add("relX", 0.5); add("relY", 0.5); add("cx", 0.5); add("cy", 0.5);
  add("domPath", anchor.tagName.toLowerCase());
  add("tagName", anchor.tagName);
  add("elementWidth", Math.round(rect.width));
  add("elementHeight", Math.round(rect.height));
  add("textContent", "");
  if (file) form.append("attachment", file);
  const post = async (body) => {
    const res = await fetchImpl(`${API}/add-review`, { method: "POST", body });
    if (!res.ok) {
      let detail = "";
      try { detail = (await res.text()).slice(0, 300); } catch { /* no body */ }
      throw new Error(`BugSmash: HTTP ${res.status}${detail ? ` ${detail}` : ""}`);
    }
    const j = await res.json().catch(() => ({}));
    return j.data?.number ?? null;
  };
  // The snapshot is what makes BugSmash list the report, but it is also the large, fragile part. If capturing
  // it or posting it fails, send the text alone rather than lose the report.
  let withSnapshot = null;
  try {
    const cap = await capturePage(doc, exclude, compress);
    withSnapshot = new FormData();
    for (const [k, v] of form.entries()) withSnapshot.append(k, v);
    withSnapshot.append("screenshotHtml", cap.html);
    withSnapshot.append("isCompressed", "1");
    withSnapshot.append("screenshotBoundingBox", JSON.stringify(cap.boundingBox));
    withSnapshot.append("screenshotViewport", JSON.stringify(cap.viewport));
    withSnapshot.append("screenshotEnvironment", JSON.stringify(cap.screenshotEnvironment));
  } catch (e) {
    console.warn("BugSmash snapshot failed, sending text only", e);
  }
  if (withSnapshot) {
    try { return await post(withSnapshot); } catch (e) { console.warn("BugSmash report with snapshot failed, retrying text only", e); }
  }
  return post(form);
}

/** What to tell the reviewer: paused round, a BugSmash refusal (with its status), or no connection at all. */
export function sendErrorMessage(e) {
  if (e?.message === "paused") return "Feedback is paused for this review round.";
  const status = /HTTP \d+/.exec(e?.message || "")?.[0];
  if (status) return `Couldn't send (${status}). Try again, or point at it on the page instead.`;
  return "Couldn't reach BugSmash. Check that nothing blocks api.bugsmash.io (an ad or privacy blocker, a firewall) and try again.";
}

let prefill = null;
function stopPrefill() {
  if (!prefill) return;
  prefill.obs.disconnect();
  clearTimeout(prefill.timer);
  prefill = null;
}

/**
 * Start pin mode with the widget's comment box pre-filled once it opens. Returns openBugSmash's result.
 * If the widget's markup changes, the box simply opens empty.
 */
export function pinWithText(text, doc = document) {
  const result = openBugSmash(doc);
  const root = widgetRoot(doc);
  if (result !== "opened" || !root || !text) return result;
  stopPrefill();
  const fill = () => {
    const editor = root.querySelector(".bs-editor");
    if (!editor) return false;
    if (!editor.textContent.trim()) {
      editor.textContent = text;
      editor.dispatchEvent(new Event("input", { bubbles: true }));
    }
    return true;
  };
  // One pending prefill at a time; it ends when the box opens or pin mode is left without one.
  const obs = new MutationObserver(() => { if (fill() || !pinModeOn(doc)) stopPrefill(); });
  obs.observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ["style"] });
  const timer = setTimeout(stopPrefill, 120000);
  prefill = { obs, timer };
  return result;
}

/** Whether the widget is loaded and ready to pin. */
export const widgetReady = (doc = document) => Boolean(widgetRoot(doc));
