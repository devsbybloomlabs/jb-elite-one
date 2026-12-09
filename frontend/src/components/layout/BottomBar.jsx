/**
 * Phone tab bar (P15B): a floating, blurred pill with six role-aware places. Home Base, the one module this role
 * lives in, Search, JB AI, Alerts and Menu (the full module list, with "My day" at the top). It slides away while you scroll down and returns the
 * moment you scroll up, and steps aside while a keyboard is open. Content is kept clear of it through the
 * `--bottom-bar-h` CSS variable (index.css; 0 from the lg breakpoint up, where the bar does not exist).
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Bell, Ellipsis, House, Search, Sparkles } from "lucide-react";
import { MODULE_META, isModuleActive, modulePath } from "@/components/layout/nav";
import { openAce } from "@/components/layout/AceLauncher";
import { openSearch } from "@/components/layout/CommandPalette";
import { useAuth } from "@/lib/auth";
import { brandName } from "@/lib/brand";
import { useUnread } from "@/lib/unread";

// What each role reaches for first. A role's own place wins; otherwise the first of these the person can open.
const ROLE_FIRST = [["ceo", "dashboard"], ["super_admin", "dashboard"], ["service_engineer", "service"], ["sales_rep", "field"], ["field_rep", "field"]];
const FIRST_PICKS = ["sales", "field", "dashboard", "service", "approvals", "comms", "hr", "finance"];

// Names that fit a tab; the full brand name shows everywhere else.
const SHORT = { dashboard: "Deck", approvals: "Sign-off", service: "Service", hr: "People", comms: "The Desk" };

function usePrimary(modules, user, can) {
  return useMemo(() => {
    const keys = new Set((modules || []).map((m) => m.key));
    const roles = user?.role_ids || [];
    const own = ROLE_FIRST.find(([r, k]) => roles.includes(r) && keys.has(k));
    if (own) return own[1];
    return FIRST_PICKS.find((k) => keys.has(k) && can(k)) || (modules || []).find((m) => m.key !== "ai" && m.key !== "admin")?.key;
  }, [modules, user, can]);
}

function Tab({ icon: Icon, label, active, badge, onClick, to, ...rest }) {
  const cls = `relative flex min-w-0 flex-1 select-none flex-col items-center gap-0.5 rounded-[20px] px-1 pb-1.5 pt-2 text-[11px] font-semibold leading-none transition-[transform,background-color,color] duration-150 ease-out active:scale-[0.88] ${
    active ? "bg-jb/[0.16] text-jb-soft" : "text-white/55 hover:text-white"}`;
  const press = () => { try { navigator.vibrate?.(6); } catch { /* not supported */ } };
  const inner = (
    <>
      <span className="relative grid h-6 place-items-center">
        <Icon size={22} strokeWidth={active ? 2.4 : 2} aria-hidden />
        {badge > 0 && (
          <span aria-hidden className="absolute -right-2.5 -top-1.5 grid h-4 min-w-4 place-items-center rounded-full bg-jb px-1 text-[10px] font-bold leading-none text-black">
            {badge > 99 ? "99+" : badge}
          </span>
        )}
      </span>
      <span className="max-w-full truncate">{label}</span>
    </>
  );
  if (to) return <Link to={to} onPointerDown={press} onClick={onClick} aria-current={active ? "page" : undefined} className={cls} {...rest}>{inner}</Link>;
  return <button type="button" onPointerDown={press} onClick={onClick} aria-current={active ? "true" : undefined} className={cls} {...rest}>{inner}</button>;
}

export default function BottomBar({ menuOpen, onMenu, lastPaths }) {
  const { modules, user, can } = useAuth();
  const { pathname } = useLocation();
  const unread = useUnread();
  const primary = usePrimary(modules, user, can);
  const [hidden, setHidden] = useState(false);
  const typing = useRef(false);
  const lastY = useRef(0);

  useEffect(() => {
    lastY.current = window.scrollY;
    const onScroll = () => {
      const y = window.scrollY;
      const dy = y - lastY.current;
      if (y < 24) setHidden(false);
      else if (dy > 10) setHidden(true);
      else if (dy < -6) setHidden(false);
      if (Math.abs(dy) > 6) lastY.current = y;
    };
    const field = (e) => /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName || "") || e.target?.isContentEditable;
    const onIn = (e) => { if (field(e)) { typing.current = true; setHidden(true); } };
    const onOut = (e) => { if (field(e)) { typing.current = false; setHidden(false); } };
    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener("focusin", onIn);
    document.addEventListener("focusout", onOut);
    return () => {
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("focusin", onIn);
      document.removeEventListener("focusout", onOut);
    };
  }, []);
  // a new page starts with the bar showing
  useEffect(() => { if (!typing.current) setHidden(false); }, [pathname]);

  const PrimaryIcon = MODULE_META[primary]?.icon;
  return (
    <nav aria-label="Main" data-testid="bottom-bar" data-hidden={hidden}
         className={`pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] transition-transform duration-300 [transition-timing-function:cubic-bezier(0.32,0.72,0,1)] motion-reduce:transition-none lg:hidden ${
           hidden ? "translate-y-[calc(100%+1rem)]" : "translate-y-0"}`}>
      <div className="pointer-events-auto flex w-full max-w-md items-stretch gap-0.5 rounded-[28px] bg-ink-800/80 p-1.5 shadow-[0_10px_36px_rgba(0,0,0,0.38)] ring-1 ring-white/[0.08] backdrop-blur-2xl backdrop-saturate-150 light:shadow-[0_8px_28px_rgba(15,23,42,0.16)]">
        <Tab to="/home" icon={House} label="Home" active={pathname === "/home" || pathname.startsWith("/home/")} />
        {primary && PrimaryIcon && (
          <Tab to={lastPaths?.[primary] || modulePath(primary)} icon={PrimaryIcon} label={primary === "service" && (user?.role_ids || []).includes("service_engineer") ? "My jobs" : SHORT[primary] || brandName(primary)} active={isModuleActive(primary, pathname)} data-tour={`tab-${primary}`} />
        )}
        <Tab icon={Search} label="Search" onClick={() => openSearch()} data-tour="search-tab" data-testid="tab-search" />
        {can("ai") && <Tab icon={Sparkles} label="JB AI" onClick={openAce} active={pathname.startsWith("/assistant")} data-tour="ace" />}
        <Tab to="/notifications" icon={Bell} label="Alerts" badge={unread} active={pathname.startsWith("/notifications")} data-tour="notifications" />
        <Tab icon={Ellipsis} label="Menu" onClick={onMenu} active={menuOpen} />
      </div>
    </nav>
  );
}
