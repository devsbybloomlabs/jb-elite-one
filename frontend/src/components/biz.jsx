/**
 * Shared pieces for the business modules (P1+): section tabs, status badges, form dialogs,
 * the SKU picker, key/value lists and an action helper that toasts success or the API error.
 */
import { useEffect, useId, useRef, useState } from "react";
import { Link, NavLink, useLocation, useMatch, useResolvedPath } from "react-router-dom";
import { tabClass } from "@/lib/tabs";
import TabRow from "@/components/ui/motion/TabRow";
import { ArrowLeft, Check, ChevronsUpDown, Loader2, Paperclip } from "lucide-react";
import { toast } from "sonner";
import { api, errorText, fileUrl } from "@/lib/api";
import { fmtMoney, isNumeric } from "@/lib/format";
import { Badge, Button } from "@/components/ui";
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from "@/components/ui/shadcn/dialog";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import {
  Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList,
} from "@/components/ui/shadcn/command";
import { cn } from "@/lib/utils";
import InfoTip from "@/components/ui/InfoTip";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import CountUp from "@/components/ui/motion/CountUp";
import { usePhone } from "@/components/feed/phone";
import HoldButton from "@/components/ui/motion/HoldButton";
import SlideCommit from "@/components/ui/motion/SlideCommit";
import { useEffects } from "@/lib/effects";

// One tab: the shared pill from lib/tabs. No info tip on tabs; tips live on the page title.
function SectionTab({ t }) {
  const here = useLocation().pathname;
  // `also`: other path prefixes that belong to this tab (a request's detail page keeps "Requests" lit)
  const active = !!useMatch({ path: useResolvedPath(t.to).pathname, end: !!t.end }) || !!t.also?.some((p) => here === p || here.startsWith(`${p}/`));
  // TabRow scrolls the open tab into view and slides the highlight to it
  return (
    <NavLink to={t.to} end={t.end} aria-current={active ? "page" : undefined} className={() => tabClass(active)}>
      {t.label}
    </NavLink>
  );
}

/** A page that failed to load: say what happened and offer the way back, instead of a bare red box. */
export function LoadError({ error, to, back }) {
  return (
    <div className="space-y-3">
      <div role="alert" className="rounded-xl border border-red-500/30 bg-red-500/10 px-3 py-2 text-sm text-red-200">{error}</div>
      {to && <Link to={to} className="inline-flex min-h-11 items-center gap-1 text-sm text-jb-soft hover:underline"><ArrowLeft size={14} /> {back}</Link>}
    </div>
  );
}

export function SectionTabs({ tabs }) {
  return (
    <TabRow aria-label="Section">
      {tabs.map((t) => <SectionTab key={t.to} t={t} />)}
    </TabRow>
  );
}

const TONES = {
  draft: "neutral", lead: "neutral", submitted: "amber", pending_approval: "amber", rfq: "blue", open: "blue",
  approved: "blue", sent: "blue", quoted: "blue", accepted: "green", won: "green", matched: "green", received: "green",
  delivered: "green", ready: "green", in_transit: "blue", at_port: "blue", customs: "amber", out_for_delivery: "blue",
  booked: "neutral", shipped: "blue", partially_shipped: "blue", partially_received: "blue", ordered: "green",
  awaiting_stock: "amber", rejected: "red", lost: "red", expired: "red", cancelled: "red", discrepancy: "red",
  exception: "red", accepted_with_variance: "amber", awarded: "green", declined: "red", requested: "neutral",
  urgent: "red", standard: "amber",
  // P8a marketing leads
  pending: "amber", converted: "green", discarded: "neutral", paused: "neutral",
  // P2 comms + support
  new: "neutral", assigned: "blue", in_review: "amber", published: "green", replied: "green", closed: "neutral", spam: "neutral",
  error: "red", needs_review: "amber", failed: "red", sending: "blue", high: "red", normal: "neutral", done: "green",
  waiting_staff: "amber", waiting_client: "blue", resolved: "green", order_status: "blue",
  supplier_update: "neutral", complaint: "red", invoice: "neutral", general: "neutral",
  // P3 field sales
  planned: "neutral", checked_in: "blue", completed: "green", confirmed: "green", confirming: "amber",
  worked: "green", windfall: "amber",
  // P4 finance
  issued: "blue", partially_paid: "amber", paid: "green", void: "neutral", posted: "green", reversed: "neutral",
  scheduled: "blue", unmatched: "amber", ignored: "neutral", overdue: "red", watch: "amber", ok: "green",
  unapplied: "amber", applied: "green", awaiting_review: "amber", no_email: "red", issuing: "amber",
  // P5 expenses, HR, KPI
  in_payroll: "blue", reimbursed: "green", released: "blue", liquidating: "amber", liquidated: "green", unsure: "amber",
  over_budget: "red", computed: "blue", in_run: "blue", active: "green", inactive: "neutral", present: "green",
  late: "amber", absent: "red", leave: "blue", holiday: "neutral", rest_day: "neutral", hired: "green",
  onboarding: "blue", returned: "neutral",
  // P6 service
  triaged: "blue", in_progress: "blue", on_hold: "amber", en_route: "blue", on_site: "amber", at_risk: "amber",
  breached: "red", available: "green", on_job: "blue", on_leave: "neutral", renewed: "neutral", minor: "neutral",
  major: "amber", critical: "red", low: "neutral", repair: "neutral", pm: "blue", install: "neutral",
};

