import { useCallback, useEffect, useMemo, useState } from "react";
import { usePresenceHeartbeat } from "@/lib/presence";
import ClockButton from "@/components/attendance/ClockButton";
import { ClockProvider } from "@/lib/clock";
import OfflineBar from "@/components/layout/OfflineBar";
import { TourProvider } from "@/lib/tour";
import { useTheme } from "@/lib/theme";
import { Outlet, useLocation } from "react-router-dom";
import { Menu, Search } from "lucide-react";
import ConnectModal from "@/components/connect/ConnectModal";
import Breadcrumb from "@/components/layout/Breadcrumb";
import AceLauncher from "@/components/layout/AceLauncher";
import CommandPalette, { openSearch } from "@/components/layout/CommandPalette";
import MyDayHost, { openMyDay } from "@/components/attendance/MyDayHost";
import Avatar from "@/components/layout/Avatar";
import NotificationBell from "@/components/layout/NotificationBell";
import { AccountMenu, AccountSheet } from "@/components/layout/AccountMenu";
import BottomBar from "@/components/layout/BottomBar";
import InstallCard from "@/components/layout/InstallCard";
import Sidebar, { useSidebarState } from "@/components/layout/Sidebar";
import { buildSections, isModuleActive } from "@/components/layout/nav";
import { brandName } from "@/lib/brand";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { loadRuntimeConfig } from "@/lib/runtimeConfig";
import { useRouteEnter } from "@/lib/motion";
import { bugsmashEnabled, startBugSmash } from "@/lib/bugsmash";
import ReportBugDialog from "@/components/layout/ReportBugDialog";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";

export default function AppShell() {
  return <ClockProvider><TourProvider><Shell /></TourProvider></ClockProvider>;
}

function Shell() {
  usePresenceHeartbeat(true);
  useEffect(() => { loadRuntimeConfig(); }, []);
  const { adopt } = useTheme();
  const { user, modules, can } = useAuth();
  const [drawer, setDrawer] = useState(false);
  const { pathname } = useLocation();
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
    const key = (modules || []).find((m) => isModuleActive(m.key, pathname))?.key || { me: "me", help: "help", home: "home" }[pathname.split("/")[1]];
    document.title = key ? `${brandName(key)} | JB Elite One` : "JB Elite One";
  }, [modules, pathname]);
  useEffect(() => { adopt(user?.prefs?.theme); }, [adopt, user?.prefs?.theme]);  // a saved choice from another device
  useEffect(() => startBugSmash(process.env, user && { name: user.name, email: user.email }), [user?.name, user?.email]); // eslint-disable-line react-hooks/exhaustive-deps
  const [reportOpen, setReportOpen] = useState(false);
  const reportBug = useMemo(() => (bugsmashEnabled() ? () => { setDrawer(false); setReportOpen(true); } : null), []);

  const showConnect = can("marketing") || can("sales");
  // PLT-11: the powered-by line comes from the branding rule (super admin can change it)
  const [poweredBy, setPoweredBy] = useState("Powered by Bloom DevLabs");
  useEffect(() => {
    api.get("/meta/branding").then((r) => r.data?.powered_by && setPoweredBy(r.data.powered_by)).catch(() => {});
  }, []);

  return (
    <div className="board-glow flex min-h-screen overflow-x-clip">
      {/* One in-flow sidebar whose width is a CSS transition (compositor-friendly easing, no JS per frame). Its contents have fixed
          widths (see Sidebar), so only the page beside it relayouts while it animates. */}
      <aside data-tour="sidebar" className={`sticky top-0 z-40 hidden h-screen shrink-0 p-3 transition-[width] duration-300 ease-out motion-reduce:transition-none lg:block ${navState.collapsed ? "w-[100px]" : "w-[292px]"}`}>
        <div className="surface-raised h-full overflow-hidden rounded-[28px] border border-white/[0.06] bg-panel p-3">
          <Sidebar modules={modules} state={navState} onOpenConnect={openConnect} showConnect={showConnect} poweredBy={poweredBy} />
        </div>
      </aside>

      <Sheet open={drawer} onOpenChange={setDrawer}>
        <SheetContent side="left" className="flex w-72 flex-col border-white/[0.06] bg-panel p-4 text-white">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SheetDescription className="sr-only">Modules you can open</SheetDescription>
          <button type="button" onClick={() => { setDrawer(false); openMyDay(); }} data-testid="menu-my-day"
                  className="mb-3 mr-9 flex items-center gap-3 rounded-2xl bg-white/[0.06] p-2.5 pr-3 text-left transition active:scale-[0.98] lg:hidden">
            <Avatar user={user} size={44} />
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[15px] font-bold leading-tight">{user?.name}</span>
              <span className="block truncate text-[13px] font-semibold text-jb-soft">My day</span>
            </span>
          </button>
          <Sidebar mobile modules={modules} state={navState} onNavigate={() => setDrawer(false)} onOpenConnect={openConnect} showConnect={showConnect} poweredBy={poweredBy} />
        </SheetContent>
      </Sheet>

      <main className="min-w-0 flex-1 overflow-x-clip p-4 pb-[calc(1rem+var(--bottom-bar-h))] sm:p-6 sm:pb-[calc(1.5rem+var(--bottom-bar-h))]">
        <header className="surface-raised mb-5 flex items-center gap-0.5 rounded-2xl sm:gap-3 light:px-2 light:py-2 sm:light:px-3">
          <button data-tour="menu" aria-label="Open menu" onClick={() => setDrawer(true)} className="rounded-full p-2 text-white/70 hover:bg-white/10 lg:hidden">
            <Menu size={20} />
          </button>
          <div className="flex min-w-0 flex-1 items-center"><Breadcrumb /></div>
          <button type="button" onClick={() => openSearch()} data-tour="search" aria-label="Search" aria-keyshortcuts="Control+K Meta+K" data-testid="search-open"
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-full text-white/70 transition hover:bg-white/10 active:scale-90 sm:hidden">
            <Search size={20} />
          </button>
          <button type="button" onClick={() => openSearch()} aria-label="Open command palette" aria-keyshortcuts="Control+K Meta+K"
                  className="hidden items-center gap-2 rounded-full border border-white/10 px-3 py-1.5 text-xs text-white/55 transition hover:bg-white/10 hover:text-white sm:flex">
            <Search size={14} />
            <span>Search</span>
            <kbd className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-semibold text-white/60">{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          <span data-tour="clock" className="contents"><ClockButton /></span>
          <span data-tour="ace" className="contents"><AceLauncher /></span>
          <span data-tour="notifications" className="hidden lg:contents"><NotificationBell /></span>
          <span className="hidden lg:block"><AccountMenu onReportBug={reportBug} /></span>
          <span className="lg:hidden"><AccountSheet onReportBug={reportBug} /></span>
        </header>
        {pathname === "/home" && <InstallCard />}
        <OfflineBar />
        <div ref={contentRef}>{outlet}</div>
      </main>
      <BottomBar menuOpen={drawer} onMenu={() => setDrawer(true)} lastPaths={navState.lastPaths} />
      <CommandPalette lastPaths={navState.lastPaths} />
      <MyDayHost />
      {connectPath && <ConnectModal path={connectPath} onClose={closeConnect} />}
      {reportBug && <ReportBugDialog open={reportOpen} onOpenChange={setReportOpen} user={user} />}
    </div>
  );
}
