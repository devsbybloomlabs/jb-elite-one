import { useEffect, useMemo, useRef, useState } from "react";
import { NavLink } from "react-router-dom";
import { ChevronDown, IdCard, LifeBuoy, LogOut, MessageSquare, PanelLeftClose, PanelLeftOpen } from "lucide-react";
import { MODULE_META, buildSections, isModuleActive, modulePath } from "@/components/layout/nav";
import { DUR, EASE_OUT, dur, gsap, travel } from "@/lib/motion";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";

const OPEN_KEY = "jb_nav_open";
const COLLAPSED_KEY = "jb_nav_collapsed";

const readJson = (key, fallback) => {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
};

export function useSidebarState(sections, pathname) {
  const [collapsed, setCollapsed] = useState(() => readJson(COLLAPSED_KEY, false));
  const [open, setOpen] = useState(() => readJson(OPEN_KEY, ["overview"]));
  useEffect(() => { localStorage.setItem(COLLAPSED_KEY, JSON.stringify(collapsed)); }, [collapsed]);
  useEffect(() => { localStorage.setItem(OPEN_KEY, JSON.stringify(open)); }, [open]);
  // The section holding the current page is always open.
  const activeKey = useMemo(
    () => sections.find((s) => s.items.some((m) => isModuleActive(m.key, pathname)))?.key,
    [sections, pathname],
  );
  useEffect(() => {
    if (activeKey) setOpen((o) => (o.includes(activeKey) ? o : [...o, activeKey]));
  }, [activeKey]);
  const toggle = (key) => setOpen((o) => (o.includes(key) ? o.filter((k) => k !== key) : [...o, key]));
  return { collapsed, setCollapsed, open, toggle, activeKey };
}

const rowClass = (isActive) => `group relative flex items-center gap-3 rounded-xl py-2 pl-3 pr-3 text-sm font-medium transition-colors active:scale-[0.98] ${
  isActive ? "bg-white/[0.07] text-white" : "text-white/55 hover:bg-white/[0.04] hover:text-white"}`;

function ModuleRow({ item, onNavigate }) {
  const Icon = MODULE_META[item.key]?.icon;
  return (
    <NavLink to={modulePath(item.key)} onClick={onNavigate} className={({ isActive }) => rowClass(isActive)}>
      {({ isActive }) => (
        <>
          <span data-nav-dot className={`h-1.5 w-1.5 shrink-0 rounded-full transition-colors ${isActive ? "bg-jb" : "bg-transparent"}`} />
          {Icon && <Icon size={16} className="shrink-0" />}
          <span className="truncate">{item.label}</span>
        </>
      )}
    </NavLink>
  );
}

function Tile({ icon: Icon, active }) {
  return (
    <span className={`grid h-10 w-10 shrink-0 place-items-center rounded-xl transition-colors ${
      active ? "bg-white text-black" : "bg-white/[0.05] text-white/75 group-hover:bg-white/10"}`}>
      <Icon size={18} />
    </span>
  );
}

function Section({ section, isOpen, isActive, onToggle, onNavigate }) {
  const panel = useRef(null);
  const mounted = useRef(false);
  // Children slide in one after another when the section opens (not on first paint).
  useEffect(() => {
    if (!mounted.current) { mounted.current = true; return undefined; }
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
        <Tile icon={section.icon} active={isActive} />
        <span className="flex-1">{section.label}</span>
        <ChevronDown data-nav-chevron size={16} className={`text-white/40 transition-transform duration-200 ${isOpen ? "rotate-180" : ""}`} />
      </button>
      <div ref={panel} data-nav-panel className={`grid transition-[grid-template-rows] duration-300 ease-out ${isOpen ? "grid-rows-[1fr]" : "grid-rows-[0fr]"}`}>
        <div className="overflow-hidden">
          <div className="ml-[19px] mt-1 flex flex-col gap-0.5 border-l border-white/[0.08] pl-3">
            {section.items.map((item) => <ModuleRow key={item.key} item={item} onNavigate={onNavigate} />)}
          </div>
        </div>
      </div>
    </div>
  );
}

function RailTile({ section, isActive, onNavigate }) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button type="button" aria-label={section.label} title={section.label} className="group rounded-2xl p-1 transition-colors active:scale-95">
          <Tile icon={section.icon} active={isActive} />
        </button>
      </PopoverTrigger>
      <PopoverContent side="right" align="start" sideOffset={14}
                      className="w-56 rounded-2xl border-white/10 bg-[#141414] p-2 text-white">
        <p className="px-3 pb-1 pt-1 text-xs font-semibold text-white/45">{section.label}</p>
        <nav aria-label={`${section.label} modules`} className="flex flex-col gap-0.5">
          {section.items.map((item) => <ModuleRow key={item.key} item={item} onNavigate={onNavigate} />)}
        </nav>
      </PopoverContent>
    </Popover>
  );
}

export default function Sidebar({ modules, state, mobile, onNavigate, onOpenConnect, showConnect, poweredBy, onLogout }) {
  const sections = useMemo(() => buildSections(modules), [modules]);
  const { collapsed: storedCollapsed, setCollapsed, open, toggle, activeKey } = state;
  const rail = storedCollapsed && !mobile;

  return (
    <div data-sidebar data-collapsed={rail} className="flex h-full min-h-0 flex-col">
      <div className={`mb-5 flex items-center ${rail ? "flex-col gap-3" : "gap-3"}`}>
        <img src="/jb-logo.png" alt="JB Elite" className="h-10 w-10 shrink-0 rounded-full" />
        {!rail && <span data-nav-label className="flex-1 whitespace-nowrap text-[15px] font-extrabold tracking-wide">JB ELITE ONE</span>}
        {!mobile && (
          <button type="button" onClick={() => setCollapsed(!storedCollapsed)}
                  aria-label={rail ? "Expand sidebar" : "Collapse sidebar"} aria-expanded={!rail}
                  className="grid h-10 w-10 shrink-0 place-items-center rounded-full border border-white/10 text-white/70 transition hover:bg-white/10 hover:text-white active:scale-95">
            {rail ? <PanelLeftOpen size={17} /> : <PanelLeftClose size={17} />}
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden [scrollbar-width:none]">
        <nav aria-label="Modules" className={`flex flex-col ${rail ? "items-center gap-2" : "gap-1"}`}>
          {sections.map((s) => (rail
            ? <RailTile key={s.key} section={s} isActive={s.key === activeKey} onNavigate={onNavigate} />
            : <Section key={s.key} section={s} isOpen={open.includes(s.key)} isActive={s.key === activeKey}
                       onToggle={() => toggle(s.key)} onNavigate={onNavigate} />))}
        </nav>
      </div>

      <div className={`mt-3 flex flex-col gap-1 border-t border-white/[0.07] pt-3 ${rail ? "items-center" : ""}`}>
        <nav aria-label="Personal" className={`flex flex-col gap-0.5 ${rail ? "items-center" : ""}`}>
          {[{ to: "/me", label: "My HR", icon: IdCard }, { to: "/help", label: "Help", icon: LifeBuoy }].map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} onClick={onNavigate} aria-label={rail ? label : undefined} title={rail ? label : undefined}
                     className={({ isActive }) => rowClass(isActive)}>
              <Icon size={17} className="shrink-0" />
              {!rail && label}
            </NavLink>
          ))}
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
  );
}
