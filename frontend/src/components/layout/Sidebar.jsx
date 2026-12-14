import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { CalendarCheck, CalendarDays, Check, ClipboardCheck, ChevronDown, GitBranch, House, LifeBuoy, PanelLeftClose, PanelLeftOpen, Star } from "lucide-react";
import { MODULE_META, buildSections, isModuleActive, modulePath } from "@/components/layout/nav";
import { api } from "@/lib/api";
import { useLive } from "@/lib/live";
import { DUR, EASE_OUT, dur, gsap, travel } from "@/lib/motion";
import { brandName, plainOf } from "@/lib/brand";
import { ProfileRow } from "@/components/layout/MeSheet";
import { useAuth } from "@/lib/auth";
import { landingPath } from "@/lib/landing";
import { canDayCheck } from "@/components/layout/routeIndex";
import BranchedNav from "@/components/layout/BranchedNav";
import { useEffects } from "@/lib/effects";

const OPEN_KEY = "jb_nav_open";
const COLLAPSED_KEY = "jb_nav_collapsed";
const PINNED_KEY = "jb_nav_pinned";
const LAST_KEY = "jb_nav_last";
// Remembered sub-tabs that no longer belong to their module (the old Deal Room Connect tab now forwards to /connect):
// a saved one is dropped so the module opens on its own first page.
const RETIRED = ["/sales/connect"];
// Module addresses with no pages below them: a saved "/assistant/<x>" (from the old slicing bug) is dropped.
const NO_SUBPAGES = ["/assistant"];
const stillValid = (paths) => Object.fromEntries(Object.entries(paths || {}).filter(([, p]) =>
  typeof p === "string" && !RETIRED.some((r) => p === r || p.startsWith(`${r}/`)) && !NO_SUBPAGES.some((b) => p.startsWith(`${b}/`))));

const readJson = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};
const useStored = (key, fallback) => {
  const [value, setValue] = useState(() => readJson(key, fallback));
  useEffect(() => { localStorage.setItem(key, JSON.stringify(value)); }, [key, value]);
  return [value, setValue];
};

// Open-item counts shown on nav rows. Only modules the user can open are asked; failures keep the last count.
// They are refetched when the page changes, when the tab is shown again, when an approval changes (live event), and
// shortly after any successful write the person makes (create, assign, approve), so a badge never lags behind an action.
function useNavBadges(modules, pathname) {
  const [badges, setBadges] = useState({});
  const has = useMemo(() => new Set((modules || []).map((m) => m.key)), [modules]);
  const loadRef = useRef(() => {});
  useEffect(() => {
    let live = true;
    const load = async () => {
      const next = {};
      const jobs = [
        ["approvals", () => api.get("/approvals/inbox").then((r) => r.data.items.length)],
        ["comms", () => api.get("/comms/stats").then((r) => r.data.my_open_tasks)],
        ["service", () => api.get("/service/tickets", { params: { open: true, limit: 1 } }).then((r) => r.data.total)],
      ].filter(([key]) => has.has(key));
      await Promise.all(jobs.map(async ([key, fn]) => { try { next[key] = await fn(); } catch { /* keep last */ } }));
      if (live) setBadges((b) => ({ ...b, ...next }));
    };
    let timer = null;
    const soon = (ms = 400) => { clearTimeout(timer); timer = setTimeout(load, ms); };
    loadRef.current = soon;
    load();
    const t = setInterval(load, 60000);
    const onShow = () => document.visibilityState === "visible" && soon(0);
    document.addEventListener("visibilitychange", onShow);
    window.addEventListener("focus", onShow);
    window.addEventListener("jb:counts", soon);
    // any write that succeeded may have changed a count
    const id = api.interceptors.response.use((r) => {
      const m = (r.config?.method || "get").toLowerCase();
      if (m !== "get" && m !== "head" && !/\/(activity\/presence|location|sync)/.test(r.config?.url || "")) soon(600);
      return r;
    });
    return () => {
      live = false; clearInterval(t); clearTimeout(timer); api.interceptors.response.eject(id);
      document.removeEventListener("visibilitychange", onShow); window.removeEventListener("focus", onShow); window.removeEventListener("jb:counts", soon);
    };
  }, [has]);
  useEffect(() => { loadRef.current(300); }, [pathname]);
  useLive(["approval", "resync"], () => loadRef.current(200));
  return badges;
}

