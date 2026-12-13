/**
 * Light and dark mode (P11.1). The choice is System, Light or Dark, kept per person in localStorage and on the
 * server (users.prefs.theme) so it follows them across devices. index.html applies it before the first paint.
 * Colours come from CSS variables in index.css: Tailwind's `white` means "foreground" and `ink-*` are surfaces,
 * so `text-white/60` and `bg-ink-800` work in both themes.
 */
import { createContext, createElement, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken } from "@/lib/api";

const KEY = "jb_theme";
const media = () => window.matchMedia?.("(prefers-color-scheme: light)");

export const readPref = () => {
  try { return localStorage.getItem(KEY) || "dark"; } catch { return "dark"; }
};
const resolve = (pref) => (pref === "system" ? (media()?.matches ? "light" : "dark") : pref);

function apply(resolved) {
  const el = document.documentElement;
  el.classList.toggle("light", resolved === "light");
  el.classList.toggle("dark", resolved !== "light");
  el.style.colorScheme = resolved;
  requestAnimationFrame(syncThemeColor);
}

const rgbOf = (s) => (String(s).match(/[\d.]+/g) || []).slice(0, 3).map(Number);
const hex = (rgb) => `#${rgb.map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0")).join("")}`;

/**
 * The browser and installed-app chrome (status bar, Android task bar) takes the glass top bar's resting colour (P21 H1,
 * fixes PLAT-21): the glass tint over the page at its opacity floor, or the solid tint at Motion and effects Off.
 */
export function syncThemeColor() {
  const meta = document.querySelector('meta[name="theme-color"]');
  if (!meta) return;
  const root = getComputedStyle(document.documentElement);
  const page = rgbOf(getComputedStyle(document.body).backgroundColor);
  const tint = rgbOf(root.getPropertyValue("--glass-tint"));
  const off = document.documentElement.dataset.effects === "off";
  const alpha = off ? 1 : parseFloat(root.getPropertyValue("--glass-alpha")) || 1;
  if (tint.length !== 3 || page.length !== 3) return;
  meta.setAttribute("content", hex(tint.map((t, i) => t * alpha + page[i] * (1 - alpha))));
}
if (typeof window !== "undefined" && typeof MutationObserver === "function") {
  new MutationObserver(() => requestAnimationFrame(syncThemeColor)).observe(document.documentElement, { attributes: true, attributeFilter: ["data-effects"] });
}

const Ctx = createContext({ pref: "dark", theme: "dark", setPref: () => {} });

export function ThemeProvider({ children }) {
  const [pref, setPrefState] = useState(readPref);
  const [theme, setTheme] = useState(() => resolve(readPref()));

  useEffect(() => {
    const r = resolve(pref);
    setTheme(r);
    apply(r);
    if (pref !== "system") return undefined;
    const m = media();
    const on = () => { const x = resolve("system"); setTheme(x); apply(x); };
    m?.addEventListener?.("change", on);
    return () => m?.removeEventListener?.("change", on);
  }, [pref]);

  const setPref = useCallback((p) => {
    try { localStorage.setItem(KEY, p); } catch { /* private mode */ }
    setPrefState(p);
    if (getToken()) api.patch("/auth/me/prefs", { theme: p }).catch(() => {});
  }, []);

  /** Take the saved server choice after sign-in, when this browser has none of its own. */
  const adopt = useCallback((serverPref) => {
    if (!serverPref) return;
    let local = null;
    try { local = localStorage.getItem(KEY); } catch { /* ignore */ }
    if (!local) { try { localStorage.setItem(KEY, serverPref); } catch { /* ignore */ } setPrefState(serverPref); }
  }, []);

  const value = useMemo(() => ({ pref, theme, setPref, adopt }), [pref, theme, setPref, adopt]);
  return createElement(Ctx.Provider, { value }, children);
}

export const useTheme = () => useContext(Ctx);

/** Colours for charts, which draw with SVG attributes that cannot read CSS variables. */
export function useChartColors() {
  const { theme } = useTheme();
  return useMemo(() => (theme === "light"
    ? { axis: "rgba(11,12,14,0.55)", grid: "rgba(11,12,14,0.08)", cursor: "rgba(11,12,14,0.06)", ring: "#ffffff",
        tipBg: "#ffffff", tipBorder: "rgba(11,12,14,0.12)", tipText: "#0b0c0e", muted: "rgba(11,12,14,0.25)",
        accent: "#1F99DD", warn: "#B8741A", danger: "#dc2626", good: "#16a34a" }
    : { axis: "rgba(255,255,255,0.45)", grid: "rgba(255,255,255,0.06)", cursor: "rgba(255,255,255,0.04)", ring: "#131416",
        tipBg: "#111214", tipBorder: "rgba(255,255,255,0.1)", tipText: "#ffffff", muted: "rgba(255,255,255,0.28)",
        accent: "#1F99DD", warn: "#D18A2A", danger: "#f87171", good: "#16a34a" }), [theme]);
}
