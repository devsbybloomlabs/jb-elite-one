/**
 * Guided tour (P14F). A small engine: a spotlight cutout over a real control, a card with the step count and Back / Next /
 * Skip, arrow keys and Esc, smooth scroll, and it follows the target on scroll and resize. Steps point at stable
 * `data-tour="..."` attributes (never text), are skipped when the target is not on screen for this person, and move to
 * another page when the step lives there. Done is kept per user in localStorage and in `users.prefs.tour_done`.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Compass, X } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useScrollLock } from "@/lib/scrollLock";

const TourCtx = createContext({ start: () => {}, running: false });
export const useTour = () => useContext(TourCtx);

const MAC = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform);

// target: a data-tour name, or a list (first one on screen wins). route: the page the step lives on.
const CORE = [
  { id: "sidebar", target: ["sidebar", "menu"], title: "Your modules", body: "Home Base, Deal Room, Treasury and the rest: everything you can open is on this list. Star a module to pin it to the top, and press [ to shrink the list.", side: "right" },
  { id: "search", desktopOnly: true, target: "search", title: "Find anything fast", body: `Search customers, quotes, tickets and pages. Press ${MAC ? "Cmd K" : "Ctrl K"} from anywhere.`, side: "bottom" },
  { id: "composer", target: "composer", route: "/home", title: "Share what you did", body: "Post a quick note, add a photo, or type # to tag it. Posting is optional, it just keeps the team in the loop.", side: "bottom" },
  { id: "whos-in", desktopOnly: true, target: "whos-in", route: "/home", title: "Who is in today", body: "See who has clocked in and who is online in your team.", side: "left" },
  { id: "clock", target: "clock", title: "Clock in and out", body: "One tap here, on any page. Roles that work in the field also add a photo and location.", side: "bottom" },
  { id: "ace", target: "ace", title: "Meet JB AI", body: "Ask JB AI to look something up or prepare an action in plain words. Press Ctrl J or Cmd J to open it from anywhere.", side: "bottom" },
  { id: "infotip", target: "infotip", route: "/home", title: "Every number explains itself", body: "Hover or tap the little i next to a figure to see what it means and how it is worked out.", side: "bottom" },
  { id: "notifications", target: "notifications", title: "Notifications", body: "Approvals, mentions and reminders land here, so nothing waits on you without you knowing.", side: "bottom" },
  { id: "account", target: "account", title: "Your Me sheet", body: "Tap your photo for your clock, today's list, shortcuts, light or dark, Account settings and Sign out. JB Elite One remembers your choices on every device.", side: "bottom" },
];
const TODAY = { id: "today", target: "today", route: "/home", title: "Your day, in order", body: "Visits and tasks due today. Tap a circle to mark a task done.", side: "right" };
const APPROVALS = { id: "approvals", target: "nav-approvals", title: "Sign-off Desk", body: "Anything waiting for your yes or no shows a count here.", side: "right" };
const CEO = { id: "ceo-view", target: "ceo-view", route: "/dashboard", title: "Command Deck: Simplified or Full", body: "Start with the short view of the numbers that matter, and switch to Full when you want every chart.", side: "bottom" };
const TAX = { id: "tax-forms", target: "tax-forms", route: "/finance/tax-forms", title: "Treasury: BIR tax forms", body: "Fill, check and print the BIR forms from your books. Figures come straight from payroll and the ledger.", side: "bottom" };
const INTEG = { id: "integrations", target: "admin-integrations", route: "/admin/integrations", title: "Control Room: Integrations", body: "Connect email, Teams, banks and maps here. Each one shows its status and a test button.", side: "bottom" };
const HELP = { id: "help", target: "account", title: "Help Desk is one tap away", body: "Open your Me sheet (your photo), then Help Desk: guides for every module, plus a box where you can ask how to do something in plain words. You can retake this tour from the sheet too.", side: "bottom" };

// On a phone there is no sidebar, keyboard or side panel, so the wording and the list of stops change to match.
const PHONE_BODY = {
  sidebar: "Tap the menu button for everything you can open. Star a module to pin it to the top of the list.",
  ace: "Ask JB AI to look something up or prepare an action in plain words. Find it in the bottom bar.",
};
const onPhone = () => typeof window !== "undefined" && window.matchMedia?.("(max-width: 1023.98px)").matches;

export function buildSteps(user, can) {
  const roles = user?.role_ids || [];
  const has = (...r) => r.some((x) => roles.includes(x));
  const phone = onPhone();
  const steps = CORE.filter((st) => !(phone && st.desktopOnly)).map((st) => (phone && PHONE_BODY[st.id] ? { ...st, body: PHONE_BODY[st.id], side: "bottom" } : st));
  if (can("field") || has("sales_rep", "service_engineer")) steps.push(TODAY);
  if (has("ceo", "super_admin", "sales_manager", "finance_manager", "purchasing_manager", "logistics_manager", "service_manager") && can("approvals")) steps.push(APPROVALS);
  if (has("ceo", "super_admin") && can("dashboard")) steps.push(CEO);
  if (can("finance")) steps.push(TAX);
  if (has("super_admin")) steps.push(INTEG);
  steps.push(HELP);
  return steps;
}

const visibleEl = (names) => {
  for (const n of [].concat(names)) {
    for (const wrapper of document.querySelectorAll(`[data-tour="${n}"]`)) {
      // a wrapper with display: contents has no box of its own; point at what it wraps
      const el = getComputedStyle(wrapper).display === "contents" ? wrapper.firstElementChild || wrapper : wrapper;
      const r = el.getBoundingClientRect();
      if (r.width > 0 && r.height > 0 && r.right > 0 && r.left < window.innerWidth) return el;
    }
  }
  return null;
};
const waitFor = (names, ms = 2200) => new Promise((resolve) => {
  const t0 = performance.now();
  const tick = () => {
    const el = visibleEl(names);
    if (el) return resolve(el);
    if (performance.now() - t0 > ms) return resolve(null);
    return setTimeout(tick, 80);
  };
  tick();
});

const doneKey = (u) => `jb_tour_done:${u?.id}`;
const markDone = (u) => {
  try { localStorage.setItem(doneKey(u), "1"); } catch { /* private mode */ }
  api.patch("/auth/me/prefs", { tour_done: "1" }).catch(() => {});
};

