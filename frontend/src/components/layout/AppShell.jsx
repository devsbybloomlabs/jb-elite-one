import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { CircleQuestionMark, LogOut, Menu, Search, UserCog } from "lucide-react";
import ConnectModal from "@/components/connect/ConnectModal";
import Breadcrumb from "@/components/layout/Breadcrumb";
import CommandPalette from "@/components/layout/CommandPalette";
import NotificationBell from "@/components/layout/NotificationBell";
import Sidebar, { useSidebarState } from "@/components/layout/Sidebar";
import { buildSections } from "@/components/layout/nav";
import { useAuth } from "@/lib/auth";
import { api } from "@/lib/api";
import { roleLabel } from "@/lib/format";
import { dur, gsap, prefersReducedMotion, useRouteEnter } from "@/lib/motion";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/shadcn/sheet";

const PANEL_FULL = 268; // px, panel inside the 12px page gutters
const PANEL_RAIL = 76;

export default function AppShell() {
  const { user, modules, logout, can } = useAuth();
  const [drawer, setDrawer] = useState(false);
  const { pathname } = useLocation();
  const sections = useMemo(() => buildSections(modules), [modules]);
  const navState = useSidebarState(sections, pathname, modules);
  const [palette, setPalette] = useState(false);
  const { collapsed, setCollapsed } = navState;

  // Keyboard: Cmd/Ctrl+K opens the palette, "[" toggles the sidebar (ignored while typing).
  useEffect(() => {
    const onKey = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setPalette((o) => !o); return; }
      const t = e.target;
      const typing = t?.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t?.tagName || "");
      if (e.key === "[" && !e.metaKey && !e.ctrlKey && !e.altKey && !typing && window.matchMedia("(min-width: 1024px)").matches) setCollapsed(!collapsed);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [collapsed, setCollapsed]);

  // Sidebar: the layout spacer (`aside`) snaps to its final width once, so the page reflows a single time. The visible
  // panel is fixed-position and tweens its own width with GSAP, which only lays out the panel itself. The page slides
  // with it. React never rewrites the panel width (set once at mount), or it would cut the tween short.
  const panelRef = useRef(null);
  const mainRef = useRef(null);
  const [initialPanel] = useState(() => (navState.collapsed ? PANEL_RAIL : PANEL_FULL));
  const firstWidth = useRef(true);
  useEffect(() => {
    const el = panelRef.current;
    if (!el) return undefined;
    if (firstWidth.current) { firstWidth.current = false; return undefined; }
    const w = navState.collapsed ? PANEL_RAIL : PANEL_FULL;
    gsap.set(el, { willChange: "width" });
    const tween = gsap.to(el, { width: w, duration: dur(0.36), ease: "power3.inOut", overwrite: true, onComplete: () => gsap.set(el, { willChange: "auto" }) });
    // The page already sits at its final width. Start it offset by the panel's travel and slide it home in lockstep with the
    // panel edge (transform only, so no per-frame layout). Collapsing: page was further right; expanding: further left.
    const travelPx = PANEL_FULL - PANEL_RAIL;
    const fade = mainRef.current && gsap.fromTo(mainRef.current,
      { x: prefersReducedMotion() ? 0 : navState.collapsed ? travelPx : -travelPx },
      { x: 0, duration: dur(0.36), ease: "power3.inOut", clearProps: "transform" });
    return () => { tween.kill(); fade?.kill(); };
  }, [navState.collapsed]);

  // Content enters when the module changes (first path segment), never on sub-tab switches.
  const contentRef = useRouteEnter(pathname.split("/")[1] || "");

  // Connect modal state lives in the URL hash (#connect=/contacts) so it survives refresh.
  const readHash = () => window.location.hash.match(/^#connect=(\/[a-z]*)/)?.[1] ?? null;
  const [connectPath, setConnectPath] = useState(readHash);
  const openConnect = useCallback((p) => { window.location.hash = `connect=${p}`; }, []);
  const closeConnect = useCallback(() => {
    window.history.pushState(null, "", window.location.pathname + window.location.search);
    setConnectPath(null);
  }, []);
  useEffect(() => {
    const onHash = () => setConnectPath(readHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const showConnect = can("marketing") || can("sales");
  // PLT-11: the powered-by line comes from the branding rule (super admin can change it)
  const [poweredBy, setPoweredBy] = useState("Powered by Bloom DevLabs");
  useEffect(() => {
    api.get("/meta/branding").then((r) => r.data?.powered_by && setPoweredBy(r.data.powered_by)).catch(() => {});
  }, []);

  return (
    <div className="board-glow flex min-h-screen overflow-x-clip">
      <aside style={{ width: navState.collapsed ? PANEL_RAIL + 24 : PANEL_FULL + 24 }} className="hidden shrink-0 lg:block">
        <div ref={panelRef} style={{ width: initialPanel, contain: "layout paint" }}
             className="fixed bottom-3 left-3 top-3 z-30 overflow-hidden rounded-[28px] border border-white/[0.06] bg-[#0f0f10] p-3">
          <Sidebar modules={modules} state={navState} onOpenConnect={openConnect} showConnect={showConnect} poweredBy={poweredBy} onLogout={logout} />
        </div>
      </aside>

      <Sheet open={drawer} onOpenChange={setDrawer}>
        <SheetContent side="left" className="flex w-72 flex-col border-white/[0.06] bg-[#0f0f10] p-4 text-white">
          <SheetTitle className="sr-only">Menu</SheetTitle>
          <SheetDescription className="sr-only">Modules you can open</SheetDescription>
          <Sidebar mobile modules={modules} state={navState} onNavigate={() => setDrawer(false)} onOpenConnect={openConnect} showConnect={showConnect} poweredBy={poweredBy} onLogout={logout} />
        </SheetContent>
      </Sheet>

      <main ref={mainRef} className="min-w-0 flex-1 p-4 sm:p-6">
        <header className="mb-5 flex items-center gap-3">
          <button aria-label="Open menu" onClick={() => setDrawer(true)} className="rounded-full p-2 text-white/70 hover:bg-white/10 lg:hidden">
            <Menu size={20} />
          </button>
          <div className="flex min-w-0 flex-1 items-center"><Breadcrumb /></div>
          <button type="button" onClick={() => setPalette(true)} aria-label="Open command palette" aria-keyshortcuts="Control+K Meta+K"
                  className="hidden items-center gap-2 rounded-full border border-white/10 px-3 py-1.5 text-xs text-white/55 transition hover:bg-white/10 hover:text-white sm:flex">
            <Search size={14} />
            <span>Search</span>
            <kbd className="rounded bg-white/10 px-1.5 py-0.5 text-[10px] font-semibold text-white/60">{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘K" : "Ctrl K"}</kbd>
          </button>
          <NavLink to="/help" aria-label="Help center" className="rounded-full p-2 text-white/70 transition hover:bg-white/10">
            <CircleQuestionMark size={18} />
          </NavLink>
          <NotificationBell />
          <NavLink to="/account" aria-label="Account and security" className="rounded-full p-2 text-white/70 transition hover:bg-white/10">
            <UserCog size={18} />
          </NavLink>
          <div className="hidden text-right sm:block">
            <p className="text-sm font-semibold leading-none">{user?.name}</p>
            <p className="mt-1 text-[11px] text-white/40">{user?.role_ids?.map(roleLabel).join(", ")}</p>
          </div>
          <div className="grid h-9 w-9 place-items-center rounded-full bg-jb text-sm font-extrabold text-black">{user?.name?.[0] ?? "J"}</div>
          <button aria-label="Sign out" onClick={logout} className="rounded-full p-2 text-white/50 transition hover:bg-white/10 hover:text-white lg:hidden">
            <LogOut size={17} />
          </button>
        </header>
        <div ref={contentRef}>
          <Outlet context={{ openConnect }} />
        </div>
      </main>
      <CommandPalette open={palette} onOpenChange={setPalette} lastPaths={navState.lastPaths} />
      {connectPath && <ConnectModal path={connectPath} onClose={closeConnect} />}
    </div>
  );
}