// Short words that are acronyms or names when they stand alone in a stored key ("ai_paused" -> "AI paused").
const UPPER = {
  ai: "AI", rfq: "RFQ", rfqs: "RFQs", po: "PO", pos: "POs", so: "SO", pr: "PR", pm: "PM", sla: "SLA", kpi: "KPI", kpis: "KPIs",
  fx: "FX", ocr: "OCR", gps: "GPS", sku: "SKU", skus: "SKUs", bir: "BIR", vat: "VAT", ewt: "EWT", hr: "HR", ceo: "CEO", id: "ID",
  sms: "SMS", pdf: "PDF", csv: "CSV", url: "URL", api: "API", tin: "TIN", sss: "SSS", fse: "FSE", ot: "OT", it: "IT", qa: "QA",
  teams: "Teams", bloom: "Bloom", whatsapp: "WhatsApp", linkedin: "LinkedIn", viber: "Viber",
};

/** A stored key in plain words, sentence case: "checked_in" -> "Checked in", "ai_paused" -> "AI paused", "rfq" -> "RFQ".
 * Text that already has capitals or spaces (a name, a sentence) is left as it is. */
export const label = (s) => {
  const v = s == null ? "" : String(s);
  if (!v || /[A-Z ]/.test(v)) return v;
  const out = v.split(/_+/).filter(Boolean).map((w) => UPPER[w] || w).join(" ");
  return out.charAt(0).toUpperCase() + out.slice(1);
};

/** Friendly badge text, matching the wording of the list filters. Values not listed show as plain words.
 * "ready" is used by orders (ready to ship) and by AI draft replies (ready to send), so it is just "Ready" here; pass
 * `context` to Status for the longer wording. */
export const STATUS_LABELS = {
  // customer orders and shipments
  awaiting_stock: "Waiting for stock", ready: "Ready", partially_shipped: "Partly shipped",
  in_transit: "In transit", at_port: "At port", out_for_delivery: "Out for delivery",
  // purchasing
  partially_received: "Partly received", accepted_with_variance: "Accepted with variance",
  // client support conversations
  waiting_staff: "Waiting on staff", waiting_client: "Waiting on client",
  // field visits, tasks and messages
  checked_in: "Checked in", in_review: "In review", ai_paused: "AI paused", pending_approval: "Pending approval",
  order_status: "Order status", supplier_update: "Supplier update", rfq: "RFQ", lost_order: "Lost order",
  po: "PO", sla: "SLA", bir: "BIR", vat: "VAT",
};
// Wording that depends on what the status belongs to: <Status value="ready" context="order" /> reads "Ready to ship".
const CONTEXT_LABELS = {
  order: { ready: "Ready to ship" },
  reply: { ready: "Ready to send" }, draft_reply: { ready: "Ready to send" },
};
export const statusLabel = (s, context) => CONTEXT_LABELS[context]?.[s] || STATUS_LABELS[s] || label(s);

export function Status({ value, context }) {
  return <Badge tone={TONES[value] || "neutral"}>{statusLabel(value, context)}</Badge>;
}

/** Focus the first field (not the first info tip) when a form opens, so you can type at once. On a touch screen nothing is
 * focused, so the keyboard does not cover half the form before you have seen it. */