export function useSidebarState(sections, pathname, modules) {
  const [collapsed, setCollapsedFlag] = useStored(COLLAPSED_KEY, false);
  const [open, setOpen] = useStored(OPEN_KEY, ["overview"]);
  const [pinned, setPinned] = useStored(PINNED_KEY, []);
  const [savedPaths, setLastPaths] = useStored(LAST_KEY, {});
  const lastPaths = useMemo(() => stillValid(savedPaths), [savedPaths]);
  const badges = useNavBadges(modules, pathname);

  // The rail swaps in at once (like bloom-one): no staged fade/re-render while the width animates.
  const setCollapsed = setCollapsedFlag;

  // The section holding the current page is always open.
  const activeKey = useMemo(
    () => sections.find((s) => s.items.some((m) => isModuleActive(m.key, pathname)))?.key,
    [sections, pathname],
  );
  useEffect(() => {
    if (activeKey) setOpen((o) => (o.includes(activeKey) ? o : [...o, activeKey]));
  }, [activeKey, setOpen]);

  // Remember the sub-tab last used in each module (one level below the module, never a record page).
  useEffect(() => {
    const key = Object.keys(MODULE_META).find((k) => isModuleActive(k, pathname));
    if (!key) return;
    const base = modulePath(key);
    // a module page outside the module's own address (JB AI's review queue is /ai/reviews, the assistant /assistant)
    // is remembered as its own first two segments, never sliced by the base's length (that made "/assistant/s")
    const inBase = pathname === base || pathname.startsWith(`${base}/`);
    const segs = pathname.split("/").filter(Boolean);
    const sub = inBase ? pathname.slice(base.length).split("/").filter(Boolean)[0] : null;
    const target = inBase ? (sub && !NO_SUBPAGES.includes(base) ? `${base}/${sub}` : base) : `/${segs.slice(0, 2).join("/")}`;
    setLastPaths((l) => (l[key] === target ? l : { ...l, [key]: target }));
  }, [pathname, setLastPaths]);

  const toggle = (key) => setOpen((o) => (o.includes(key) ? o.filter((k) => k !== key) : [...o, key]));
  const togglePin = (key) => {
    setPinned((p) => (p.includes(key) ? p.filter((k) => k !== key) : [...p, key]));
    setOpen((o) => (o.includes("pinned") ? o : [...o, "pinned"]));
  };
  return useMemo(() => ({ collapsed, setCollapsed, open, toggle, activeKey, pinned, togglePin, lastPaths, badges }),
    // toggle/togglePin only close over stable setters
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [collapsed, setCollapsed, open, activeKey, pinned, lastPaths, badges]);
}

const NavCtx = createContext(null);

const rowClass = (isActive) => `group relative flex min-w-0 flex-1 items-center gap-3 rounded-xl py-2 pl-3 pr-3 text-sm font-medium transition-colors active:scale-[0.98] ${
  isActive ? "bg-white/[0.07] text-white" : "text-white/55 hover:bg-white/[0.04] hover:text-white"}`;

function CountPill({ n, className = "" }) {
  if (!n) return null;
  return (
    <span aria-hidden className={`grid min-w-[18px] place-items-center rounded-full bg-jb px-1.5 text-[10px] font-bold leading-[18px] text-black ${className}`}>
      {n > 99 ? "99+" : n}
    </span>
  );
}

