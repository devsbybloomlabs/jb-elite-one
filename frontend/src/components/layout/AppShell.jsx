import { useCallback, useEffect, useMemo, useState } from "react";
import { usePresenceHeartbeat } from "@/lib/presence";
import ClockButton from "@/components/attendance/ClockButton";
import { ClockProvider } from "@/lib/clock";
import OfflineBar from "@/components/layout/OfflineBar";
import { TourProvider } from "@/lib/tour";
import { useTheme } from "@/lib/theme";
import { Link, Outlet, useLocation } from "react-router-dom";
import { KeyRound, Search } from "lucide-react";
import ConnectModal from "@/components/connect/ConnectModal";
import Breadcrumb from "@/components/layout/Breadcrumb";
import AceLauncher from "@/components/layout/AceLauncher";
import CommandPalette, { openSearch } from "@/components/layout/CommandPalette";
import { MeHost, MeButton } from "@/components/layout/MeSheet";
import TopBar from "@/components/layout/TopBar";
import NotificationBell from "@/components/layout/NotificationBell";
import BottomBar from "@/components/layout/BottomBar";
import InstallCard from "@/components/layout/InstallCard";
import Sidebar, { useSidebarState } from "@/components/layout/Sidebar";
import { buildSections, isModuleActive } from "@/components/layout/nav";
import { brandName } from "@/lib/brand";
import { useAuth } from "@/lib/auth";
import { loadRuntimeConfig } from "@/lib/runtimeConfig";
import { useRouteEnter } from "@/lib/motion";
import { useKeepFieldsInView } from "@/lib/keepInView";
import { bugsmashEnabled, startBugSmash } from "@/lib/bugsmash";
import ReportBugDialog from "@/components/layout/ReportBugDialog";
import AppBackground from "@/components/layout/AppBackground";
import OnboardingHost from "@/components/onboarding/OnboardingHost";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";
import { StepUpHost } from "@/lib/stepup";

export default function AppShell() {
  return <ClockProvider><TourProvider><Shell /></TourProvider></ClockProvider>;
}

