import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken } from "@/lib/api";
import { adoptFeedback } from "@/lib/haptics";
import { adoptEffectsPrefs } from "@/lib/effects";

const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [state, setState] = useState({ status: getToken() ? "loading" : "anon" });

  const load = useCallback(async () => {
    if (!getToken()) return setState({ status: "anon" });
    try {
      const me = (await api.get("/auth/me")).data;
      if (me.mfa_setup_required) return setState({ status: "mfa_setup", user: me.user, modules: [], permissions: {} });
      adoptFeedback(me.user?.prefs?.feedback);  // P18A: sounds and haptics follow the person across devices
      // P21 H1: Motion and effects, Menu and Background follow the person too (background only where the rule offers it)
      adoptEffectsPrefs(me.user?.prefs, { backgrounds: !!me.appearance?.backgrounds });
      const nav = (await api.get("/meta/nav")).data;
      setState({ status: "ready", user: me.user, appearance: me.appearance || {}, modules: nav.modules, permissions: nav.permissions });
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

  const startSession = useCallback(async (token) => { setToken(token); await load(); }, [load]);
  const logout = useCallback(() => { setToken(null); setState({ status: "anon" }); }, []);

  const can = useCallback((module, action = "view") => {
    const p = state.permissions || {};
    const has = (k) => (p[k] || []).includes("*") || (p[k] || []).includes(action);
    return has(module) || has("*");
  }, [state.permissions]);

  const value = useMemo(() => ({ ...state, startSession, logout, reload: load, can }), [state, startSession, logout, load, can]);
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);