function ModuleRow({ item, onNavigate }) {
  const { pathname } = useLocation();
  const { pinned, togglePin, lastPaths, badges } = useContext(NavCtx);
  const Icon = MODULE_META[item.key]?.icon;
  const active = isModuleActive(item.key, pathname);
  const isPinned = pinned.includes(item.key);
  return (
    <div data-tour={`nav-${item.key}`} className="group/row relative flex items-center">
      <Link to={lastPaths[item.key] || modulePath(item.key)} onClick={onNavigate} aria-current={active ? "page" : undefined} className={rowClass(active)}>
        <span data-nav-dot className={`h-1.5 w-1.5 shrink-0 rounded-full transition-colors ${active ? "bg-jb" : "bg-transparent"}`} />
        {Icon && <Icon size={16} className="shrink-0" />}
        {/* the plain name is a CSS subtitle (data-plain), so the link text stays just the brand name */}
        <span data-plain={plainOf(item.key) || undefined} title={plainOf(item.key) || undefined}
              className="min-w-0 truncate leading-tight after:block after:truncate after:text-[10px] after:font-normal after:text-white/40 after:content-[attr(data-plain)]">{brandName(item.key, item.label)}</span>
        <CountPill n={badges[item.key]} className="ml-auto" />
      </Link>
      <button type="button" onClick={() => togglePin(item.key)} aria-label={`${isPinned ? "Unpin" : "Pin"} ${brandName(item.key, item.label)}`} aria-pressed={isPinned}
              className={`absolute right-1.5 grid h-7 w-7 place-items-center rounded-lg text-white/40 transition hover:bg-white/10 hover:text-white focus-visible:opacity-100 group-hover/row:opacity-100 ${
                isPinned ? "opacity-100 text-jb-soft" : "opacity-0"} ${badges[item.key] ? "right-9" : ""}`}>
        <Star size={13} className={isPinned ? "fill-current" : ""} />
      </button>
    </div>
  );
}

