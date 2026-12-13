import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, refreshMediaToken, setToken } from "@/lib/api";
import { adoptFeedback } from "@/lib/haptics";
import { adoptEffectsPrefs } from "@/lib/effects";
import { setTimeZone } from "@/lib/format";
import { forgetUser } from "@/lib/offline";
import { unsubscribePush } from "@/lib/webpush";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: getToken() ? "loading" : "anon" });

  const load = useCallback(async () => {
    if (!getToken()) return setState({ status: "anon" });
    try {
      const me = (await api.get("/auth/me")).data;
      if (me.mfa_setup_required) return setState({ status: "mfa_setup", user: me.user, modules: [], permissions: {} });
      setTimeZone(me.timezone);  // P24: times on every screen in the company's zone
      adoptFeedback(me.user?.prefs?.feedback);  // P18A: sounds and haptics follow the person across devices
      // P21 H1: Motion and effects, Menu and Background follow the person too (background only where the rule offers it)
      adoptEffectsPrefs(me.user?.prefs, { backgrounds: !!me.appearance?.backgrounds });
      const [{ data: nav }] = await Promise.all([api.get("/meta/nav"), refreshMediaToken().catch(() => null)]);
      setState({ status: "ready", user: me.user, appearance: me.appearance || {}, timezone: me.timezone, modules: nav.modules, permissions: nav.permissions });
    } catch (e) {
      const code = e.response?.status;
      if (code === 403 && e.response?.data?.detail === "mfa_setup_required") {
        try {
          const me = (await api.get("/auth/me")).data;
          return setState({ status: "mfa_setup", user: me.user, modules: [], permissions: {} });
        } catch {
          return setState({ status: "error" });
        }
      }
      // only an auth failure ends the session; a server error or a dropped connection keeps the token
      if (code === 401 || code === 403) {
        setToken(null);
        return setState({ status: "anon" });
      }
      setState({ status: "error" });
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  // P24: photos, downloads and the live stream use a 30-minute media token; renew it while signed in
  useEffect(() => {
    if (state.status !== "ready") return undefined;
    const t = setInterval(() => { refreshMediaToken().catch(() => {}); }, 20 * 60 * 1000);
    return () => clearInterval(t);
  }, [state.status]);

  const startSession = useCallback(async (token) => { setToken(token); await load(); }, [load]);
  const logout = useCallback(async ({ server = true } = {}) => {
    const uid = state.user?.id;
    // the server ends this device's session, so a copied token stops working; offline it simply expires
    // the browser keeps its push subscription across sign-outs: drop it (and the server row) first, or the next person on a shared device gets this person's pushes
    if (server) { try { await Promise.race([unsubscribePush(), new Promise((r) => setTimeout(r, 3000))]); } catch { /* best effort */ } }
    if (server) { try { await api.post("/auth/logout", null, { timeout: 5000 }); } catch { /* signed out locally anyway */ } }
    if (uid) await forgetUser(uid);
    setToken(null);
    setState({ status: "anon" });
  }, [state.user?.id]);

  // P21 G: keep the signed-in person's prefs in step after a PATCH /auth/me/prefs, without a full reload
  const mergePrefs = useCallback((p) => setState((s) => (s.user ? { ...s, user: { ...s.user, prefs: { ...(s.user.prefs || {}), ...p } } } : s)), []);

  const can = useCallback((module, action = "view") => {
    const p = state.permissions || {};
    const has = (k) => (p[k] || []).includes("*") || (p[k] || []).includes(action);
    return has(module) || has("*");
  }, [state.permissions]);

  const value = useMemo(() => ({ ...state, startSession, logout, reload: load, can, mergePrefs }), [state, startSession, logout, load, can, mergePrefs]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
