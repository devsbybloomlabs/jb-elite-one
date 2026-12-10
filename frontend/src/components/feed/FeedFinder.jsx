/**
 * Find in feed (P22, Home Base). One line in plain words ("anything about /Marina from %last week") fills the filter
 * fields below it: customer, person, type, tag, from, to and words. Every field can also be set by hand, and the feed
 * follows the fields. `/` names a customer, `@` a person, `#` a tag and `%` a date range; plain words work too. The
 * server (`POST /activity/feed/interpret`) only names customers, people and tags in posts this person can already see.
 */
import { useEffect, useRef, useState } from "react";
import { Check, ChevronsUpDown, Search, Sparkles, X } from "lucide-react";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Button, Input } from "@/components/ui";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/shadcn/command";
import { cn } from "@/lib/utils";

export const EMPTY_FIND = { customer: null, actor: null, tag: null, kinds: [], date_from: "", date_to: "", q: "" };

/** The feed's query params for these fields (only the ones that are set). */
export function findParams(f) {
  if (!f) return {};
  const p = {
    customer: f.customer?.code, actor: f.actor?.id, tag: f.tag?.slug, kind: f.kinds?.length ? f.kinds.join(",") : undefined,
    date_from: f.date_from || undefined, date_to: f.date_to || undefined, q: (f.q || "").trim() || undefined,
  };
  return Object.fromEntries(Object.entries(p).filter(([, v]) => v));
}

export const findActive = (f) => Object.keys(findParams(f)).length > 0;

const LOOK = {
  customer: { label: "Customer", empty: "No customer in posts you can see matches.", key: (r) => r.code, text: (r) => r.name, sub: (r) => r.code },
  person: { label: "Person", empty: "Nobody who posted matches.", key: (r) => r.id, text: (r) => r.name },
  tag: { label: "Tag", empty: "No tag matches.", key: (r) => r.slug, text: (r) => `#${r.label}` },
};

/** A picker over the people, customers or tags in posts this person can see (GET /activity/feed/lookup). */
function LookupPicker({ field, value, onChange, testid }) {
  const cfg = LOOK[field];
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");
  const [items, setItems] = useState([]);
  useEffect(() => {
    if (!open) return undefined;
    let live = true;
    const t = setTimeout(() => {
      api.get("/activity/feed/lookup", { params: { field, q } }).then((r) => live && setItems(r.data.items)).catch(() => live && setItems([]));
    }, 200);
    return () => { live = false; clearTimeout(t); };
  }, [open, q, field]);
  return (
    <div className="min-w-0">
      <p className="mb-1.5 text-xs font-medium text-white/60">{cfg.label}</p>
      <div className="flex items-center gap-1">
        <Popover open={open} onOpenChange={setOpen}>
          <PopoverTrigger asChild>
            <button type="button" aria-label={cfg.label} data-testid={testid}
              className="flex min-h-11 w-full min-w-0 items-center justify-between gap-2 rounded-xl border border-white/10 bg-ink-900 px-3 py-2 text-left text-sm">
              <span className={cn("truncate", value ? "text-white" : "text-white/45")}>{value ? cfg.text(value) : "Any"}</span>
              <ChevronsUpDown size={14} aria-hidden className="shrink-0 text-white/40" />
            </button>
          </PopoverTrigger>
          <PopoverContent className="w-[min(92vw,360px)] p-0" align="start">
            <Command shouldFilter={false}>
              <CommandInput placeholder={`Search ${cfg.label.toLowerCase()}`} value={q} onValueChange={setQ} />
              <CommandList>
                <CommandEmpty>{cfg.empty}</CommandEmpty>
                <CommandGroup>
                  {items.map((r) => (
                    <CommandItem key={cfg.key(r)} value={cfg.key(r)} onSelect={() => { onChange(r); setOpen(false); }} className="flex items-center gap-2 py-2">
                      <Check size={14} aria-hidden className={value && cfg.key(value) === cfg.key(r) ? "opacity-100" : "opacity-0"} />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm text-white">{cfg.text(r)}</span>
                        {cfg.sub && <span className="block text-xs text-white/45">{cfg.sub(r)}</span>}
                      </span>
                    </CommandItem>
                  ))}
                </CommandGroup>
              </CommandList>
            </Command>
          </PopoverContent>
        </Popover>
        {value && (
          <button type="button" onClick={() => onChange(null)} aria-label={`Clear ${cfg.label.toLowerCase()}`}
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-white/55 hover:bg-white/[0.06] hover:text-white">
            <X size={15} aria-hidden />
          </button>
        )}
      </div>
    </div>
  );
}

/** The Find button for the feed's filter row. */
export function FindToggle({ open, active, onClick }) {
  return (
    <button type="button" onClick={onClick} aria-expanded={open} data-testid="feed-find-toggle"
      className={cn("inline-flex min-h-9 shrink-0 items-center gap-1.5 rounded-full px-3.5 text-[14px] font-semibold transition active:scale-[0.97]",
        active ? "bg-jb text-black" : "text-jb-soft hover:bg-white/[0.06]")}>
      <Search size={15} aria-hidden /> {active ? "Filtered" : "Find"}
    </button>
  );
}

