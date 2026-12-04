// Session: sign-in (with the MFA step), the signed-in user and what they may do (`can`), sign-out.
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, get, request, setToken, setUnauthorizedHandler } from "./api";
import { outbox } from "./outbox";
import { secure } from "./secure";

const TOKEN_KEY = "jb_mobile_token";

export type User = { id: string; name: string; email: string; role_ids: string[]; company_ids: string[] };
type Nav = { modules: { key: string; label: string }[]; permissions: Record<string, string[]> };

type SignInResult = { ok: true } | { mfa: string } | { error: string };

type Ctx = {
  ready: boolean;
  user: User | null;
  can: (module: string, action?: string) => boolean;
  signIn: (email: string, password: string) => Promise<SignInResult>;
  verifyMfa: (mfaToken: string, code: string) => Promise<SignInResult>;
  demoSignIn: (userId: string) => Promise<SignInResult>;
  signOut: () => Promise<void>;
  onSignOut: (fn: () => Promise<void> | void) => () => void;
};

const AuthContext = createContext<Ctx | null>(null);
const signOutHooks = new Set<() => Promise<void> | void>();

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [nav, setNav] = useState<Nav | null>(null);

  const load = useCallback(async () => {
    const me = await get<{ user: any }>("/auth/me");
    const n = await get<Nav>("/meta/nav");
    const u = me.user;
    setUser({ id: u.id || u._id, name: u.name, email: u.email, role_ids: u.role_ids || [], company_ids: u.company_ids || [] });
    setNav(n);
  }, []);

  const clear = useCallback(async () => {
    for (const fn of signOutHooks) { try { await fn(); } catch { /* keep signing out */ } }
    setToken(null);
    await secure.remove(TOKEN_KEY);
    await outbox.clear();
    setUser(null);
    setNav(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => { void clear(); });
    (async () => {
      const t = await secure.get(TOKEN_KEY);
      if (t) {
        setToken(t);
        try { await load(); } catch (e) {
          // offline at start: keep the token and let cached screens work; a 401 signs out
          if (e instanceof ApiError && e.status === 401) await clear();
        }
      }
      setReady(true);
    })();
    return () => setUnauthorizedHandler(null);
  }, [load, clear]);

  const accept = useCallback(async (data: any): Promise<SignInResult> => {
    if (data?.mfa_required) return { mfa: data.mfa_token };
    if (!data?.access_token) return { error: "Sign-in failed" };
    setToken(data.access_token);
    await secure.set(TOKEN_KEY, data.access_token);
    await load();
    return { ok: true };
  }, [load]);

  const attempt = useCallback(async (fn: () => Promise<any>): Promise<SignInResult> => {
    try { return await accept(await fn()); } catch (e) {
      return { error: e instanceof Error ? e.message : "Sign-in failed" };
    }
  }, [accept]);

  const value = useMemo<Ctx>(() => ({
    ready,
    user,
    can: (module, action = "view") => {
      const acts = nav?.permissions?.[module] || [];
      return acts.includes("*") || acts.includes(action);
    },
    signIn: (email, password) => attempt(async () => (await request("/auth/login", { json: { email, password } })).data),
    verifyMfa: (mfa_token, code) => attempt(async () => (await request("/auth/mfa/verify", { json: { mfa_token, code } })).data),
    demoSignIn: (user_id) => attempt(async () => (await request("/auth/demo-login", { json: { user_id } })).data),
    signOut: clear,
    onSignOut: (fn) => { signOutHooks.add(fn); return () => { signOutHooks.delete(fn); }; },
  }), [ready, user, nav, attempt, clear]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Ctx {
  const c = useContext(AuthContext);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