function Tile({ icon: Icon, active, count }) {
  return (
    <span className={`relative grid h-10 w-10 shrink-0 place-items-center rounded-xl transition-colors ${
      active ? "bg-white text-ink-950" : "bg-white/[0.05] text-white/75 group-hover:bg-white/10"}`}>
      <Icon size={18} />
      {count > 0 && <span aria-hidden className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full border-2 border-panel bg-jb" />}
    </span>
  );
}

/** The one sidebar button: an icon tile and a bold label. Section headers, a module that is its own group (People Hub,
 *  Control Room) and the personal links above the modules (Home Base, Itinerary) all look like this. */
const TILE_ROW = "group flex w-full items-center gap-3 rounded-2xl p-1 pr-3 text-left text-sm font-semibold text-white/85 transition-colors hover:bg-white/[0.03] active:scale-[0.98]";

/** A module alone in its group: a tile row that links straight to it (no chevron, nothing to open). */
function SoloRow({ item, onNavigate }) {
  const { pathname } = useLocation();
  const { lastPaths, badges } = useContext(NavCtx);
  const active = isModuleActive(item.key, pathname);
  const name = brandName(item.key, item.label);
  return (
    <Link to={lastPaths[item.key] || modulePath(item.key)} onClick={onNavigate} aria-current={active ? "page" : undefined}
          data-tour={`nav-${item.key}`} title={plainOf(item.key) || undefined} className={TILE_ROW}>
      <Tile icon={MODULE_META[item.key]?.icon || Star} active={active} count={badges[item.key] || 0} />
      <span className="flex-1 truncate">{name}</span>
    </Link>
  );
}

const sectionCount = (section, badges) => section.items.reduce((n, m) => n + (badges[m.key] || 0), 0);

function Section({ section, isOpen, isActive, onToggle, onNavigate }) {
  const { badges } = useContext(NavCtx);
  const panel = useRef(null);
  const prevOpen = useRef(isOpen);
  // Children slide in one after another when the section opens (not on first paint, nor StrictMode's second effect run).
  useEffect(() => {
    if (prevOpen.current === isOpen) return undefined;
    prevOpen.current = isOpen;
    if (!isOpen || !panel.current) return undefined;
    const rows = panel.current.querySelectorAll("a");
    const tween = gsap.fromTo(rows, { autoAlpha: 0, x: travel(-8) },
      { autoAlpha: 1, x: 0, duration: dur(DUR.base), ease: EASE_OUT, stagger: 0.03, clearProps: "opacity,visibility,transform" });
    return () => tween.kill();
  }, [isOpen]);
  return (
    <div data-nav-section={section.key}>
      <button type="button" onClick={onToggle} aria-expanded={isOpen} className={TILE_ROW}>
        <Tile icon={section.icon} active={isActive} count={isOpen ? 0 : sectionCount(section, badges)} />
        <span className="flex-1">{section.label}</span>
        <ChevronDown size={16} className={`text-white/40 transition-transform duration-200 ${isOpen ? "rotate-180" : ""}`} />
      </button>
      <div ref={panel} className={`grid transition-[grid-template-rows] duration-300 ease-out ${isOpen ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="overflow-hidden">
          <div className="ml-[19px] mt-1 flex flex-col gap-0.5 border-l border-white/[0.08] pl-3">
            {section.items.map((item) => <ModuleRow key={item.key} item={item} onNavigate={onNavigate} />)}
          </div>
        </div>
      </div>
    </div>
  );
}

// Rail tile: a plain button. Its flyout is one lightweight fixed-position panel shared by all tiles (rendered only while open),
// so collapsing mounts no popover machinery. Closes on outside click, Escape and navigation.
function RailTile({ section, isActive, isFlyOpen, onOpenFly }) {
  const { badges } = useContext(NavCtx);
  return (
    <button type="button" aria-label={section.label} title={section.label} aria-expanded={isFlyOpen} aria-haspopup="menu"
            onClick={(e) => onOpenFly(section.key, e.currentTarget.getBoundingClientRect().top)}
            className="group rounded-2xl p-1 transition-colors active:scale-95">
      <Tile icon={section.icon} active={isActive} count={sectionCount(section, badges)} />
    </button>
  );
}

function Flyout({ section, top, onClose, onNavigate }) {
  const ref = useRef(null);
  useEffect(() => {
    const onDown = (e) => { if (ref.current && !ref.current.contains(e.target) && !e.target.closest?.("[aria-haspopup='menu']")) onClose(); };
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => { document.removeEventListener("mousedown", onDown); document.removeEventListener("keydown", onKey); };
  }, [onClose]);
  return (
    <div ref={ref} className="nav-in glass fixed left-[92px] z-50 max-h-[70vh] w-60 overflow-y-auto rounded-2xl border border-white/10 p-2 text-white shadow-2xl"
         style={{ top: Math.max(12, Math.min(top, window.innerHeight - 320)) }}>
      <p className="px-3 pb-1 pt-1 text-xs font-semibold text-white/45">{section.label}</p>
      <nav aria-label={`${section.label} modules`} className="flex flex-col gap-0.5">
        {section.items.map((item) => <ModuleRow key={item.key} item={item} onNavigate={() => { onClose(); onNavigate?.(); }} />)}
      </nav>
    </div>
  );
}

export default function Sidebar({ modules, state, mobile, onNavigate }) {
  const { user, can } = useAuth();
  const landing = landingPath(user?.role_ids, can, user?.first_view);  // P21: roles with their own first screen get a Today entry
  const baseSections = useMemo(() => buildSections(modules), [modules]);
  const { collapsed, setCollapsed, open, toggle, activeKey, pinned } = state;
  const rail = collapsed && !mobile;
  const [fly, setFly] = useState(null);
  const closeFly = useCallback(() => setFly(null), []);
  useEffect(() => { if (!rail) setFly(null); }, [rail]);

  // "Pinned" leads the list once the user has starred something.
  const sections = useMemo(() => {
    const byKey = Object.fromEntries((modules || []).map((m) => [m.key, m]));
    const items = pinned.filter((k) => byKey[k]).map((k) => byKey[k]);
    if (!items.length) return baseSections;
    // a pinned module leads the list and is not repeated in its own group
    const rest = baseSections.map((s) => ({ ...s, items: s.items.filter((m) => !pinned.includes(m.key)) })).filter((s) => s.items.length);
    return [{ key: "pinned", label: "Pinned", icon: Star, items }, ...rest];
  }, [baseSections, modules, pinned]);

  const ctx = useMemo(() => state, [state]);
  // P21 H1: Account > Settings > Appearance > Menu (or the toggle at the foot) picks Normal or Compact (BranchedNav)
  const { nav: navMode, setNav } = useEffects();
  const compact = navMode === "compact" && !rail;

  return (
    <NavCtx.Provider value={ctx}>
      <div data-sidebar data-collapsed={rail} style={mobile ? undefined : rail ? { width: 52 } : { minWidth: 244 }} className="flex h-full min-h-0 flex-col">
        <div className={`mb-5 flex items-center ${rail ? "flex-col gap-3" : "gap-3"}`}>
          <img src="/jb-logo.png" alt="JB Elite" className="h-10 w-10 shrink-0 rounded-full" />
          {!rail && <span className="nav-in flex-1 whitespace-nowrap text-[15px] font-extrabold tracking-wide">JB ELITE ONE</span>}
          {!mobile && (
            <button type="button" onClick={() => setCollapsed(!collapsed)}
                    aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!collapsed} aria-keyshortcuts="["
                    title={`${collapsed ? "Expand" : "Collapse"} sidebar ([)`}
                    className="grid h-10 w-10 shrink-0 place-items-center rounded-full border border-white/10 text-white/70 transition hover:bg-white/10 hover:text-white active:scale-95">
              {collapsed ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
            </button>
          )}
        </div>

        <div key={rail ? "rail" : "full"} className="nav-in min-h-0 flex-1 overflow-y-auto overflow-x-hidden [scrollbar-width:none]">
          <div className={`mb-2 flex flex-col ${rail ? "items-center" : ""}`}>
            {landing === "/today" && <PersonalLink to={landing} label="Today" plain="Your first screen" icon={CalendarCheck} rail={rail} onNavigate={onNavigate} />}
            <PersonalLink to="/home" label={brandName("home")} plain={plainOf("home")} icon={House} rail={rail} onNavigate={onNavigate} />
            <PersonalLink to="/itinerary" label="Itinerary" plain="Plan your day" icon={CalendarDays} rail={rail} onNavigate={onNavigate} />
            {/* P24 (FLOW-4): team managers without People Hub reach their Day check here; HR has it as a People Hub tab */}
            {!can("hr") && canDayCheck(can, user) && <PersonalLink to="/team/day-check" label="Day check" plain="Your team's day" icon={ClipboardCheck} rail={rail} onNavigate={onNavigate} />}
          </div>
          {compact ? <BranchedNav sections={sections} state={state} onNavigate={onNavigate} /> : (
          <nav aria-label="Modules" className={`flex flex-col ${rail ? "items-center gap-2" : "gap-1"}`}>
            {sections.map((s) => (rail
              ? <RailTile key={s.key} section={s} isActive={s.key === activeKey} isFlyOpen={fly?.key === s.key}
                          onOpenFly={(key, top) => setFly((f) => (f?.key === key ? null : { key, top }))} />
              : s.items.length === 1 && s.key !== "pinned"
                ? <SoloRow key={s.key} item={s.items[0]} onNavigate={onNavigate} />  /* a group of one is just a link, drawn like a group */
                : <Section key={s.key} section={s} isOpen={open.includes(s.key)} isActive={s.key === activeKey}
                         onToggle={() => toggle(s.key)} onNavigate={onNavigate} />))}
          </nav>
          )}
        </div>

        <div key={rail ? "rail-b" : "full-b"} className={`nav-in mt-3 flex flex-col gap-1 pt-1 ${rail ? "items-center" : ""}`}>
          <PersonalLink to="/help" label={brandName("help")} plain={plainOf("help")} icon={LifeBuoy} rail={rail} onNavigate={onNavigate} tour="nav-help" />
          <ProfileRow rail={rail} onNavigate={onNavigate} />
          {!rail && (
            <button type="button" data-testid="nav-mode-toggle" onClick={() => setNav(compact ? "normal" : "compact")} aria-pressed={compact}
                    className={`flex items-center gap-2 rounded-lg px-3 py-1.5 text-left text-xs font-medium transition-colors hover:bg-white/[0.04] hover:text-white ${
                      compact ? "bg-white/[0.06] text-white/80" : "text-white/55"}`}>
              {/* one name, the state in aria-pressed: "Compact menu, pressed" reads right in both modes */}
              <GitBranch size={14} aria-hidden />
              Compact menu
              {compact && <Check size={13} aria-hidden className="ml-auto text-jb-soft" />}
            </button>
          )}
        </div>
      </div>
      {rail && fly && sections.find((s) => s.key === fly.key) && (
        <Flyout section={sections.find((s) => s.key === fly.key)} top={fly.top} onClose={closeFly} onNavigate={onNavigate} />
      )}
    </NavCtx.Provider>
  );
}

function PersonalLink({ to, label, plain, icon, rail, onNavigate, tour }) {
  const { pathname } = useLocation();
  const active = pathname === to || pathname.startsWith(`${to}/`);
  return (
    <Link to={to} onClick={onNavigate} data-tour={tour} aria-current={active ? "page" : undefined} aria-label={rail ? label : undefined} title={rail ? (plain ? `${label} (${plain})` : label) : plain || undefined}
          className={rail ? "group rounded-2xl p-1 transition-colors active:scale-95" : TILE_ROW}>
      <Tile icon={icon} active={active} />
      {!rail && <span className="flex-1 truncate">{label}</span>}
    </Link>
  );
}
