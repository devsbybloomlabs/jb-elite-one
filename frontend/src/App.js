import { Moved, NoAccess, NotFound } from "@/components/layout/RouteNotice";
import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import TransitionRouter from "@/lib/routeTransition";
import AppShell from "@/components/layout/AppShell";
import KpiEntry from "@/pages/kpi/KpiEntry";
import { AuthProvider, useAuth } from "@/lib/auth";
import { landingPath } from "@/lib/landing";
import { ThemeProvider } from "@/lib/theme";
import { Toaster } from "@/components/ui/shadcn/sonner";
import Login from "@/pages/Login";
import MfaSetup from "@/pages/MfaSetup";
import { ForgotPassword, ResetPassword } from "@/pages/PasswordReset";
import TeamsTab from "@/pages/TeamsTab"; // P26D: the Teams personal tab
import Welcome from "@/components/arrival/Welcome";

const Dashboard = lazy(() => import("@/pages/Dashboard"));
const Notifications = lazy(() => import("@/pages/Notifications"));
const Approvals = lazy(() => import("@/pages/Approvals"));
const Ace = lazy(() => import("@/pages/assistant/Ace"));
const AiReviews = lazy(() => import("@/pages/AiReviews"));
const Account = lazy(() => import("@/pages/account/Account"));
const Itinerary = lazy(() => import("@/pages/itinerary/Itinerary"));
const Templates = lazy(() => import("@/pages/home/Templates"));
const DayCheck = lazy(() => import("@/pages/hr/DayCheck"));
const Team = lazy(() => import("@/pages/home/Team"));
const ReportGrid = lazy(() => import("@/pages/home/ReportGrid"));
const Admin = lazy(() => import("@/pages/admin/Admin"));
const Sales = lazy(() => import("@/pages/sales/Sales"));
const Inventory = lazy(() => import("@/pages/inventory/Inventory"));
const Purchasing = lazy(() => import("@/pages/purchasing/Purchasing"));
const Logistics = lazy(() => import("@/pages/logistics/Logistics"));
const Comms = lazy(() => import("@/pages/comms/Comms"));
const Support = lazy(() => import("@/pages/support/Support"));
const Field = lazy(() => import("@/pages/field/Field"));
const Finance = lazy(() => import("@/pages/finance/Finance"));
const Expenses = lazy(() => import("@/pages/expenses/Expenses"));
const Hr = lazy(() => import("@/pages/hr/Hr"));
const Kpi = lazy(() => import("@/pages/kpi/Kpi"));
const Service = lazy(() => import("@/pages/service/Service"));
const Intel = lazy(() => import("@/pages/intel/Intel"));
const Marketing = lazy(() => import("@/pages/marketing/Marketing"));
const Connect = lazy(() => import("@/pages/sales/Connect"));
const Portal = lazy(() => import("@/pages/portal/Portal"));
const Help = lazy(() => import("@/pages/help/Help"));
const HomeFeed = lazy(() => import("@/pages/home/Home"));
const TagPage = lazy(() => import("@/pages/home/TagPage"));
const Today = lazy(() => import("@/pages/today/Today"));
const Studio = lazy(() => import("@/pages/today/Studio"));

const installedApp = () => {
  try { return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true; } catch { return false; }
};

// P21 G: the installed app's cold start (a saved token, the session loading) shows the logo alone, only while loading
function Splash() {
  if (installedApp()) {
    return (
      <div className="board-glow grid min-h-screen place-items-center" role="status" aria-label="Loading">
        <span className="relative grid h-28 w-28 place-items-center">
          <span aria-hidden className="jb-arrival-glow absolute -inset-8 rounded-full" />
          <img src="/jb-logo.png" alt="" className="relative h-20 w-20 rounded-full" />
        </span>
      </div>
    );
  }
  return <div className="board-glow grid min-h-screen place-items-center text-sm text-white/40">Loading…</div>;
}

function Protected() {
  const { status, reload } = useAuth();
  const loc = useLocation();
  if (status === "loading") return <Splash />;
  if (status === "error") {
    return (
      <div className="board-glow grid min-h-screen place-items-center text-sm text-white/60">
        <div className="text-center">
          <p>We couldn't reach the server. Your session is still signed in.</p>
          <button type="button" onClick={reload} className="mt-3 rounded-md bg-[#1F99DD] px-4 py-2 text-white">Try again</button>
        </div>
      </div>
    );
  }
  if (status === "anon") return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (status === "mfa_setup") return <Navigate to="/mfa-setup" replace />;
  return <AppShell />;
}

function AccountingMoved() {
  const { pathname, search } = useLocation();
  return <Navigate to={`${pathname.replace(/^\/accounting/, "/finance")}${search}`} replace />;
}

