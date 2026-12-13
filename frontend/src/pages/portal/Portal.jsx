// CSX-01 customer portal: its own shell, session (jb_portal_token) and routes, outside the staff app.
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { lazy, Suspense, useCallback, useEffect, useMemo, useState } from "react";
import { Link, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { LogOut } from "lucide-react";
import { getPortalToken, portalApi, setPortalToken } from "@/lib/api";
import { PortalCtx, PortalNotFound, usePortal } from "@/pages/portal/ui";
import { PortalForgot, PortalLogin, PortalPassword, RequestAccess, SetPassword } from "@/pages/portal/AuthPages";
import { SkeletonRows } from "@/components/ui/Skeleton";

const Orders = lazy(() => import("@/pages/portal/Orders"));
const Pricing = lazy(() => import("@/pages/portal/Pricing"));
const Machines = lazy(() => import("@/pages/portal/Machines"));
const Tickets = lazy(() => import("@/pages/portal/Tickets"));
const Users = lazy(() => import("@/pages/portal/Users"));

export const SECTION_NAV = [
  { key: "orders", to: "/portal/orders", label: "Orders" },
  { key: "pricing", to: "/portal/quotes", label: "Quotes & RFQs" },
  { key: "machines", to: "/portal/machines", label: "Machines" },
  { key: "tickets", to: "/portal/tickets", label: "Tickets" },
  { key: "users", to: "/portal/users", label: "Users" },
];

function Loading() {
  return <div className="mx-auto w-full max-w-md py-10"><SkeletonRows rows={5} /></div>;
}

export function Brand({ sub }) {
  return (
    <div className="flex min-w-0 items-center gap-3">
      <img src="/jb-logo.png" alt="" className="h-9 w-9 shrink-0 rounded-full" />
      <div className="min-w-0">
        <p className="truncate text-[15px] font-extrabold tracking-wide text-white">JB ELITE <span className="text-jb">PORTAL</span></p>
        {sub && <p className="truncate text-xs text-white/65">{sub}</p>}
      </div>
    </div>
  );
}

function Shell({ children }) {
  const { me, signOut } = usePortal();
  const nav = SECTION_NAV.filter((s) => me.sections.includes(s.key));
  return (
    <div className="min-h-screen bg-ink-900 text-white">
      <header className="sticky top-0 z-20 border-b border-white/10 bg-ink-800/95 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <Brand sub={<>{me.customer.name}<span className="sm:hidden"> · {me.user.name}</span></>} />
          <div className="flex shrink-0 items-center gap-2">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-semibold text-white">{me.user.name}</p>
              <p className="text-xs text-white/65">{me.user.role_label}</p>
            </div>
            <Link to="/portal/password" className="inline-flex rounded-xl px-3 py-2 text-sm font-semibold text-white/80 transition hover:bg-white/10 hover:text-white">Password</Link>
            <button type="button" onClick={signOut} aria-label="Sign out" title="Sign out"
                    className="inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-semibold text-white/80 transition hover:bg-white/10 hover:text-white">
              <LogOut size={16} aria-hidden="true" /> <span className="hidden sm:inline">Sign out</span>
            </button>
          </div>
        </div>
        <TabRow plain aria-label="Portal sections" className="mx-auto max-w-5xl px-3 pb-2">
          {nav.map((s) => (
            <NavLink key={s.key} to={s.to}
              className={({ isActive }) => tabClass(isActive)}>
              {s.label}
            </NavLink>
          ))}
        </TabRow>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">{children}</main>
      <footer className="mx-auto max-w-5xl px-4 pb-8 text-xs text-white/60">
        JB Elite customer portal. For your company's use only. Questions? Contact your JB Elite account manager.
      </footer>
    </div>
  );
}

function Need({ section, children }) {
  const { me } = usePortal();
  if (!me.sections.includes(section)) {
    const name = SECTION_NAV.find((s) => s.key === section)?.label || "This section";
    return (
      <div className="rounded-2xl bg-ink-800 p-6 text-sm text-white/80" role="status">
        <p className="font-semibold text-white">{name} is not available for your role ({me.user.role_label}).</p>
        <p className="mt-1 text-white/65">Ask your company's portal admin if you need it, or go back to <Link to="/portal" className="text-jb-soft hover:underline">your portal</Link>.</p>
      </div>
    );
  }
  return children;
}

function Home() {
  const { me } = usePortal();
  const first = SECTION_NAV.find((s) => me.sections.includes(s.key));
  if (!first) return <p className="text-white/70">Your portal role has no sections yet. Ask your portal admin.</p>;
  return <Navigate to={first.to} replace />;
}

function Offline({ retry }) {
  return (
    <div className="grid min-h-[50vh] place-items-center px-4 text-center" role="alert">
      <div>
        <p className="font-semibold text-white">We couldn't reach the portal.</p>
        <p className="mt-1 text-sm text-white/65">Check your connection and try again. You are still signed in.</p>
        <button type="button" onClick={retry} className="mt-4 rounded-xl bg-jb px-4 py-2 text-sm font-semibold text-white">Try again</button>
      </div>
    </div>
  );
}

function Private() {
  const { me, status, reload } = usePortal();
  const loc = useLocation();
  if (status === "loading") return <Loading />;
  if (status === "error") return <Offline retry={reload} />;
  if (!me) return <Navigate to={`/portal/login?next=${encodeURIComponent(loc.pathname)}`} replace />;
  return (
    <Shell>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route index element={<Home />} />
          <Route path="orders/*" element={<Need section="orders"><Orders /></Need>} />
          <Route path="quotes/*" element={<Need section="pricing"><Pricing /></Need>} />
          <Route path="machines/*" element={<Need section="machines"><Machines /></Need>} />
          <Route path="tickets/*" element={<Need section="tickets"><Tickets /></Need>} />
          <Route path="users" element={<Need section="users"><Users /></Need>} />
          <Route path="password" element={<PortalPassword />} />
          <Route path="*" element={<PortalNotFound />} />
        </Routes>
      </Suspense>
    </Shell>
  );
}

export default function Portal() {
  const [me, setMe] = useState(null);
  const [status, setStatus] = useState(getPortalToken() ? "loading" : "ready");
  const navigate = useNavigate();

  const load = useCallback(async () => {
    if (!getPortalToken()) { setMe(null); setStatus("ready"); return; }
    setStatus((s) => (s === "error" ? "loading" : s));
    try {
      setMe((await portalApi.get("/me")).data);
      setStatus("ready");
    } catch (e) {
      // Only a rejected session signs the customer out; a network or server error keeps the token.
      const code = e?.response?.status;
      if (code === 401 || code === 403) {
        setPortalToken(null);
        setMe(null);
        setStatus("ready");
      } else {
        setStatus("error");
      }
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    const prev = document.title;
    document.title = "JB Elite Customer Portal";
    return () => { document.title = prev; };
  }, []);

  const startSession = useCallback((data) => {
    setPortalToken(data.access_token);
    setMe({ user: data.user, customer: data.customer, sections: data.sections });
    setStatus("ready");
  }, []);
  const signOut = useCallback(() => {
    setPortalToken(null);
    setMe(null);
    navigate("/portal/login", { replace: true });
  }, [navigate]);

  const value = useMemo(() => ({ me, status, startSession, signOut, reload: load }), [me, status, startSession, signOut, load]);
  return (
    <PortalCtx.Provider value={value}>
      <Routes>
        <Route path="login" element={<PortalLogin />} />
        <Route path="request-access" element={<RequestAccess />} />
        <Route path="set-password" element={<SetPassword />} />
        <Route path="forgot" element={<PortalForgot />} />
        <Route path="*" element={<Private />} />
      </Routes>
    </PortalCtx.Provider>
  );
}