function Shell() {
  usePresenceHeartbeat(true);
  useKeepFieldsInView();  // P21 H2: bars never cover the field being typed in (PLAT-10, SALES-21)
  useEffect(() => { loadRuntimeConfig(); }, []);
  const { adopt } = useTheme();
  const { user, modules } = useAuth();
  const [drawer, setDrawer] = useState(false);
  const { pathname, hash } = useLocation();
  const sections = useMemo(() => buildSections(modules), [modules]);
  const navState = useSidebarState(sections, pathname, modules);
  const { collapsed, setCollapsed } = navState;

  // Keyboard: "[" toggles the sidebar (ignored while typing). Cmd/Ctrl+K and Cmd/Ctrl+J belong to Search and JB AI.
  useEffect(() => {
    const onKey = (e) => {
      const t = e.target;
      const typing = t?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t?.tagName || "");
      if (e.key === "[" && !e.metaKey && !e.ctrlKey && !e.altKey && !typing && window.matchMedia("(min-width: 1024px)").matches) setCollapsed(!collapsed);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [collapsed, setCollapsed]);

  // Content enters when the module changes (first path segment), never on sub-tab switches.
  const contentRef = useRouteEnter(pathname.split("/")[1] || "");

  // Connect modal state lives in the URL hash (#connect=/contacts) so it survives refresh.
  const readHash = () => window.location.hash.match(/^#connect=(\/[a-z]*)/)?.[1] ?? null;
  const [connectPath, setConnectPath] = useState(readHash);
  const openConnect = useCallback((p) => { window.location.hash = `connect=${p}`; }, []);
  // Memoised so sidebar toggles, the palette and the badge polling re-render the shell without re-rendering the page
  // (Outlet reads the route from context itself, so navigation still updates it).
  const outletCtx = useMemo(() => ({ openConnect }), [openConnect]);
  const outlet = useMemo(() => <Outlet context={outletCtx} />, [outletCtx]);

  const closeConnect = useCallback(() => {
    window.history.pushState(null, "", window.location.pathname + window.location.search);
    setConnectPath(null);
  }, []);
  useEffect(() => { setConnectPath(readHash()); }, [hash]);  // search results navigate to /sales#connect=...
  useEffect(() => {
    const onHash = () => setConnectPath(readHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // BugSmash review widget (staff only; no-op unless enabled). Its floating button is hidden; the
  // sidebar's "Report a bug" opens a short form that can send the report or start pinning on the page.
  // The signed-in user is passed so the widget never asks for a name.
  // the browser tab names the part of the app (brand name first)
  useEffect(() => {
    const key = (modules || []).find((m) => isModuleActive(m.key, pathname))?.key || { account: "me", help: "help", home: "home" }[pathname.split("/")[1]];
    document.title = key ? `${brandName(key)} | JB Elite One` : "JB Elite One";
  }, [modules, pathname]);
  useEffect(() => { adopt(user?.prefs?.theme); }, [adopt, user?.prefs?.theme]);  // a saved choice from another device
  useEffect(() => startBugSmash(process.env, user && { name: user.name, email: user.email }), [user?.name, user?.email]); // eslint-disable-line react-hooks/exhaustive-deps
  const [reportOpen, setReportOpen] = useState(false);
  const reportBug = useMemo(() => (bugsmashEnabled() ? () => { setDrawer(false); setReportOpen(true); } : null), []);

  return (
    <div className="board-glow relative isolate flex min-h-screen overflow-x-clip">
      <AppBackground />{/* P21 H1: admin background (Dot grid / Ghost fibers), behind every staff page */}
      {/* One in-flow sidebar whose width is a CSS transition (compositor-friendly easing, no JS per frame). Its contents have fixed
          widths (see Sidebar), so only the page beside it relayouts while it animates. */}
      <aside data-tour="sidebar" className={`sticky top-0 z-40 hidden h-screen shrink-0 p-3 transition-[width] duration-300 ease-out motion-reduce:transition-none lg:block ${navState.collapsed ? "w-[100px]" : "w-[292px]"}`}>
        <div className="glass h-full overflow-hidden rounded-[28px] p-3">{/* P21 H1: glass (frosted; Light and Off solid) */}
          <Sidebar modules={modules} state={navState} />
        </div>
      </aside>

      <Sheet open={drawer} onOpenChange={setDrawer}>
        <SheetContent side="left" className="glass flex w-72 flex-col border-white/[0.06] p-4 text-white">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SheetDescription className="sr-only">Modules you can open</SheetDescription>
          <Sidebar mobile modules={modules} state={navState} onNavigate={() => setDrawer(false)} />
        </SheetContent>
      </Sheet>

      <main className="min-w-0 flex-1 overflow-x-clip p-4 pb-[calc(1rem+var(--bottom-bar-h))] sm:p-6 sm:pb-[calc(1.5rem+var(--bottom-bar-h))]">
        <TopBar onMenu={() => setDrawer(true)} />
        <header className="surface-raised mb-5 hidden items-center gap-3 rounded-2xl lg:flex light:px-3 light:py-2">
          <div className="flex min-w-0 flex-1 items-center"><Breadcrumb /></div>
          <button type="button" onClick={() => openSearch()} data-tour="search" aria-label="Open command palette" aria-keyshortcuts="Control+K Meta+K"
                  className="flex items-center gap-2 rounded-full border border-white/10 px-3 py-1.5 text-xs text-white/55 transition hover:bg-white/10 hover:text-white">
            <Search size={14} />
            <span>Search</span>
            <kbd className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-semibold text-white/60">{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          <span data-tour="clock" className="contents"><ClockButton /></span>
          <span data-tour="ace" className="contents"><AceLauncher /></span>
          <span data-tour="notifications" className="contents"><NotificationBell /></span>
          <MeButton />
        </header>
        {pathname === "/home" && <InstallCard />}
        {user?.must_change_password && (
          <Link to="/account/settings" data-testid="temp-password-bar"
                className="mx-4 mb-3 flex items-center gap-2 rounded-2xl bg-amber-400/15 px-4 py-3 text-sm text-amber-200 transition hover:bg-amber-400/20 lg:mx-0">
            <KeyRound size={16} aria-hidden className="shrink-0" />
            <span className="flex-1">You're signed in with a temporary password. Change it now; it stops working 3 days after it was issued.</span>
            <span className="font-semibold">Change password</span>
          </Link>
        )}
        <OfflineBar />
        <div ref={contentRef} data-route-content>{outlet}</div>
      </main>
      <BottomBar lastPaths={navState.lastPaths} />
      <CommandPalette lastPaths={navState.lastPaths} />
      <MeHost onReportBug={reportBug} />
      <OnboardingHost />{/* P21 G: first-login onboarding, and its replay */}
      <StepUpHost />{/* P22: "Confirm it's you" (passkey or password) before a clock or adding a passkey */}
      {connectPath && <ConnectModal path={connectPath} onClose={closeConnect} />}
      {reportBug && <ReportBugDialog open={reportOpen} onOpenChange={setReportOpen} user={user} />}
    </div>
  );
}