// My Space became "My work" inside Account (P19A): old /me links keep working.
function MeMoved() {
  const { pathname, search } = useLocation();
  return <Navigate to={`${pathname.replace(/^\/me/, "/account/work")}${search}`} replace />;
}

// P21: each role lands on its own first screen (lib/landing.js); everyone else on Home.
function Home() {
  const { user, can } = useAuth();
  return <Navigate to={landingPath(user?.role_ids, can, user?.first_view)} replace />;
}

// A module opens only when the role may view it and its feature flag is on (/meta/nav lists exactly those).
function Guard({ module, children }) {
  const { can, modules } = useAuth();
  const on = module === "admin" || (modules || []).some((m) => m.key === module);
  return can(module) && on ? children : <NoAccess module={module} />;
}

export default function App() {
  return (
    <ThemeProvider>
    <AuthProvider>
      <TransitionRouter>{/* BrowserRouter plus route transitions (P21 H2) */}
        <Suspense fallback={<Splash />}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/mfa-setup" element={<MfaSetup />} />
            <Route path="/forgot-password" element={<ForgotPassword />} />{/* P24 (FLOW-7) */}
            <Route path="/reset-password" element={<ResetPassword />} />
            <Route path="/teams-tab" element={<TeamsTab />} />{/* P26D */}
            {/* CSX-01 customer portal: its own shell, sign-in and token (P8a) */}
            <Route path="/portal/*" element={<Portal />} />
            <Route element={<Protected />}>
              <Route index element={<Home />} />
              <Route path="home" element={<HomeFeed />} />
              <Route path="today" element={<Today />} />
              <Route path="today/studio" element={<Studio />} />
              <Route path="tags/:slug" element={<TagPage />} />
              <Route path="itinerary" element={<Itinerary />} />
              <Route path="templates" element={<Templates />} />
              <Route path="day-check" element={<Navigate to="/team/day-check" replace />} />{/* P27 (FLOW3-R4): Day check is a Team tab */}
              <Route path="team/day-check" element={<DayCheck />} />
              <Route path="team" element={<Team />} />
              <Route path="team/:view" element={<Team />} />
              <Route path="templates/grid" element={<ReportGrid />} />
              <Route path="dashboard" element={<Guard module="dashboard"><Dashboard /></Guard>} />
              <Route path="sales/*" element={<Guard module="sales"><Sales /></Guard>} />
              <Route path="inventory/*" element={<Guard module="inventory"><Inventory /></Guard>} />
              <Route path="purchasing/*" element={<Guard module="purchasing"><Purchasing /></Guard>} />
              <Route path="logistics/*" element={<Guard module="logistics"><Logistics /></Guard>} />
              <Route path="comms/*" element={<Guard module="comms"><Comms /></Guard>} />
              <Route path="support/*" element={<Guard module="support"><Support /></Guard>} />
              <Route path="field/*" element={<Guard module="field"><Field /></Guard>} />
              <Route path="finance/*" element={<Guard module="finance"><Finance /></Guard>} />
              {/* P12 first shipped Manager-style accounting at /accounting; it now lives inside Finance */}
              <Route path="accounting/*" element={<AccountingMoved />} />
              <Route path="expenses/*" element={<Guard module="expenses"><Expenses /></Guard>} />
              <Route path="hr/*" element={<Guard module="hr"><Hr /></Guard>} />
              <Route path="me/*" element={<MeMoved />} />
              <Route path="kpi/*" element={<KpiEntry><Kpi /></KpiEntry>} />
              <Route path="service/*" element={<Guard module="service"><Service /></Guard>} />
              <Route path="intel/*" element={<Guard module="intel"><Intel /></Guard>} />
              <Route path="marketing/*" element={<Guard module="marketing"><Marketing /></Guard>} />
              {/* BloomConnect: its own page in the Sales group (Deal Room or Spotlight access) */}
              <Route path="connect/:section?/:id?" element={<Connect />} />
              <Route path="notifications" element={<Notifications />} />
              <Route path="approvals/:id?" element={<Approvals />} />
              <Route path="assistant" element={<Guard module="ai"><Ace /></Guard>} />
              {/* nothing lives below /assistant: a stale saved "/assistant/s" (old sidebar bug) opens JB AI */}
              <Route path="assistant/*" element={<Moved to="/assistant" />} />
              <Route path="ai/reviews/:id?" element={<Guard module="ai"><AiReviews /></Guard>} />
              <Route path="account/*" element={<Account />} />
              <Route path="help/*" element={<Help />} />
              <Route path="admin/*" element={<Guard module="admin"><Admin /></Guard>} />
              <Route path="*" element={<NotFound />} />
            </Route>
          </Routes>
        </Suspense>
        <Welcome />{/* P21 G: after each sign-in, over everything */}
        <Toaster position="bottom-right" />
      </TransitionRouter>
    </AuthProvider>
    </ThemeProvider>
  );
}