export function TourProvider({ children }) {
  const { user, can } = useAuth();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const [steps, setSteps] = useState(null);
  const [idx, setIdx] = useState(0);
  const [el, setEl] = useState(null);
  const [welcome, setWelcome] = useState(false);
  const dir = useRef(1);
  const seq = useRef(0);
  const running = !!steps;

  // First sign-in: offer the tour once, after the page has settled.
  useEffect(() => {
    if (!user?.id) return undefined;
    if (typeof navigator !== "undefined" && navigator.webdriver) return undefined;  // automated browsers (the E2E suite) never get the welcome card in the way
    let seen = !!user.prefs?.tour_done;
    try { seen = seen || !!localStorage.getItem(doneKey(user)); } catch { /* ignore */ }
    if (seen) return undefined;
    const t = setTimeout(() => setWelcome(true), 900);
    return () => clearTimeout(t);
  }, [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  const stop = useCallback((finished) => {
    seq.current += 1;
    setSteps(null); setEl(null); setWelcome(false);
    markDone(user);
    if (finished) navigate("/home");
  }, [user, navigate]);

  const start = useCallback(() => {
    setWelcome(false);
    dir.current = 1;
    setIdx(0);
    setEl(null);
    setSteps(buildSteps(user, can));
    if (pathname !== "/home") navigate("/home");
  }, [user, can, navigate, pathname]);

  // Resolve the current step's target, moving to its page first; skip it when it is not there for this person.
  useEffect(() => {
    if (!steps) return;
    const my = ++seq.current;
    const step = steps[idx];
    (async () => {
      if (step.route && window.location.pathname !== step.route) navigate(step.route);
      const found = await waitFor(step.target);
      if (seq.current !== my) return;
      if (!found) {
        const next = idx + dir.current;
        if (next >= steps.length) { stop(true); return; }
        setIdx(Math.max(0, next));
        return;
      }
      found.scrollIntoView({ block: "center", behavior: "smooth" });
      setEl(found);
    })();
  }, [steps, idx]); // eslint-disable-line react-hooks/exhaustive-deps

  const go = useCallback((d) => {
    if (!steps) return;
    dir.current = d;
    const next = idx + d;
    if (next >= steps.length) { stop(true); return; }
    if (next < 0) return;
    setEl(null);
    setIdx(next);
  }, [steps, idx, stop]);

  useEffect(() => {
    if (!running) return undefined;
    const onKey = (e) => {
      if (e.key === "Escape") { e.preventDefault(); stop(false); }
      else if (e.key === "ArrowRight" || e.key === "Enter") { e.preventDefault(); go(1); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); go(-1); }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [running, go, stop]);

  const value = useMemo(() => ({ start, running }), [start, running]);
  return (
    <TourCtx.Provider value={value}>
      {children}
      {welcome && !running && <Welcome name={user?.name} onStart={start} onLater={() => { setWelcome(false); markDone(user); }} />}
      {running && <Spotlight step={steps[idx]} el={el} idx={idx} total={steps.length} onBack={() => go(-1)} onNext={() => go(1)} onSkip={() => stop(false)} />}
    </TourCtx.Provider>
  );
}

function Welcome({ name, onStart, onLater }) {
  const first = (name || "").split(" ")[0];
  useScrollLock(true);
  useEffect(() => {
    const onKey = (e) => { if (e.key === "Escape") onLater(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onLater]);
  return (
    <div className="fixed inset-0 z-[300] grid place-items-center bg-black/60 p-4 backdrop-blur-[2px]" role="dialog" aria-modal="true" aria-labelledby="tour-welcome-title">
      <div className="tour-pop w-full max-w-[400px] rounded-[24px] bg-ink-800 p-7 text-center shadow-2xl ring-1 ring-white/10">
        <div className="mx-auto grid h-14 w-14 place-items-center rounded-2xl bg-jb/15 text-jb"><Compass size={28} aria-hidden /></div>
        <h2 id="tour-welcome-title" className="mt-5 text-[22px] font-semibold text-white">Welcome{first ? `, ${first}` : ""}</h2>
        <p className="mt-2 text-[15px] leading-relaxed text-white/65">Want a quick look around? It takes about a minute and shows the few things you will use every day.</p>
        <div className="mt-6 grid gap-2">
          <button type="button" autoFocus onClick={onStart} className="rounded-full bg-jb px-5 py-3 text-[15px] font-bold text-black transition hover:bg-jb-soft active:scale-[0.98]">Take the tour</button>
          <button type="button" onClick={onLater} className="rounded-full px-5 py-2.5 text-[14px] font-medium text-white/60 transition hover:bg-white/[0.06] hover:text-white">Later</button>
        </div>
        <p className="mt-3 text-[12px] text-white/40">You can find it any time under Help.</p>
      </div>
    </div>
  );
}

const PAD = 8;
const CARD_W = 340;
const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

function Spotlight({ step, el, idx, total, onBack, onNext, onSkip }) {
  const [rect, setRect] = useState(null);
  const [vp, setVp] = useState({ w: window.innerWidth, h: window.innerHeight });
  const [cardH, setCardH] = useState(190);
  const cardRef = useRef(null);
  useScrollLock(true, { soft: true });   // the tour scrolls the page to each target itself; the person's own scrolling is held

  // Follow the target through scroll, resize and layout shifts.
  useEffect(() => {
    if (!el) { setRect(null); return undefined; }
    let raf;
    let last = "";
    let nudges = 0;
    let nudgedAt = 0;
    const loop = () => {
      const r = el.getBoundingClientRect();
      // Layout often settles after the first scroll (lists load in), so bring it back into view a few times.
      const now = performance.now();
      if ((r.bottom > window.innerHeight || r.top < 0) && nudges < 8 && now - nudgedAt > 450) {
        nudges += 1; nudgedAt = now;
        el.scrollIntoView({ block: "center", behavior: "smooth" });
      }
      const k = `${r.left}|${r.top}|${r.width}|${r.height}|${window.innerWidth}|${window.innerHeight}`;
      if (k !== last) {
        last = k;
        setRect({ left: r.left, top: r.top, width: r.width, height: r.height });
        setVp({ w: window.innerWidth, h: window.innerHeight });
      }
      raf = requestAnimationFrame(loop);
    };
    loop();
    return () => cancelAnimationFrame(raf);
  }, [el]);

  const noRect = rect === null;
  useEffect(() => { if (cardRef.current) setCardH(cardRef.current.offsetHeight); }, [step, noRect]);

  const narrow = vp.w < 640;
  let cardStyle;
  if (!rect) {
    const w = Math.min(CARD_W, vp.w - 24);
    cardStyle = { left: (vp.w - w) / 2, top: Math.max(12, (vp.h - cardH) / 2), width: w };
  } else if (narrow) {
    const below = rect.top + rect.height / 2 < vp.h / 2;
    cardStyle = { left: 12, right: 12, [below ? "bottom" : "top"]: 12 };
  } else {
    const w = CARD_W; const gap = 16;
    const fit = {
      right: vp.w - (rect.left + rect.width) - PAD >= w + gap,
      left: rect.left - PAD >= w + gap,
      bottom: vp.h - (rect.top + rect.height) - PAD >= cardH + gap,
      top: rect.top - PAD >= cardH + gap,
    };
    const side = [step.side, "bottom", "right", "left", "top"].find((s) => fit[s]) || "bottom";
    if (side === "right") cardStyle = { left: rect.left + rect.width + PAD + gap, top: clamp(rect.top + rect.height / 2 - cardH / 2, 12, vp.h - cardH - 12), width: w };
    else if (side === "left") cardStyle = { left: rect.left - PAD - gap - w, top: clamp(rect.top + rect.height / 2 - cardH / 2, 12, vp.h - cardH - 12), width: w };
    else cardStyle = {
      left: clamp(rect.left + rect.width / 2 - w / 2, 12, vp.w - w - 12),
      top: side === "bottom" ? Math.min(rect.top + rect.height + PAD + gap, vp.h - cardH - 12) : Math.max(12, rect.top - PAD - gap - cardH),
      width: w,
    };
  }

  return (
    <div className="fixed inset-0 z-[300]" role="dialog" aria-modal="true" aria-label={`Tour step ${idx + 1} of ${total}: ${step.title}`}>
      {/* Blocks clicks on the page behind the tour. */}
      <div className="absolute inset-0" onClick={(e) => e.stopPropagation()} />
      {rect ? (
        <div aria-hidden className="pointer-events-none absolute rounded-2xl ring-2 ring-jb transition-[left,top,width,height] duration-300 ease-out motion-reduce:transition-none"
             style={{ left: rect.left - PAD, top: rect.top - PAD, width: rect.width + PAD * 2, height: rect.height + PAD * 2, boxShadow: "0 0 0 9999px rgba(0,0,0,0.62)" }} />
      ) : <div aria-hidden className="absolute inset-0 bg-black/60" />}
      <div ref={cardRef} key={step.id} style={cardStyle}
           className="tour-pop absolute rounded-[20px] bg-ink-800 p-5 text-white shadow-2xl ring-1 ring-white/10 transition-[left,top] duration-300 ease-out motion-reduce:transition-none">
        <div className="flex items-start justify-between gap-3">
          <p className="text-[11px] font-semibold uppercase tracking-wider text-jb-soft">Step {idx + 1} of {total}</p>
          <button type="button" onClick={onSkip} aria-label="Skip the tour" className="-mr-1 -mt-1 grid h-7 w-7 place-items-center rounded-full text-white/50 transition hover:bg-white/10 hover:text-white"><X size={15} /></button>
        </div>
        <h3 className="mt-1 text-[18px] font-semibold leading-snug">{step.title}</h3>
        <p className="mt-1.5 text-[14px] leading-relaxed text-white/70">{step.body}</p>
        <div className="mt-4 flex items-center gap-1" aria-hidden>
          {Array.from({ length: total }, (_, i) => (
            <span key={i} className={`h-1 rounded-full transition-all ${i === idx ? "w-5 bg-jb" : i < idx ? "w-1.5 bg-jb/50" : "w-1.5 bg-white/20"}`} />
          ))}
        </div>
        <div className="mt-4 flex items-center justify-between gap-2">
          <button type="button" onClick={onSkip} className="rounded-full px-3 py-2 text-[13px] font-medium text-white/55 transition hover:text-white">Skip</button>
          <div className="flex items-center gap-2">
            {idx > 0 && (
              <button type="button" onClick={onBack} className="flex items-center gap-1 rounded-full bg-white/[0.08] px-3.5 py-2 text-[13px] font-semibold text-white transition hover:bg-white/[0.14] active:scale-[0.97]">
                <ArrowLeft size={14} aria-hidden /> Back
              </button>
            )}
            <button type="button" autoFocus onClick={onNext} className="flex items-center gap-1 rounded-full bg-jb px-4 py-2 text-[13px] font-bold text-black transition hover:bg-jb-soft active:scale-[0.97]">
              {idx === total - 1 ? "Finish" : <>Next <ArrowRight size={14} aria-hidden /></>}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
