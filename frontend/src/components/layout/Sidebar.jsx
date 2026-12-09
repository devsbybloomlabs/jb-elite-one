import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Bug, Compass, ChevronDown, House, IdCard, LifeBuoy, LogOut, MessageSquare, PanelLeftClose, PanelLeftOpen, Star } from "lucide-react";
import { MODULE_META, buildSections, isModuleActive, modulePath } from "@/components/layout/nav";
import { useTour } from "@/lib/tour";
import { api } from "@/lib/api";
import { DUR, EASE_OUT, dur, gsap, travel } from "@/lib/motion";
import { brandName, plainOf } from "@/lib/brand";

const OPEN_KEY = "jb_nav_open";
const COLLAPSED_KEY = "jb_nav_collapsed";
const PINNED_KEY = "jb_nav_pinned";
const LAST_KEY = "jb_nav_last";

const readJson = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};
const useStored = (key, fallback) => {
  const [value, setValue] = useState(() => readJson(key, fallback));
  useEffect(() => { localStorage.setItem(key, JSON.stringify(value)); }, [key, value]);
  return [value, setValue];
};

// Open-item counts shown on nav rows. Only modules the user can open are asked; failures keep the last count.
function useNavBadges(modules) {
  const [badges, setBadges] = useState({});
  const has = useMemo(() => new Set((modules || []).map((m) => m.key)), [modules]);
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
    load();
    const t = setInterval(load, 60000);
    return () => { live = false; clearInterval(t); };
  }, [has]);
  return badges;
}

export function useSidebarState(sections, pathname, modules) {
  const [collapsed, setCollapsedFlag] = useStored(COLLAPSED_KEY, false);
  const [open, setOpen] = useStored(OPEN_KEY, ["overview"]);
  const [pinned, setPinned] = useStored(PINNED_KEY, []);
  const [lastPaths, setLastPaths] = useStored(LAST_KEY, {});
  const badges = useNavBadges(modules);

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
    const sub = pathname.slice(base.length).split("/").filter(Boolean)[0];
    const target = sub ? `${base}/${sub}` : base;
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

function TourButton({ rail, onNavigate }) {
  const { start } = useTour();
  return (
    <button type="button" onClick={() => { onNavigate?.(); start(); }} aria-label={rail ? "Take the tour" : undefined} title={rail ? "Take the tour" : undefined}
            className={rowClass(false).replace("flex-1", "")}>
      <Compass size={17} className="shrink-0" />
      {!rail && "Take the tour"}
    </button>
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
      <button type="button" onClick={onToggle} aria-expanded={isOpen}
              className="group flex w-full items-center gap-3 rounded-2xl p-1 pr-3 text-left text-sm font-semibold text-white/85 transition-colors hover:bg-white/[0.03] active:scale-[0.98]">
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
    <div ref={ref} className="nav-in fixed left-[92px] z-50 max-h-[70vh] w-60 overflow-y-auto rounded-2xl border border-white/10 bg-ink-800 p-2 text-white shadow-2xl"
         style={{ top: Math.max(12, Math.min(top, window.innerHeight - 320)) }}>
      <p className="px-3 pb-1 pt-1 text-xs font-semibold text-white/45">{section.label}</p>
      <nav aria-label={`${section.label} modules`} className="flex flex-col gap-0.5">
        {section.items.map((item) => <ModuleRow key={item.key} item={item} onNavigate={() => { onClose(); onNavigate?.(); }} />)}
      </nav>
    </div>
  );
}

export default function Sidebar({ modules, state, mobile, onNavigate, onOpenConnect, showConnect, poweredBy, onLogout, onReportBug }) {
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
    return items.length ? [{ key: "pinned", label: "Pinned", icon: Star, items }, ...baseSections] : baseSections;
  }, [baseSections, modules, pinned]);

  const ctx = useMemo(() => state, [state]);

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
            <PersonalLink to="/home" label={brandName("home")} plain={plainOf("home")} icon={House} rail={rail} onNavigate={onNavigate} />
          </div>
          <nav aria-label="Modules" className={`flex flex-col ${rail ? "items-center gap-2" : "gap-1"}`}>
            {sections.map((s) => (rail
              ? <RailTile key={s.key} section={s} isActive={s.key === activeKey} isFlyOpen={fly?.key === s.key}
                          onOpenFly={(key, top) => setFly((f) => (f?.key === key ? null : { key, top }))} />
              : <Section key={s.key} section={s} isOpen={open.includes(s.key)} isActive={s.key === activeKey}
                         onToggle={() => toggle(s.key)} onNavigate={onNavigate} />))}
          </nav>
        </div>

        <div key={rail ? "rail-b" : "full-b"} className={`nav-in mt-3 flex flex-col gap-1 border-t border-white/[0.07] pt-3 ${rail ? "items-center" : ""}`}>
          <nav aria-label="Personal" className={`flex flex-col gap-0.5 ${rail ? "items-center" : ""}`}>
            {[{ to: "/me", k: "me", icon: IdCard }, { to: "/help", k: "help", icon: LifeBuoy }].map(({ to, k, icon: Icon }) => (
              <PersonalLink key={to} to={to} label={brandName(k)} plain={plainOf(k)} icon={Icon} rail={rail} onNavigate={onNavigate} />
            ))}
            <TourButton rail={rail} onNavigate={onNavigate} />
            {onReportBug && (
              <button type="button" onClick={onReportBug} aria-label={rail ? "Report a bug" : undefined} title={rail ? "Report a bug" : undefined}
                      className={rowClass(false).replace("flex-1", "")}>
                <Bug size={17} className="shrink-0" />
                {!rail && "Report a bug"}
              </button>
            )}
          </nav>
          {showConnect && (
            <button type="button" onClick={() => { onNavigate?.(); onOpenConnect("/chats"); }}
                    aria-label={rail ? "Bloom Connect" : undefined} title={rail ? "Bloom Connect" : undefined}
                    className="flex items-center gap-3 rounded-xl border border-white/10 px-3 py-2.5 text-left text-sm text-white/70 transition hover:bg-white/5 hover:text-white active:scale-[0.98]">
              <MessageSquare size={17} className="shrink-0" />
              {!rail && (
                <span>
                  Bloom Connect
                  <span className="block text-[11px] text-white/60">{poweredBy}</span>
                </span>
              )}
            </button>
          )}
          {!mobile && (
            <button type="button" onClick={onLogout} aria-label="Sign out" title="Sign out"
                    className="flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium text-white/55 transition hover:bg-white/[0.04] hover:text-white active:scale-[0.98]">
              <LogOut size={17} className="shrink-0" />
              {!rail && "Sign out"}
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

function PersonalLink({ to, label, plain, icon: Icon, rail, onNavigate }) {
  const { pathname } = useLocation();
  const active = pathname === to || pathname.startsWith(`${to}/`);
  return (
    <Link to={to} onClick={onNavigate} aria-current={active ? "page" : undefined} aria-label={rail ? label : undefined} title={rail ? (plain ? `${label} (${plain})` : label) : plain || undefined}
          className={rowClass(active).replace("flex-1", "")}>
      <Icon size={17} className="shrink-0" />
      {!rail && label}
    </Link>
  );
}
