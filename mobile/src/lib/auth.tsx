// Session: sign-in (with the MFA step), the signed-in user and what they may do (`can`), sign-out.
//
// The offline queue (lib/outbox.ts) is never lost to a session problem:
//  - A 401 (expired session) pauses sending and sends the user to sign in again ("Sign in again to send N saved
//    changes"). The same user signing in carries on where the queue stopped.
//  - A different person cannot sign in on this phone while the previous user's changes are unsent, unless they discard
//    them on purpose (`confirmSwitch`).
//  - An explicit sign-out with unsent changes asks first (`signOut({ discard: true })` to go ahead).
// Cached screens are kept per user and removed on sign-out (lib/cache.ts).
import { createContext, ReactNode, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { ApiError, get, NetworkError, request, setToken, setUnauthorizedHandler } from "./api";
import { clearCache, setCacheUser } from "./cache";
import { outbox } from "./outbox";
import { allows } from "./rbac";
import { secure } from "./secure";
import { storage } from "./storage";

const TOKEN_KEY = "jb_mobile_token";
const SESSION_KEY = "jb_session_v1"; // who was signed in last, so an offline start and an expired session know the user

export type User = { id: string; name: string; email: string; role_ids: string[]; company_ids: string[] };
type Nav = { modules: { key: string; label: string }[]; permissions: Record<string, string[]> };
type Saved = { user: User; nav: Nav };

/** Someone else's unsent changes are on this phone. */
export type Conflict = { count: number; name: string };
type SignInResult = { ok: true } | { mfa: string } | { error: string } | { conflict: Conflict };
type SignOutResult = { ok: true } | { unsent: number };
/** The session ended by itself (not a sign-out): who it was, and how many changes wait for them. */
export type Expired = { name: string; email: string; unsent: number };

type Ctx = {
  ready: boolean;
  user: User | null;
  expired: Expired | null;
  can: (module: string, action?: string) => boolean;
  signIn: (email: string, password: string) => Promise<SignInResult>;
  verifyMfa: (mfaToken: string, code: string) => Promise<SignInResult>;
  demoSignIn: (userId: string) => Promise<SignInResult>;
  /** Discard the other user's unsent changes and finish the sign-in that reported a conflict. */
  confirmSwitch: () => Promise<SignInResult>;
  cancelSwitch: () => void;
  signOut: (opts?: { discard?: boolean }) => Promise<SignOutResult>;
  onSignOut: (fn: () => Promise<void> | void) => () => void;
};

const AuthContext = createContext<Ctx | null>(null);
const signOutHooks = new Set<() => Promise<void> | void>();

const toUser = (u: any): User => ({ id: u.id || u._id, name: u.name, email: u.email, role_ids: u.role_ids || [],
  company_ids: u.company_ids || [] });

async function readSaved(): Promise<Saved | null> {
  try {
    const raw = await storage.get(SESSION_KEY);
    return raw ? (JSON.parse(raw) as Saved) : null;
  } catch {
    return null;
  }
}

/** Reads the user and their menu with the token that is set now. */
async function fetchSession(): Promise<Saved> {
  const me = await get<{ user: any }>("/auth/me");
  const nav = await get<Nav>("/meta/nav");
  return { user: toUser(me.user), nav };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [ready, setReady] = useState(false);
  const [user, setUser] = useState<User | null>(null);
  const [nav, setNav] = useState<Nav | null>(null);
  const [expired, setExpired] = useState<Expired | null>(null);
  const pendingSwitch = useRef<{ token: string; session: Saved } | null>(null);

  /** The session is valid: remember it, bind the queue and the caches to this user. */
  const commit = useCallback(async (token: string, s: Saved) => {
    const prev = await readSaved();
    if (prev && prev.user.id !== s.user.id) await clearCache(); // another person on this phone
    setToken(token);
    await secure.set(TOKEN_KEY, token);
    await storage.set(SESSION_KEY, JSON.stringify(s));
    setCacheUser(s.user.id);
    setNav(s.nav);
    setUser(s.user);
    setExpired(null);
    await outbox.bind(s.user.id);
  }, []);

  /** 401: the token is no longer accepted. Keep every queued change; ask the same user to sign in again. */
  const expire = useCallback(async () => {
    outbox.pause();
    setToken(null);
    await secure.remove(TOKEN_KEY);
    setCacheUser(null);
    const saved = await readSaved();
    setExpired({ name: saved?.user.name ?? "", email: saved?.user.email ?? "", unsent: await outbox.unsentCount() });
    setUser(null);
    setNav(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => { void expire(); });
    const unsub = outbox.subscribe((items) => setExpired((e) => (e ? { ...e, unsent: items.length } : e)));
    (async () => {
      const t = await secure.get(TOKEN_KEY);
      const saved = await readSaved();
      if (t) {
        setToken(t);
        try {
          await commit(t, await fetchSession());
        } catch (e) {
          if (e instanceof ApiError && e.status === 401) await expire();
          else if (e instanceof NetworkError && saved) {
            // offline at start: carry on as the last user with cached screens and a paused-until-online queue
            setCacheUser(saved.user.id);
            setNav(saved.nav);
            setUser(saved.user);
            await outbox.bind(saved.user.id);
          }
        }
      } else if (saved && (await outbox.unsentCount()) > 0) {
        await expire(); // e.g. the browser tab was closed: the queue waits for the same user
      }
      setReady(true);
    })();
    return () => { setUnauthorizedHandler(null); unsub(); };
  }, [commit, expire]);

  const accept = useCallback(async (data: any): Promise<SignInResult> => {
    if (data?.mfa_required) return { mfa: data.mfa_token };
    if (!data?.access_token) return { error: "Sign-in failed" };
    setToken(data.access_token);
    let s: Saved;
    try {
      s = await fetchSession();
    } catch (e) {
      setToken(null);
      throw e;
    }
    const others = await outbox.othersCount(s.user.id);
    if (others > 0) {
      setToken(null); // not signed in until the other user's changes are dealt with
      pendingSwitch.current = { token: data.access_token, session: s };
      const prev = await readSaved();
      return { conflict: { count: others, name: prev && prev.user.id !== s.user.id ? prev.user.name : "another user" } };
    }
    await commit(data.access_token, s);
    return { ok: true };
  }, [commit]);

  const attempt = useCallback(async (fn: () => Promise<any>): Promise<SignInResult> => {
    try { return await accept(await fn()); } catch (e) {
      if (e instanceof NetworkError) return { error: "No connection. Connect to the internet to sign in." };
      return { error: e instanceof Error ? e.message : "Sign-in failed" };
    }
  }, [accept]);

  /** Local clean-up of the previous user: their queue, cached screens, phone features (push, location). */
  const forget = useCallback(async () => {
    for (const fn of signOutHooks) { try { await fn(); } catch { /* keep signing out */ } }
    await outbox.clear();
    outbox.unbind();
    await clearCache();
    setCacheUser(null);
    await storage.remove(SESSION_KEY);
  }, []);

  const confirmSwitch = useCallback(async (): Promise<SignInResult> => {
    const p = pendingSwitch.current;
    if (!p) return { error: "Sign in again" };
    pendingSwitch.current = null;
    await forget();
    await commit(p.token, p.session);
    return { ok: true };
  }, [forget, commit]);

  const signOut = useCallback(async (opts?: { discard?: boolean }): Promise<SignOutResult> => {
    const unsent = await outbox.unsentCount();
    if (unsent > 0 && !opts?.discard) return { unsent };
    await forget(); // hooks run while the token still works (push unregister)
    // end the session on the server too, so a copied token stops working; offline it simply expires
    try { await request("/auth/logout", { method: "POST", timeoutMs: 5000 }); } catch { /* signed out locally anyway */ }
    setToken(null);
    await secure.remove(TOKEN_KEY);
    setUser(null);
    setNav(null);
    setExpired(null);
    return { ok: true };
  }, [forget]);

  const value = useMemo<Ctx>(() => ({
    ready,
    user,
    expired,
    can: (module, action = "view") => allows(nav?.permissions, module, action),
    signIn: (email, password) => attempt(async () => (await request("/auth/login", { json: { email, password } })).data),
    verifyMfa: (mfa_token, code) => attempt(async () => (await request("/auth/mfa/verify", { json: { mfa_token, code } })).data),
    demoSignIn: (user_id) => attempt(async () => (await request("/auth/demo-login", { json: { user_id } })).data),
    confirmSwitch,
    cancelSwitch: () => { pendingSwitch.current = null; },
    signOut,
    onSignOut: (fn) => { signOutHooks.add(fn); return () => { signOutHooks.delete(fn); }; },
  }), [ready, user, expired, nav, attempt, confirmSwitch, signOut]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): Ctx {
  const c = useContext(AuthContext);
  if (!c) throw new Error("useAuth outside AuthProvider");
  return c;
}