function focusFirstField(e) {
  e.preventDefault();
  if (window.matchMedia?.("(pointer: coarse)").matches) return;
  const root = e.currentTarget;
  root.querySelector("input:not([type=hidden]):not([disabled]):not([type=checkbox]):not([type=radio]), textarea:not([disabled]), select:not([disabled]), button[aria-haspopup=dialog]:not([disabled]), button[role=combobox]:not([disabled])")?.focus();
}

/** `hold`: on a phone the submit is hold-to-confirm (HoldButton), for heavy steps that cannot be undone (void, cancel,
 * remove). `slide` (P21 H2): the submit is a Slide Commit, for payouts where money leaves (mark payroll paid, release a
 * cash advance, replenish petty cash, release an approved payment): drag the knob (mouse or finger) or press Enter or
 * Space on it; a plain click only nudges the knob. Light and Off: the ordinary submit button (this dialog is the confirm). */
export function FormDialog({ open, onOpenChange, title, description, children, onSubmit, submitLabel = "Save", busy, wide, secondaryAction, submitDisabled, cancelLabel = "Cancel", hold, slide, slideHint }) {
  const phone = usePhone();
  const formId = useId();
  const form = useRef(null);
  const { reduced } = useEffects();
  const sliding = slide && !reduced;
  // the slide checks the form like a submit would, then runs onSubmit; the knob spins until it is done
  const slideCommit = () => {
    const f = form.current;
    if (f && !f.reportValidity()) return false;
    return Promise.resolve(onSubmit()).then(() => true);
  };
  const slideButton = (cls) => (
    <SlideCommit requireSlide onCommit={slideCommit} disabled={busy || submitDisabled} hint={slideHint || `Slide to ${submitLabel.toLowerCase()}, or press Enter`}
      knobClassName="bg-black/15" data-testid="slide-commit"
      className={cn("inline-flex items-center justify-center rounded-xl bg-jb px-4 font-semibold text-black transition-colors hover:bg-jb-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-jb focus-visible:ring-offset-2 focus-visible:ring-offset-ink-800 disabled:opacity-50", cls)}>
      {submitLabel}
    </SlideCommit>
  );
  if (phone) {
    // phone: a bottom sheet with the actions pinned above the keyboard and the home bar (P17B)
    return (
      <AdaptiveSheet open={open} onOpenChange={onOpenChange} title={title} description={description}
        footer={(
          <div className="flex flex-col gap-2">
            {sliding ? slideButton("h-12 w-full text-[16px]") : hold ? (
              <HoldButton type="submit" form={formId} disabled={busy || submitDisabled} fillClassName="bg-black/20"
                className="inline-flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-jb px-4 text-[16px] font-semibold text-black disabled:opacity-50">
                {busy && <Loader2 size={16} className="animate-spin" />}{submitLabel}
              </HoldButton>
            ) : <Button type="submit" form={formId} busy={busy} disabled={submitDisabled} className="h-12 w-full text-[16px]">{submitLabel}</Button>}
            <div className="flex items-center justify-between gap-2">
              {secondaryAction ? <div>{secondaryAction}</div> : <span />}
              <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>{cancelLabel}</Button>
            </div>
          </div>
        )}>
        <form ref={form} id={formId} onSubmit={(e) => { e.preventDefault(); if (!sliding) onSubmit(); }} className="space-y-4">{children}</form>
      </AdaptiveSheet>
    );
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent onOpenAutoFocus={focusFirstField} className={cn("max-h-[90vh] overflow-y-auto border-white/10 bg-ink-800 text-white", wide ? "sm:max-w-3xl" : "sm:max-w-lg")}>
        {/* with a slide, Enter in a field does not pay: only the slide (or Enter on it) does */}
        <form ref={form} onSubmit={(e) => { e.preventDefault(); if (!sliding) onSubmit(); }} className="space-y-4">
          <DialogHeader>
            <DialogTitle>{title}</DialogTitle>
            {description && <DialogDescription className="text-white/50">{description}</DialogDescription>}
          </DialogHeader>
          {children}
          <DialogFooter className="gap-2">
            {secondaryAction && <div className="sm:mr-auto">{secondaryAction}</div>}
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>{cancelLabel}</Button>
            {sliding ? slideButton("h-11 min-w-[240px] text-[15px]") : <Button type="submit" busy={busy} disabled={submitDisabled}>{submitLabel}</Button>}
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Ask before a request is withdrawn or something is undone. `const [confirmUi, ask] = useConfirm()`; render `{confirmUi}` once and
 *  call `ask({ title, text, action }, () => doIt())`. The dialog says what happens and names the button for it.
 *  `hold: true` (P21 H2, irreversible deletes such as deactivating a user or removing a portal domain): on a touch screen
 *  the action button is held to confirm (HoldButton); with a mouse it stays a click, since this dialog is the confirm. */
export function useConfirm() {
  const [req, setReq] = useState(null);
  const ui = (
    <Dialog open={!!req} onOpenChange={(o) => !o && setReq(null)}>
      <DialogContent className="border-white/10 bg-ink-800 text-white sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{req?.title}</DialogTitle>
          {req?.text && <DialogDescription className="text-white/60">{req.text}</DialogDescription>}
        </DialogHeader>
        <DialogFooter className="gap-2">
          <Button type="button" variant="ghost" onClick={() => setReq(null)}>{req?.keep || "Keep it"}</Button>
          {req?.hold ? (
            <HoldButton onConfirm={() => { const go = req.go; setReq(null); go(); }} fillClassName="bg-red-500/30"
              className="inline-flex min-h-[40px] items-center justify-center gap-2 rounded-xl bg-red-500/15 px-4 py-2 text-sm font-semibold text-red-300 transition hover:bg-red-500/25 [@media(pointer:coarse)]:min-h-11">
              {req?.action || "Yes, cancel it"}
            </HoldButton>
          ) : <Button type="button" variant="danger" onClick={() => { const go = req.go; setReq(null); go(); }}>{req?.action || "Yes, cancel it"}</Button>}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
  return [ui, (opts, go) => setReq({ ...opts, go })];
}

/** Runs an API call, toasts the result. Returns [run, busyKey]. */
export function useAction() {
  const [busy, setBusy] = useState(null);
  const run = async (key, fn, success) => {
    setBusy(key);
    try {
      const r = await fn();
      if (success) toast.success(typeof success === "function" ? success(r) : success);
      return r ?? true;
    } catch (e) {
      toast.error(errorText(e));
      return null;
    } finally {
      setBusy(null);
    }
  };
  return [run, busy];
}

export function KeyVals({ items, narrow }) {
  return (
    <dl className={cn("grid grid-cols-2 gap-x-6 gap-y-3 text-sm", !narrow && "sm:grid-cols-3 lg:grid-cols-4")}>
      {items.filter(Boolean).map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="flex items-center gap-1 text-xs text-white/40">{k}{typeof k === "string" && <InfoTip label={k} size={12} />}</dt>
          <dd className="mt-0.5 break-words text-white/85" title={typeof v === "string" || typeof v === "number" ? String(v) : undefined}>{v ?? "-"}</dd>
        </div>
      ))}
    </dl>
  );
}

const FIGURE_TONE = { red: "text-red-300", blue: "text-jb-soft", green: "text-emerald-300", amber: "text-amber-300" };
const FIGURE_SIZE = {
  lg: "text-[clamp(1.15rem,5.6vw,1.65rem)] sm:text-4xl", // headline dashboards (KPI, finance): shrinks on a phone, wraps at the space, never cut with an ellipsis
  md: "whitespace-nowrap text-lg sm:text-2xl xl:text-3xl", // denser grids (HR, expenses)
  sm: "text-xl sm:text-2xl",
};

// A number never breaks inside its digits (UI4-3); only text values may wrap anywhere.
const valueWrap = (v) => (isNumeric(v) ? "whitespace-nowrap" : "[overflow-wrap:anywhere]");

/** A headline number with its label: one style for every module's figure row. */
export function Figure({ label, value, note, tone, title, size = "lg", info }) {
  return (
    <div className="min-w-0" title={title} data-metric="">
      <p className={cn("font-bold leading-tight tracking-tight tabular-nums", FIGURE_SIZE[size], size === "lg" && valueWrap(value), FIGURE_TONE[tone] || "text-white")}><CountUp value={value} /></p>
      <p className="mt-1 flex items-center gap-1 text-sm text-white/70">{label}{info !== false && <InfoTip label={typeof label === "string" ? label : undefined} text={info || undefined} />}</p>
      {note && <p className="text-xs text-white/45">{note}</p>}
    </div>
  );
}

/** A small stat card. `tone` is a figure tone ("warn" means amber) or a text class. */
export function Tile({ label, value, sub, tone, info }) {
  const cls = tone === "warn" ? FIGURE_TONE.amber : FIGURE_TONE[tone] || tone || "";
  // "PHP 207,500,000": the currency code goes small and the number never breaks between digits (PLAT-18)
  const money = typeof value === "string" ? value.match(/^([A-Z]{3})\s(-?[\d,.]+[KMB]?)$/) : null;
  return (
    <div className="card p-4" data-metric="">
      <p className="flex items-center gap-1 text-xs text-white/50">{label}{info !== false && <InfoTip label={typeof label === "string" ? label : undefined} text={info || undefined} size={13} />}</p>
      <p className={cn("mt-1 text-[1.3rem] font-bold tabular-nums sm:text-[1.4rem]", valueWrap(value), cls)}>{money ? <><span className="text-[0.62em] font-semibold opacity-60">{money[1]}</span> <span className="whitespace-nowrap"><CountUp value={money[2]} /></span></> : <CountUp value={value} />}</p>
      {sub && <p className="mt-0.5 text-xs text-white/40">{sub}</p>}
    </div>
  );
}

export function Card({ title, actions, children, className }) {
  return (
    <section className={cn("card p-5", className)}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          {title && <h2 className="card-title flex items-center gap-1.5">{title}{typeof title === "string" && <InfoTip label={title} size={15} />}</h2>}
          {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
        </div>
      )}
      {children}
    </section>
  );
}

