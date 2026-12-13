/**
 * Search (Cmd/Ctrl+K, the top-bar Search button and the phone's Search tab). One box that finds every page a person can
 * open (sub-pages, tabs, rules, help guides, tax forms, ledger accounts), things to do, customers, and records by number or name. Typo tolerant;
 * with nothing typed it shows recent pages first. The last row hands the question to JB AI.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  ArrowRight, Bell, BookOpen, CalendarPlus, ClipboardCheck, ClipboardList, Clock, Compass, Cpu, CornerDownLeft, FilePlus2, FileSignature,
  FileText, Hash, House, IdCard, LifeBuoy, ListPlus, LogIn, LogOut, Moon, Receipt, Search, SlidersHorizontal, Sparkles, Sun, Truck,
  UserCog, UserRound, Users, Wrench, X,
} from "lucide-react";
import Spotlight from "@/components/layout/Spotlight";
import { openAce } from "@/components/layout/AceLauncher";
import { MODULE_META } from "@/components/layout/nav";
import {
  accountEntries, guideEntries, makeEntry, rank, ruleEntries, staticEntries, taxEntries,
} from "@/components/layout/routeIndex";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { useClock } from "@/lib/clock";
import { useMyCompanies } from "@/lib/companies";
import { useTheme } from "@/lib/theme";
import { useTour } from "@/lib/tour";
import { CyclingPlaceholder } from "@/components/ui/motion/VanishInput";
import { companyYear } from "@/lib/format";

const SEARCH_HINTS = ["Search pages, people, actions", "Try a customer name", "Try an invoice or PO number", "Try \"leave\" or \"payslip\""];

export const openSearch = (q) => window.dispatchEvent(new CustomEvent("jb:open-search", { detail: { q: typeof q === "string" ? q : "" } }));

const RECENT_KEY = "jb_recent_pages";
const readRecent = () => { try { return JSON.parse(localStorage.getItem(RECENT_KEY)) || []; } catch { return []; } };

// Things people do every day. `need` is [module, action?]: shown only when the person may use it.
const ACTIONS = [
  { title: "New quotation", to: "/sales/quotations/new", icon: FilePlus2, need: ["sales", "create"], keys: "create quote price offer" },
  { title: "New task", to: "/comms/tasks?new=1", icon: ListPlus, need: ["comms", "create"], keys: "create task todo follow up reminder" },
  { title: "Plan a visit", to: "/field?new=1", icon: CalendarPlus, need: ["field", "create"], keys: "visit customer schedule call itinerary" },
  { title: "New expense claim", to: "/expenses/new", icon: Receipt, need: ["expenses"], keys: "submit claim receipt reimburse" },
  { title: "New sales invoice", to: "/finance/sales-invoices/new", icon: FileText, need: ["finance", "create"], keys: "create invoice bill customer" },
];

const GROUP_ICON = { "Rules": SlidersHorizontal, "Help guides": BookOpen, "Tax forms": FileText, "Ledger accounts": Hash };
const RECORD_ICON = {
  People: UserRound, Quotations: FilePlus2, Deals: Compass, Contacts: Users, Parts: Hash, "Service tickets": LifeBuoy, "Work orders": Wrench,
  "After-work reports": ClipboardCheck, "Service contracts": FileSignature, Machines: Cpu, "Purchase requests": ClipboardList,
  "Supplier RFQs": ClipboardList, "Purchase orders": Receipt, "Sales orders": Receipt, Shipments: Truck, Invoices: FileText,
};
const OWN_ICON = { home: House, me: IdCard, help: LifeBuoy, notifications: Bell, account: UserCog };
const iconFor = (e) => e.icon && typeof e.icon !== "string" ? e.icon : GROUP_ICON[e.group] || MODULE_META[e.module]?.icon || OWN_ICON[e.module] || ArrowRight;

// fetched-once-per-visit data for the dynamic entries
let dyn = { at: 0, key: "", data: {} };
const TTL = 5 * 60 * 1000;

function useDynamic(open, can, companyId) {
  const [data, setData] = useState(dyn.data);
  useEffect(() => {
    if (!open) return undefined;
    const key = `${companyId}|${can("admin")}|${can("finance")}`;
    if (dyn.key === key && Date.now() - dyn.at < TTL) { setData(dyn.data); return undefined; }
    let live = true;
    const year = companyYear();
    const get = (path, params) => api.get(path, { params }).then((r) => r.data).catch(() => null);
    Promise.all([
      get("/help/guides"),
      can("admin") ? get("/admin/rules") : null,
      can("finance") && companyId ? get("/accounting/bir/catalog", { company_id: companyId, year }) : null,
      can("finance") && companyId ? get("/finance/accounts", { company_id: companyId }) : null,
    ]).then(([guides, rules, tax, accounts]) => {
      const next = {
        guides: guideEntries(guides?.items), rules: ruleEntries(rules?.items), tax: taxEntries(tax), accounts: accountEntries(accounts?.items),
      };
      dyn = { at: Date.now(), key, data: next };
      if (live) setData(next);
    });
    return () => { live = false; };
  }, [open, can, companyId]);
  return data;
}

function Row({ item, active, id, onPick, onHover, mobile }) {
  const Icon = item.Icon;
  return (
    <li role="option" id={id} aria-selected={active}>
      <button type="button" tabIndex={-1} onClick={() => onPick(item)} onMouseMove={onHover}
        className={`flex w-full items-center gap-3 rounded-2xl px-3 text-left transition-colors ${mobile ? "min-h-[56px] py-2" : "min-h-[46px] py-1.5"} ${active ? "bg-jb/15" : "active:bg-white/[0.06]"}`}>
        <span aria-hidden className={`grid shrink-0 place-items-center rounded-[10px] ${mobile ? "h-9 w-9" : "h-8 w-8"} ${item.ai ? "bg-jb text-black" : "bg-white/[0.07] text-jb-soft"}`}>
          <Icon size={mobile ? 19 : 17} strokeWidth={2} />
        </span>
        <span className="min-w-0 flex-1">
          <span className={`block truncate font-semibold ${mobile ? "text-[16px]" : "text-[15px]"} ${active ? "text-white" : "text-white/90"}`}>{item.title}</span>
          {item.sub && <span className="block truncate text-[13px] text-white/50">{item.sub}</span>}
        </span>
        {item.hint && <span className="shrink-0 text-xs text-white/40">{item.hint}</span>}
        {active && !mobile && <CornerDownLeft size={15} className="shrink-0 text-jb-soft" aria-hidden />}
      </button>
    </li>
  );
}

export default function CommandPalette({ lastPaths = {} }) {
  const { modules, user, can, logout } = useAuth();
  const nav = useNavigate();
  const { pathname, search } = useLocation();
  const { start: startTour } = useTour();
  const clock = useClock();
  const { theme, setPref } = useTheme();
  const companies = useMyCompanies();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [customers, setCustomers] = useState([]);
  const [records, setRecords] = useState([]);
  const [active, setActive] = useState(0);
  const [recent, setRecent] = useState(readRecent);
  const listRef = useRef(null);
  const inputRef = useRef(null);

  const companyId = useMemo(() => {
    let saved = null;
    try { saved = localStorage.getItem("jb_finance_company"); } catch { /* private mode */ }
    return saved || companies[0]?.value || null;
  }, [companies]);
  const dynamic = useDynamic(open, can, companyId);

  // open from Cmd/Ctrl+K, the Search buttons, or JB AI
  useEffect(() => {
    const onKey = (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setOpen((o) => !o); } };
    const onOpen = (e) => { setQuery(e.detail?.q || ""); setOpen(true); };
    window.addEventListener("keydown", onKey);
    window.addEventListener("jb:open-search", onOpen);
    return () => { window.removeEventListener("keydown", onKey); window.removeEventListener("jb:open-search", onOpen); };
  }, []);
  useEffect(() => { if (!open) { setQuery(""); setCustomers([]); setRecords([]); setActive(0); } }, [open]);

  const roles = user?.role_ids;
  const entries = useMemo(() => [
    ...staticEntries({ modules, can, roles, user }),
    ...(dynamic.rules || []), ...(dynamic.tax || []), ...(dynamic.guides || []), ...(dynamic.accounts || []),
  ], [modules, can, roles, user, dynamic]);

  // remember pages as they are visited, so the empty search can offer them first
  useEffect(() => {
    const here = entries.find((e) => e.to === pathname + search) || entries.find((e) => e.to === pathname && !e.to.includes("?") && e.group !== "Modules");
    if (!here || /^\/(home)?$/.test(pathname)) return;
    setRecent((r) => {
      const next = [here.to, ...r.filter((x) => x !== here.to)].slice(0, 8);
      try { localStorage.setItem(RECENT_KEY, JSON.stringify(next)); } catch { /* private mode */ }
      return next;
    });
  }, [pathname, search, entries]);

  // customers come from the server: the database holds far more than one page of them
  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2 || !can("sales")) { setCustomers([]); return undefined; }
    let live = true;
    const t = setTimeout(() => {
      api.get("/customers", { params: { q, limit: 5 } }).then((r) => live && setCustomers(r.data.items || [])).catch(() => live && setCustomers([]));
    }, 180);
    return () => { live = false; clearTimeout(t); };
  }, [query, open, can]);

  // quotes, deals, contacts, parts, tickets, orders and invoices by number or name (the server checks access per group)
  useEffect(() => {
    const q = query.trim();
    if (!open || q.length < 2) { setRecords([]); return undefined; }
    let live = true;
    const t = setTimeout(() => {
      api.get("/search", { params: { q } }).then((r) => live && setRecords(r.data.groups || [])).catch(() => live && setRecords([]));
    }, 220);
    return () => { live = false; clearTimeout(t); };
  }, [query, open]);

  const close = useCallback(() => setOpen(false), []);
  const mobile = typeof window !== "undefined" && window.matchMedia("(max-width: 639px)").matches;

  // Clock in or out from search, through the same clock as the top-bar button (photo and location asked when needed)
  const cs = clock.state;
  const clockAction = cs?.has_employee && cs.status !== "leave" && (!cs.time_in
    ? { title: "Clock in", keys: "clock in start work attendance time in punch arrive", action: "in" }
    : !cs.time_out ? { title: "Clock out", keys: "clock out end work attendance time out punch leave" , action: "out" } : null);
  const begin = clock.begin;
  const doActions = useMemo(() => [
    ...(clockAction ? [{ ...makeEntry({ to: `#clock-${clockAction.action}`, title: clockAction.title, group: "Do something", keys: clockAction.keys }), Icon: clockAction.action === "in" ? LogIn : LogOut, run: () => begin(clockAction.action) }] : []),
    ...ACTIONS.filter((a) => can(...a.need)).map((a) => ({ ...makeEntry({ to: a.to, title: a.title, group: "Do something", keys: a.keys }), Icon: a.icon })),
    { ...makeEntry({ to: "#tour", title: "Take the tour", group: "Do something", keys: "help walkthrough guide intro learn" }), Icon: Compass, run: startTour },
    { ...makeEntry({ to: "#theme", title: theme === "light" ? "Switch to dark mode" : "Switch to light mode", group: "Do something", keys: "theme appearance dark light night day display" }), Icon: theme === "light" ? Moon : Sun, run: () => setPref(theme === "light" ? "dark" : "light") },
    { ...makeEntry({ to: "#signout", title: "Sign out", group: "Do something", keys: "log out logout sign off leave exit" }), Icon: LogOut, run: logout },
  ], [can, startTour, theme, setPref, logout, clockAction?.action, begin]);  // eslint-disable-line react-hooks/exhaustive-deps

  // what the list shows, as headings and rows
  const { rows, items } = useMemo(() => {
    const q = query.trim();
    const toItem = (e, extra = {}) => ({ key: `${e.id}${extra.k || ""}`, title: e.title, sub: e.sub, to: e.to, Icon: e.Icon || iconFor(e), run: e.run, ...extra });
    const sections = [];
    const ai = can("ai") && { key: "ai", title: q ? `Ask JB AI: ${q}` : "Ask JB AI", sub: q ? "Let JB AI look it up for you" : "Look things up or prepare an action", Icon: Sparkles, ai: true, run: () => openAce(q) };
    if (!q) {
      const rec = recent.map((to) => entries.find((e) => e.to === to && e.group !== "Modules")).filter(Boolean).slice(0, 5);
      if (rec.length) sections.push(["Recent", rec.map((e) => ({ ...toItem(e, { k: "r" }), Icon: Clock }))]);
      sections.push(["Do something", doActions.map((e) => toItem(e))]);
      sections.push(["Modules", entries.filter((e) => e.group === "Modules").map((e) => toItem(e, { to: lastPaths[e.module] || e.to }))]);
      if (ai) sections.push(["JB AI", [ai]]);
    } else {
      const actHits = rank(doActions, q, [], true).slice(0, 3);
      const acts = actHits.map((x) => x.e);
      const actTo = new Set(acts.map((a) => a.to));  // a page already offered as an action is not listed twice
      const pageHits = rank(entries, q, recent, true).filter((x) => !actTo.has(x.e.to)).slice(0, 14);
      const pages = pageHits.map((x) => x.e);
      const actSec = acts.length ? ["Do something", acts.map((e) => toItem(e))] : null;
      const pageSec = pages.length ? ["Pages", pages.map((e) => toItem(e, e.group === "Modules" ? { to: lastPaths[e.module] || e.to } : {}))] : null;
      // whichever section holds the best match goes first, so "overdue invoices" opens the invoices page, not "New sales invoice"
      const actsFirst = actSec && (!pageSec || actHits[0].score >= pageHits[0].score);
      [actsFirst ? actSec : pageSec, actsFirst ? pageSec : actSec].forEach((x) => x && sections.push(x));
      if (customers.length) sections.push(["Customers", customers.map((c) => ({ key: `c-${c.code}`, title: c.name, sub: c.code, to: `/sales/customers/${c.code}`, Icon: Users }))]);
      records.forEach((g) => sections.push([g.group, g.items.map((r) => ({ key: `rec-${g.group}-${r.id}`, title: r.title, sub: r.sub, to: r.link, Icon: RECORD_ICON[g.group] || ArrowRight }))]));
      if (ai) sections.push(["JB AI", [ai]]);
    }
    const flat = [];
    const out = [];
    sections.forEach(([heading, list]) => {
      out.push({ heading });
      list.forEach((it) => { out.push({ item: it, index: flat.length }); flat.push(it); });
    });
    return { rows: out, items: flat };
  }, [query, entries, doActions, customers, records, recent, lastPaths, can]);

  useEffect(() => { setActive(0); }, [query]);
  useEffect(() => { listRef.current?.querySelector('[aria-selected="true"]')?.scrollIntoView({ block: "nearest" }); }, [active]);

  const pick = useCallback((it) => {
    if (!it) return;
    setOpen(false);
    if (it.run) { it.run(); return; }
    nav(it.to);
  }, [nav]);

  const onKeyDown = (e) => {
    if (e.nativeEvent.isComposing) return;
    if (e.key === "ArrowDown" || (e.ctrlKey && e.key === "n")) { e.preventDefault(); setActive((a) => (items.length ? (a + 1) % items.length : 0)); }
    else if (e.key === "ArrowUp" || (e.ctrlKey && e.key === "p")) { e.preventDefault(); setActive((a) => (items.length ? (a - 1 + items.length) % items.length : 0)); }
    else if (e.key === "Enter") { e.preventDefault(); pick(items[active]); }
  };

  return (
    <Spotlight open={open} onOpenChange={setOpen} title="Search" description="Find any page, record or action in JB Elite One" testid="search-palette"
      onOpenAutoFocus={(e) => { e.preventDefault(); inputRef.current?.focus({ preventScroll: true }); }}>
      <div className="flex shrink-0 items-center gap-3 px-4 pb-2 pt-0 sm:px-5 sm:pt-4">
        <Search size={22} className="shrink-0 text-white/45" aria-hidden />
        {/* the placeholder cycles through what Search can find (Placeholders input); the input itself is unchanged */}
        <div className="relative min-w-0 flex-1">
          <input ref={inputRef} value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={onKeyDown} type="text" role="combobox" aria-expanded="true"
            aria-controls="search-results" aria-activedescendant={items[active] ? `sr-${active}` : undefined} aria-label="Search JB Elite One" autoComplete="off" autoCorrect="off" spellCheck={false} enterKeyHint="go"
            placeholder="Search pages, people, actions" data-testid="search-input"
            className="h-12 w-full bg-transparent text-[18px] font-medium text-white placeholder:text-transparent focus:outline-none sm:text-[20px]" />
          <CyclingPlaceholder items={SEARCH_HINTS} show={!query} className="text-[18px] font-medium text-white/40 sm:text-[20px]" />
        </div>
        {query && <button type="button" onClick={() => { setQuery(""); inputRef.current?.focus(); }} aria-label="Clear" className="hit-44 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-white/[0.08] text-white/60 active:scale-90"><X size={15} /></button>}
        <button type="button" onClick={close} className="shrink-0 rounded-full px-1 py-2 text-[16px] font-semibold text-jb-soft active:opacity-60 sm:hidden">Cancel</button>
        <kbd className="hidden shrink-0 rounded-md bg-white/[0.08] px-2 py-1 text-[11px] font-semibold text-white/50 sm:block">esc</kbd>
      </div>
      <ul ref={listRef} id="search-results" role="listbox" aria-label="Results" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-2 pb-3 sm:px-3">
        {rows.map((r, i) => (r.heading
          ? <li key={`h-${r.heading}`} role="presentation" className={`px-3 pb-1 text-[13px] font-semibold text-white/45 ${i ? "pt-4" : "pt-2"}`}>{r.heading}</li>
          : <Row key={r.item.key} item={r.item} id={`sr-${r.index}`} active={r.index === active} mobile={mobile} onPick={pick} onHover={() => setActive(r.index)} />))}
        {query && items.filter((x) => !x.ai).length === 0 && <li role="presentation" className="px-3 py-3 text-[15px] text-white/55">{can("ai") ? `Nothing matches "${query}". Try fewer words, or ask JB AI below.` : `Nothing matches "${query}". Try fewer or different words.`}</li>}
      </ul>
      <div className="hidden shrink-0 items-center gap-4 px-5 py-3 text-[12px] text-white/40 sm:flex" aria-hidden>
        <span><kbd className="rounded bg-white/[0.08] px-1.5 py-0.5 font-semibold">↑↓</kbd> move</span>
        <span><kbd className="rounded bg-white/[0.08] px-1.5 py-0.5 font-semibold">↵</kbd> open</span>
        {can("ai") && <span className="ml-auto"><kbd className="rounded bg-white/[0.08] px-1.5 py-0.5 font-semibold">{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘J" : "Ctrl J"}</kbd> JB AI</span>}
      </div>
    </Spotlight>
  );
}
