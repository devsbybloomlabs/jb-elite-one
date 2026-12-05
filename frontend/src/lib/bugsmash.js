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

const widgetRoot = (doc) => doc.getElementById(ROOT_ID)?.shadowRoot || null;

/** Hide the floating button and apply the JB theme. True when the widget's markup was found. */
export function applyTheme(doc = document) {
  const root = widgetRoot(doc);
  if (!root || !root.querySelector(".bs-trigger")) return false;
  if (!root.querySelector(`#${STYLE_ID}`)) {
    const style = doc.createElement("style");
    style.id = STYLE_ID;
    style.textContent = THEME_CSS;
    root.appendChild(style);
  }
  return true;
}

/** Start feedback mode. Returns "opened", "paused" (comments paused on that BugSmash version) or "missing". */
export function openBugSmash(doc = document) {
  const btn = widgetRoot(doc)?.querySelector(".bs-trigger");
  if (!btn) return "missing";
  if (btn.disabled) return "paused";
  btn.click();
  return "opened";
}

/** Load the widget when enabled. Returns a cleanup function (always safe to call). */
export function startBugSmash(env = process.env, user = null, doc = document) {
  const config = bugsmashConfig(env, user);
  if (!config) return () => {};
  let live = true;
  try {
    Promise.resolve(BugSmash.init(config))
      .then(() => { if (live) applyTheme(doc); })
      .catch(() => { /* widget failed to load: nothing to theme */ });
  } catch {
    return () => {};
  }
  return () => {
    live = false;
    try { BugSmash.destroy(); } catch { /* widget already gone */ }
  };
}