export const Money = ({ minor, currency }) => <span className="tabular-nums">{fmtMoney(minor, currency)}</span>;

/** Searchable SKU picker with live availability and list price (INV-02). */
export function SkuPicker({ value, onChange, companyId, currency = "PHP", label: fieldLabel = "SKU", path = "/catalog" }) {
  // `path`: operations pages read /inventory/parts (inventory access, no sales list price) instead of the sales /catalog
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  useEffect(() => {
    if (!open) return undefined;
    let live = true; // a slower, older search must not overwrite the newer one's results
    const t = setTimeout(() => {
      api.get(path, { params: { q, company_id: companyId, currency } })
        .then((r) => live && setItems(r.data.items)).catch(() => live && setItems([]));
    }, 180);
    return () => { live = false; clearTimeout(t); };
  }, [q, open, companyId, currency, path]);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button type="button" aria-label={fieldLabel}
          className="flex w-full items-center justify-between gap-2 rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-left text-sm">
          <span className={value ? "text-white" : "text-white/50"}>{value || "Search part number or description"}</span>
          <ChevronsUpDown size={14} className="shrink-0 text-white/40" />
        </button>
      </PopoverTrigger>
      <PopoverContent className="w-[min(92vw,460px)] border-white/10 bg-ink-800 p-0" align="start">
        <Command shouldFilter={false} className="bg-transparent">
          <CommandInput placeholder="Search SKU or description" value={q} onValueChange={setQ} />
          <CommandList>
            <CommandEmpty>No matching parts.</CommandEmpty>
            <CommandGroup>
              {items.map((it) => (
                <CommandItem key={it.sku} value={it.sku} onSelect={() => { onChange(it); setOpen(false); }}
                  className="flex items-start gap-2 py-2">
                  <Check size={14} className={cn("mt-0.5", value === it.sku ? "opacity-100" : "opacity-0")} />
                  <div className="min-w-0 flex-1">
                    <p className="font-mono text-xs text-white">{it.sku}</p>
                    <p className="truncate text-xs text-white/50">{it.description}</p>
                  </div>
                  <div className="text-right text-xs">
                    <p className={it.available > 0 ? "text-emerald-300" : "text-amber-300"}>{it.available} in stock</p>
                    {it.list_price_minor != null && <p className="text-white/40">{fmtMoney(it.list_price_minor, currency)}</p>}
                  </div>
                </CommandItem>
              ))}
            </CommandGroup>
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

/**
 * Customer picker that searches on the server as you type (the customer list is too long to load whole).
 * value is the customer code; onChange receives the chosen customer row.
 */
const rowsOf = (d) => (Array.isArray(d) ? d : d?.items || []);  // some endpoints answer with a bare list

export function CustomerPicker({ value, onChange, label: fieldLabel = "Customer", disabled, placeholder = "Search customer name or code",
  path = "/customers", params }) {
  // `path`/`params`: Finance searches /accounting/customers (its own access) instead of the sales customer list
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  const [picked, setPicked] = useState(null);
  const [active, setActive] = useState("");  // highlighted row, reset to the first match so Enter picks it
  useEffect(() => { setActive(items[0]?.code || ""); }, [items]);
  useEffect(() => {
    if (!value) { setPicked(null); return; }
    if (picked?.code === value) return;
    api.get(path, { params: { ...params, q: value, limit: 10 } })
      .then((r) => setPicked(rowsOf(r.data).find((c) => c.code === value) || { code: value, name: value }))
      .catch(() => setPicked({ code: value, name: value }));
  }, [value]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    const t = setTimeout(() => {
      api.get(path, { params: { ...params, q: q || undefined, limit: 25 } })
        .then((r) => live && setItems(rowsOf(r.data))).catch(() => live && setItems([]));
    }, 250);
    return () => { live = false; clearTimeout(t); };
  }, [q, open]); // eslint-disable-line react-hooks/exhaustive-deps -- path and params are fixed per picker
  const shown = picked && picked.code === value ? `${picked.name}${picked.name !== picked.code ? ` (${picked.code})` : ""}` : "";
  return (
    <div>
      <p className="mb-1.5 text-xs font-medium text-white/60">{fieldLabel}</p>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <button type="button" aria-label={fieldLabel} disabled={disabled}
            className="flex w-full items-center justify-between gap-2 rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-left text-sm disabled:opacity-60">
            <span className={cn("truncate", shown ? "text-white" : "text-white/50")}>{shown || placeholder}</span>
            <ChevronsUpDown size={14} className="shrink-0 text-white/40" />
          </button>
        </PopoverTrigger>
        <PopoverContent className="w-[min(92vw,420px)] border-white/10 bg-ink-800 p-0" align="start">
          <Command shouldFilter={false} value={active} onValueChange={setActive} className="bg-transparent">
            <CommandInput placeholder={placeholder} value={q} onValueChange={setQ} />
            <CommandList>
              <CommandEmpty>No matching customers.</CommandEmpty>
              <CommandGroup>
                {items.map((c) => (
                  <CommandItem key={c.code} value={c.code} onSelect={() => { setPicked(c); onChange(c); setOpen(false); }}
                    className="flex items-center gap-2 py-2">
                    <Check size={14} className={value === c.code ? "opacity-100" : "opacity-0"} />
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm text-white">{c.name}</p>
                      <p className="text-xs text-white/45">{c.code}{c.country ? ` · ${c.country}` : ""}</p>
                    </div>
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </div>
  );
}

export function FileLink({ file }) {
  if (!file?.id) return null;
  const href = fileUrl(file.id);
  return (
    <a href={href} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-jb-soft hover:underline">
      <Paperclip size={13} /> {file.name}
    </a>
  );
}

export function FileInput({ label: fieldLabel, onChange, required, accept = ".pdf,image/*,.xlsx,.docx" }) {
  return (
    <label className="block text-xs font-medium text-white/60">
      {fieldLabel}
      <input type="file" required={required} accept={accept} onChange={(e) => onChange(e.target.files?.[0] || null)}
        className="mt-1.5 block w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2 text-sm text-white/80 file:mr-3 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-1 file:text-white" />
    </label>
  );
}

/** "1,234.50" -> 123450. A decimal comma ("52,00") is refused (NaN, so the form or the server says it is not a
 *  number) instead of being read as 5200. */
export const toMinor = (v) => {
  const t = String(v ?? "").trim();
  if (/,\d{1,2}$/.test(t) && !/\./.test(t)) return NaN;
  return Math.round(parseFloat(t.replace(/,/g, "")) * 100);
};
export const fromMinor = (m) => (m == null ? "" : (m / 100).toFixed(2));

/** Multi-line text field matching Input's look. */
export function TextArea({ label: fieldLabel, id, rows = 5, className, ...props }) {
  const fid = id || `ta-${fieldLabel || "text"}`.replace(/\W+/g, "-");
  return (
    <div className={cn("space-y-1.5", className)}>
      {fieldLabel && <label htmlFor={fid} className="text-xs font-semibold text-white/60">{fieldLabel}</label>}
      <textarea id={fid} rows={rows} {...props}
        className="w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2.5 text-sm text-white placeholder:text-white/30 focus:border-jb focus:outline-none" />
    </div>
  );
}
