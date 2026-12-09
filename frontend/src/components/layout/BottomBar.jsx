/**
 * Phone tab bar (P15B, reworked in P17A): a floating, blurred pill with five role-aware places: Home, the one module this
 * role lives in, JB AI, Alerts and Me (your profile panel). Search lives in the top bar and the module list in its burger.
 * A single highlight slides between tabs (transform only), tabs scale under the finger, and the whole bar slides away while
 * you scroll down and returns the moment you scroll up, and steps aside while a keyboard is open. Scroll work is
 * rAF-throttled on a passive listener and only ever sets a transform. Content is kept clear of it through the
 * `--bottom-bar-h` CSS variable (index.css; 0 from the lg breakpoint up, where the bar does not exist).
 */
import { useEffect, useMemo, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { Bell, House, Sparkles } from "lucide-react";
import { MODULE_META, isModuleActive, modulePath } from "@/components/layout/nav";
import { openAce } from "@/components/layout/AceLauncher";
import Avatar from "@/components/layout/Avatar";
import { openMe } from "@/components/layout/MeSheet";
import { useAuth } from "@/lib/auth";
import { brandName } from "@/lib/brand";
import { useUnread } from "@/lib/unread";
import GlassSurface from "@/components/ui/glass/GlassSurface";

// What each role reaches for first. A role's own place wins; otherwise the first of these the person can open.
const ROLE_FIRST = [
  ["ceo", "dashboard"], ["super_admin", "dashboard"],
  ["finance_manager", "finance"], ["accountant", "finance"],
  ["hr_officer", "hr"], ["hr_manager", "hr"],
  ["purchasing_manager", "purchasing"], ["purchasing_officer", "purchasing"],
  ["logistics_manager", "logistics"], ["logistics_officer", "logistics"],
  ["service_manager", "service"], ["service_engineer", "service"],
  ["sales_manager", "sales"], ["sales_rep", "field"], ["field_rep", "field"],
];
// No role match: the first working module the person can open. Sign-off and The Desk come last because nearly
// everyone can open them, so they would otherwise hide the module the person actually works in.
const FIRST_PICKS = ["sales", "field", "dashboard", "finance", "hr", "purchasing", "logistics", "service", "inventory", "approvals", "comms"];

// Names that fit a tab; the full brand name shows everywhere else.
const SHORT = { dashboard: "Deck", approvals: "Sign-off", service: "Service", hr: "People", comms: "The Desk", logistics: "Freight", purchasing: "Sourcing", finance: "Treasury", inventory: "Stock" };

function usePrimary(modules, user, can) {
  return useMemo(() => {
    const keys = new Set((modules || []).map((m) => m.key));
    const roles = user?.role_ids || [];
    const own = ROLE_FIRST.find(([r, k]) => roles.includes(r) && keys.has(k));
    if (own) return own[1];
    return FIRST_PICKS.find((k) => keys.has(k) && can(k)) || (modules || []).find((m) => m.key !== "ai" && m.key !== "admin")?.key;
  }, [modules, user, can]);
}

function Tab({ icon: Icon, label, active, badge, onClick, to, children, ...rest }) {
  const cls = `relative z-10 flex min-w-0 flex-1 select-none flex-col items-center gap-0.5 rounded-[20px] px-1 pb-1.5 pt-2 text-[11px] font-semibold leading-none transition-[transform,color] duration-200 [transition-timing-function:cubic-bezier(0.32,0.72,0,1)] active:scale-[0.9] motion-reduce:transition-none ${
    active ? "text-jb-soft" : "text-white/55 hover:text-white"}`;
  const press = () => { try { navigator.vibrate?.(6); } catch { /* not supported */ } };
  const inner = (
    <>
      <span className="relative grid h-6 place-items-center">
        {children || <Icon size={22} strokeWidth={active ? 2.4 : 2} aria-hidden />}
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

export default function BottomBar({ lastPaths }) {
  const { modules, user, can } = useAuth();
  const { pathname } = useLocation();
  const unread = useUnread();
  const primary = usePrimary(modules, user, can);
  const bar = useRef(null);
  const hidden = useRef(false);
  const typing = useRef(false);
  const lastY = useRef(0);
  const frame = useRef(0);

  // Show or hide with one transform write per animation frame; no React state, so scrolling never re-renders the bar.
  const setHidden = (h) => {
    if (hidden.current === h || !bar.current) return;
    hidden.current = h;
    bar.current.dataset.hidden = String(h);
  };

  useEffect(() => {
    lastY.current = window.scrollY;
    const run = () => {
      frame.current = 0;
      if (document.body.hasAttribute("data-scroll-locked")) return;   // a modal froze the page: leave the bar as it is
      const y = window.scrollY;
      const dy = y - lastY.current;
      if (y < 24) setHidden(false);
      else if (dy > 10) setHidden(true);
      else if (dy < -6) setHidden(false);
      if (Math.abs(dy) > 6) lastY.current = y;
    };
    const onScroll = () => { if (!frame.current) frame.current = requestAnimationFrame(run); };
    const field = (e) => /^(INPUT|TEXTAREA|SELECT)$/.test(e.target?.tagName || "") || e.target?.isContentEditable;
    const onIn = (e) => { if (field(e)) { typing.current = true; setHidden(true); } };
    const onOut = (e) => { if (field(e)) { typing.current = false; setHidden(false); } };
    window.addEventListener("scroll", onScroll, { passive: true });
    document.addEventListener("focusin", onIn);
    document.addEventListener("focusout", onOut);
    return () => {
      cancelAnimationFrame(frame.current);
      window.removeEventListener("scroll", onScroll);
      document.removeEventListener("focusin", onIn);
      document.removeEventListener("focusout", onOut);
    };
  }, []);
  // a new page starts with the bar showing
  useEffect(() => { if (!typing.current) setHidden(false); }, [pathname]);

  const PrimaryIcon = MODULE_META[primary]?.icon;
  const tabs = [
    { key: "home", active: pathname === "/home" || pathname.startsWith("/home/") },
    primary && PrimaryIcon && { key: "primary", active: isModuleActive(primary, pathname) },
    can("ai") && { key: "ai", active: pathname.startsWith("/assistant") },
    { key: "alerts", active: pathname.startsWith("/notifications") },
    { key: "me", active: pathname === "/account" || pathname.startsWith("/account/") },
  ].filter(Boolean);
  const at = tabs.findIndex((t) => t.active);
  const on = (k) => tabs.find((t) => t.key === k)?.active;

  return (
    <nav ref={bar} aria-label="Main" data-testid="bottom-bar" data-hidden="false"
         className="group/bar pointer-events-none fixed inset-x-0 bottom-0 z-40 flex justify-center px-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] transition-transform [transition-duration:420ms] [transition-timing-function:cubic-bezier(0.32,0.72,0,1)] data-[hidden=true]:translate-y-[calc(100%+1rem)] motion-reduce:transition-none lg:hidden">
      {/* P21 H1: glass (refracts at Full on Chromium, frosted on Safari and Firefox, solid at Off) */}
      <GlassSurface bar refract radius={28} className="pointer-events-auto relative flex w-full max-w-md items-stretch rounded-[28px] p-1.5">
        {/* the sliding highlight: one element, moved with a transform to the active tab */}
        <span aria-hidden data-testid="tab-indicator" data-index={at}
              className="pointer-events-none absolute inset-y-1.5 left-1.5 rounded-[20px] bg-jb/[0.16] transition-[transform,opacity] [transition-duration:420ms] [transition-timing-function:cubic-bezier(0.32,0.72,0,1)] motion-reduce:transition-none"
              style={{ width: `calc((100% - 0.75rem) / ${tabs.length})`, transform: `translate3d(${Math.max(at, 0) * 100}%,0,0)`, opacity: at < 0 ? 0 : 1 }} />
        <Tab to="/home" icon={House} label="Home" active={on("home")} />
        {primary && PrimaryIcon && (
          <Tab to={lastPaths?.[primary] || modulePath(primary)} icon={PrimaryIcon} label={primary === "service" && (user?.role_ids || []).includes("service_engineer") ? "My jobs" : SHORT[primary] || brandName(primary)} active={on("primary")} data-tour={`tab-${primary}`} />
        )}
        {can("ai") && <Tab icon={Sparkles} label="JB AI" onClick={openAce} active={on("ai")} data-tour="ace" />}
        <Tab to="/notifications" icon={Bell} label="Alerts" badge={unread} active={on("alerts")} data-tour="notifications" />
        <Tab label="Me" onClick={openMe} active={on("me")} data-tour="tab-me" data-testid="tab-me">
          <Avatar user={user} size={24} className={`transition-shadow duration-200 ${on("me") ? "ring-2 ring-jb" : "ring-1 ring-white/20"}`} />
        </Tab>
      </GlassSurface>
    </nav>
  );
}