export default function FeedFinder({ value, onChange, onClose }) {
  const f = value || EMPTY_FIND;
  const set = (patch) => onChange({ ...f, ...patch });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState(null);  // { summary, unmatched }
  const kinds = useApi("/activity/feed/kinds").data?.items || [];
  const input = useRef(null);
  useEffect(() => { input.current?.focus({ preventScroll: true }); }, []);

  const interpret = async (e) => {
    e?.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    try {
      const r = await api.post("/activity/feed/interpret", { text });
      const x = r.data.filters;
      onChange({ customer: x.customer, actor: x.actor, tag: x.tag, kinds: x.kinds || [], date_from: x.date_from || "",
        date_to: x.date_to || "", q: x.q || "" });
      setNote({ summary: r.data.summary, unmatched: r.data.unmatched || [] });
    } catch (err) {
      setNote({ error: errorText(err) });
    } finally {
      setBusy(false);
    }
  };
  const clear = () => { onChange(EMPTY_FIND); setText(""); setNote(null); input.current?.focus(); };
  const toggleKind = (k) => set({ kinds: f.kinds.includes(k) ? f.kinds.filter((x) => x !== k) : [...f.kinds, k] });

  return (
    <section aria-label="Find in feed" data-testid="feed-finder" className="rounded-[20px] bg-ink-800 p-4">
      <form onSubmit={interpret} className="flex items-center gap-2">
        <label className="flex min-h-12 min-w-0 flex-1 items-center gap-2 rounded-full bg-ink-900 pl-4 pr-1 ring-1 ring-white/10 focus-within:ring-jb">
          <Sparkles size={16} aria-hidden className="shrink-0 text-jb-soft" />
          <span className="sr-only">Find in feed</span>
          <input ref={input} value={text} onChange={(e) => setText(e.target.value)} data-testid="feed-find-input" enterKeyHint="search"
            placeholder='Try "anything about /Marina from %last week"' maxLength={300}
            className="min-w-0 flex-1 bg-transparent py-2 text-[15px] text-white outline-none placeholder:text-white/35" />
          <Button type="submit" busy={busy} disabled={!text.trim()} data-testid="feed-find-go" className="h-10 rounded-full px-4">
            Find
          </Button>
        </label>
        {onClose && (
          <button type="button" onClick={onClose} aria-label="Close Find in feed"
            className="grid h-11 w-11 shrink-0 place-items-center rounded-full text-white/60 hover:bg-white/[0.06] hover:text-white">
            <X size={17} aria-hidden />
          </button>
        )}
      </form>
      <p className="mt-2 px-1 text-[13px] leading-snug text-white/55">
        Plain words work. Shortcuts: <b className="text-white/75">/</b> customer, <b className="text-white/75">@</b> person,{" "}
        <b className="text-white/75">#</b> tag, <b className="text-white/75">%</b> dates (last week, Dec 1 to Dec 8, since Monday).
      </p>
      {note && (
        <p role="status" data-testid="feed-find-summary" className={cn("mt-3 px-1 text-[14px]", note.error ? "text-red-300" : "text-white")}>
          {note.error || note.summary}
          {note.unmatched?.length > 0 && <span className="text-amber-300"> · Not found: {note.unmatched.join(", ")}</span>}
        </p>
      )}

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <LookupPicker field="customer" value={f.customer} onChange={(v) => set({ customer: v })} testid="find-customer" />
        <LookupPicker field="person" value={f.actor} onChange={(v) => set({ actor: v })} testid="find-person" />
        <LookupPicker field="tag" value={f.tag} onChange={(v) => set({ tag: v })} testid="find-tag" />
        <Input label="From" type="date" value={f.date_from} max={f.date_to || undefined} onChange={(e) => set({ date_from: e.target.value })} data-testid="find-from" />
        <Input label="To" type="date" value={f.date_to} min={f.date_from || undefined} onChange={(e) => set({ date_to: e.target.value })} data-testid="find-to" />
        <Input label="Words" value={f.q} maxLength={80} placeholder="Any" onChange={(e) => set({ q: e.target.value })} data-testid="find-words" />
      </div>
      <div className="mt-3">
        <p className="mb-1.5 text-xs font-medium text-white/60">Type</p>
        <div role="group" aria-label="Type" className="flex flex-wrap gap-1.5">
          {kinds.map((k) => {
            const on = f.kinds.includes(k.value);
            return (
              <button key={k.value} type="button" aria-pressed={on} onClick={() => toggleKind(k.value)} data-testid={`find-kind-${k.value}`}
                className={cn("min-h-9 rounded-full px-3 text-[13px] font-semibold transition active:scale-[0.97]",
                  on ? "bg-jb text-black" : "bg-white/[0.06] text-white/75 hover:bg-white/[0.1] hover:text-white")}>
                {k.label}
              </button>
            );
          })}
        </div>
      </div>
      {findActive(f) && (
        <div className="mt-4 flex justify-end">
          <Button variant="ghost" onClick={clear} data-testid="feed-find-clear">Clear all</Button>
        </div>
      )}
    </section>
  );
}
