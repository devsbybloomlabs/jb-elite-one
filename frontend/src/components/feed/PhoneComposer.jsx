/**
 * Full-screen post composer for the phone (Squadzip reference in the JB brand): Back and Post in the top bar, an amber
 * banner when offline, the story or report picker and the audience as compact dropdowns, a settings gear, then the
 * report's fields with ziptag pickers (company, person) and checkbox groups that become #ziptags. Posting goes through
 * the offline outbox (`sendOrQueue`), photos and the device location included, exactly like the desktop composer.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Building2, CalendarDays, Check, ChevronDown, ChevronLeft, ImagePlus, Lock, MapPin, Pencil, Settings, UserRound, WifiOff, X } from "lucide-react";
import { toast } from "sonner";
import { errorText } from "@/lib/api";
import { useLocationGate } from "@/components/attendance/LocationHelp";
import { postLabel, postLocal } from "@/components/feed/PendingPost";
import { sendOrQueue, useOnline } from "@/lib/offline";
import { cue } from "@/lib/haptics";
import { useScrollLock } from "@/lib/scrollLock";
import { Avatar } from "@/components/feed/StoryCard";
import { hashAt, useTagSearch } from "@/components/feed/Composer";
import { missingLine, templateMissing } from "@/components/feed/templateCheck";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/shadcn/popover";

const AUDIENCE = [
  { value: "everyone", label: "Everyone" },
  { value: "team", label: "My department" },
  { value: "private", label: "Only me and tagged" },
];

/** A compact dropdown: an icon, the current label and a chevron over a native select (the phone's own picker). */
function Drop({ icon: Icon, value, onChange, children, label }) {
  return (
    <label className="relative flex min-w-0 flex-1 items-center justify-center gap-1.5 px-3 py-3 text-[15px] font-semibold text-white active:bg-white/[0.06]">
      <Icon size={15} aria-hidden className="shrink-0 text-white/70" />
      <span className="truncate">{label}</span>
      <ChevronDown size={14} aria-hidden className="shrink-0 text-white/55" />
      <select value={value} onChange={onChange} aria-label={label} className="absolute inset-0 h-full w-full cursor-pointer opacity-0 [&>option]:bg-ink-800 [&>option]:text-white">
        {children}
      </select>
    </label>
  );
}

/** One field on the form: a grey band with the label, then the answer underneath. */
function Band({ children, hint }) {
  return <p className="rounded-md bg-ink-600 px-3 py-2 text-[14px] font-medium text-white">{children}{hint && <span className="font-normal text-white/60"> {hint}</span>}</p>;
}

/** A ziptag picker: one chosen tag shown as a JB-blue ziptag, or a search box that lists matches as you type. */
function ZipPicker({ type, value, onChange, placeholder, icon: Icon, multi, allowTyped = true }) {
  const [q, setQ] = useState("");
  const items = useTagSearch(q, type);
  const chosen = multi ? value : value ? [value] : [];
  const labelOf = (v) => (typeof v === "string" ? v : v.label);
  const add = (item) => {
    const label = (typeof item === "string" ? item : item.label).trim();
    if (!label) return;
    onChange(multi ? [...new Set([...(value || []), label])] : item);
    setQ("");
  };
  return (
    <div className="mt-2 pl-1">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        {chosen.map((v) => (
          <span key={labelOf(v)} className="inline-flex items-center gap-1 text-[15px] font-semibold text-jb-soft">
            <Icon size={15} aria-hidden /> {labelOf(v).replace(/\s+/g, "_")}
            <button type="button" aria-label={`Remove ${labelOf(v)}`} onClick={() => onChange(multi ? value.filter((x) => x !== v) : null)}
                    className="grid h-6 w-6 place-items-center rounded-full text-white/55 active:bg-white/10"><X size={13} /></button>
          </span>
        ))}
        {(multi || !value) && (
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder={placeholder} aria-label={placeholder}
                 onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); if (items[0]) add(items[0]); else if (allowTyped) add(q); } }}
                 className="min-w-[8rem] flex-1 bg-transparent py-1.5 text-[16px] text-white placeholder:text-white/40 focus:outline-none" />
        )}
      </div>
      {q.trim().length >= 2 && (
        <ul role="listbox" className="mt-1 overflow-hidden rounded-2xl bg-ink-700">
          {items.map((t) => (
            <li key={t.slug}><button type="button" role="option" aria-selected="false" onClick={() => add(t)}
              className="flex w-full items-center gap-2 px-3.5 py-3 text-left text-[15px] text-white active:bg-white/10"><Icon size={15} className="text-white/55" aria-hidden /> {t.label}</button></li>
          ))}
          {allowTyped && <li><button type="button" onClick={() => add(q)} className="w-full px-3.5 py-3 text-left text-[14px] text-white/60 active:bg-white/10">Use "{q.trim()}" as typed</button></li>}
          {!allowTyped && !items.length && <li className="px-3.5 py-3 text-[14px] text-white/55">No match. Pick a company from the list.</li>}
        </ul>
      )}
    </div>
  );
}

function Checks({ options, value, onChange }) {
  return (
    <ul className="mt-2 grid gap-1">
      {options.map((o) => {
        const on = value.includes(o.tag);
        return (
          <li key={o.tag}>
            <button type="button" role="checkbox" aria-checked={on} onClick={() => onChange(on ? value.filter((x) => x !== o.tag) : [...value, o.tag])}
                    className="flex w-full items-center gap-3 rounded-xl px-1 py-2.5 text-left active:bg-white/[0.06]">
              <span className={`grid h-6 w-6 shrink-0 place-items-center rounded-md transition ${on ? "bg-jb text-black" : "bg-white/[0.1] text-transparent"}`}><Check size={15} strokeWidth={3} /></span>
              <span className="text-[16px] font-medium text-white"><span className="text-white/55">#</span>{o.label}</span>
            </button>
          </li>
        );
      })}
    </ul>
  );
}

export default function PhoneComposer({ open, onClose, user, templates, initialTemplate = "", onPosted }) {
  const online = useOnline();
  const [body, setBody] = useState("");
  const [caret, setCaret] = useState(0);
  const [templateKey, setTemplateKey] = useState(initialTemplate);
  const [answers, setAnswers] = useState({});
  const [company, setCompany] = useState(null);
  const [photos, setPhotos] = useState([]);
  const [events, setEvents] = useState([]);  // P23 event ziptags
  const [useLocation, setUseLocation] = useState(true);
  const [audience, setAudience] = useState("everyone");
  const [busy, setBusy] = useState(false);
  const [gate, gateUi] = useLocationGate();
  const fileRef = useRef(null);
  const textRef = useRef(null);
  const template = useMemo(() => templates.find((t) => t.key === templateKey), [templates, templateKey]);
  const hashQ = hashAt(body, caret);
  const suggestions = useTagSearch(hashQ, "activity");

  useEffect(() => { if (open) setTemplateKey(initialTemplate); }, [open, initialTemplate]);
  useScrollLock(open);

  const reset = () => { setBody(""); setAnswers({}); setTemplateKey(""); setPhotos([]); setCompany(null); setEvents([]); };
  const untagged = !!body.trim() && !template && !company && !events.length && !/(^|\s)#[A-Za-z]/.test(body);
  const hasContent = !!(body.trim() || photos.length || company || Object.values(answers).some((v) => (Array.isArray(v) ? v.length : String(v || "").trim())));
  const companyMissing = !!template?.fields.some((f) => f.type === "company" && f.required) && !company;
  const missing = templateMissing(template, { answers, company, photos });
  const images = photos.filter((p) => (p.type || "").startsWith("image/")).length;
  const [discarding, setDiscarding] = useState(false);
  const discard = () => { setDiscarding(false); reset(); onClose(); };
  const back = () => { if (hasContent) setDiscarding(true); else discard(); };
  const set = (k, v) => setAnswers((a) => ({ ...a, [k]: v }));

  const insertTag = (label) => {
    const before = body.slice(0, caret).replace(/#([A-Za-z0-9_]*)$/, `#${label} `);
    setBody(before + body.slice(caret));
    setCaret(before.length);
    requestAnimationFrame(() => { textRef.current?.focus(); textRef.current?.setSelectionRange(before.length, before.length); });
  };

  const submit = async () => {
    if (!hasContent || busy || companyMissing) return;
    if (missing.length) { toast.error(missingLine(missing)); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      if (body.trim()) fd.append("body", body.trim());
      if (template) { fd.append("template_key", template.key); fd.append("answers", JSON.stringify({ ...answers })); }
      if (company) fd.append("customer_code", company.slug.replace(/^company:/, ""));
      if (events.length) fd.append("events", JSON.stringify(events));
      fd.append("visibility", audience);
      fd.append("via", /Android/i.test(navigator.userAgent) ? "android" : /iPhone|iPad|iPod/i.test(navigator.userAgent) ? "ios" : "web");
      photos.forEach((p) => fd.append("photos", p));
      if (useLocation) {
        const g = await gate({ skipLabel: "Post without location", subject: "You switched Location on for this post." });
        if (g === null) { setBusy(false); return; }
        if (g !== "skip") { fd.append("lat", g.lat); fd.append("lng", g.lng); fd.append("accuracy_m", g.accuracy_m); }
      }
      const r = await sendOrQueue({ label: postLabel({ body, template, photos }), path: "/activity/stories", form: fd, kind: "post",
        local: postLocal({ user, body, template, answers, audience, company }) });
      if (r.queued) toast.message("Saved offline. It will post when you are back online.");
      else { onPosted?.(r.data); cue("sent"); toast.success("Posted"); }
      reset();
      onClose();
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  if (!open) return null;
  const fields = (template?.fields || []);
  return createPortal(
    <div role="dialog" aria-modal="true" aria-label="New post" data-testid="phone-composer"
         className="fixed inset-0 z-[70] flex flex-col bg-ink-900 text-white [animation:composer-up_0.26s_cubic-bezier(0.22,1,0.36,1)_both] motion-reduce:animate-none">
      <header className="flex items-center justify-between bg-ink-800 px-2 pb-1 pt-[max(0.5rem,env(safe-area-inset-top))]">
        <button type="button" onClick={back} className="flex items-center gap-0.5 rounded-full py-2 pl-1 pr-3 text-[17px] text-white active:bg-white/10"><ChevronLeft size={24} aria-hidden /> Back</button>
        <button type="button" onClick={submit} disabled={busy || !hasContent || companyMissing || missing.length > 0}
                className="rounded-full px-4 py-2 text-[17px] font-bold text-jb-soft transition active:bg-white/10 disabled:text-white/35">{busy ? "Posting" : "Post"}</button>
      </header>
      {discarding && (
        <div role="alertdialog" aria-label="Discard this post?" className="flex items-center gap-2 bg-ink-700 px-4 py-3" data-testid="composer-discard">
          <p className="flex-1 text-[15px] font-semibold">Discard this post?</p>
          <button type="button" onClick={() => setDiscarding(false)} className="min-h-11 rounded-full px-4 text-[15px] text-white/80 active:bg-white/10">Keep editing</button>
          <button type="button" onClick={discard} className="min-h-11 rounded-full bg-red-500/15 px-4 text-[15px] font-semibold text-red-300 active:bg-red-500/25">Discard</button>
        </div>
      )}
      {!online && (
        <p role="status" className="flex items-start gap-2.5 bg-amber-400 px-4 py-3 text-[14.5px] font-medium leading-snug text-black">
          <WifiOff size={18} className="mt-0.5 shrink-0" aria-hidden />
          You are offline, but you can still post. It will send when you are back online. For a more accurate location, turn on Wi-Fi.
        </p>
      )}
      <div className="flex items-stretch bg-ink-800">
        <Drop icon={Pencil} value={templateKey} label={template?.label || "Story"} onChange={(e) => { setTemplateKey(e.target.value); setAnswers({}); }}>
          <option value="">Story</option>
          {templates.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
        </Drop>
        <span aria-hidden className="my-2 w-px bg-white/10" />
        <Drop icon={Lock} value={audience} label={AUDIENCE.find((a) => a.value === audience).label} onChange={(e) => setAudience(e.target.value)}>
          {AUDIENCE.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
        </Drop>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-8">
        <div className="flex justify-end pt-2">
          <Popover>
            <PopoverTrigger asChild>
              <button type="button" aria-label="Post settings" className="grid h-10 w-10 place-items-center rounded-full text-white active:bg-white/10"><Settings size={21} /></button>
            </PopoverTrigger>
            <PopoverContent align="end" className="z-[80] w-64 rounded-2xl border-0 bg-ink-700 p-2 shadow-2xl"> {/* taste-skill-ignore: floating menu */}
              <button type="button" role="switch" aria-checked={useLocation} onClick={() => setUseLocation((v) => !v)}
                      className="flex w-full items-center justify-between gap-3 rounded-xl px-3 py-2.5 text-left text-[15px] text-white active:bg-white/10">
                <span className="flex items-center gap-2"><MapPin size={16} aria-hidden /> Add my location</span>
                <span className={`relative h-[26px] w-[44px] rounded-full transition ${useLocation ? "bg-jb" : "bg-white/20"}`}>
                  <span className={`absolute top-[3px] h-5 w-5 rounded-full bg-panel shadow transition-transform ${useLocation ? "translate-x-[21px]" : "translate-x-[3px]"}`} />
                </span>
              </button>
            </PopoverContent>
          </Popover>
        </div>

        <div className="flex gap-3">
          <Avatar name={user?.name} size={40} userId={user?.id} />
          <div className="min-w-0 flex-1 pt-1">
            {template && <p className="text-[16px] font-semibold text-jb-soft">#{template.tag}</p>}
            <div className="relative">
              <label htmlFor="phone-composer-body" className="sr-only">What's happening?</label>
              <textarea id="phone-composer-body" ref={textRef} value={body} rows={template ? 2 : 5} autoFocus={!template}
                        onChange={(e) => { setBody(e.target.value); setCaret(e.target.selectionStart); }} onSelect={(e) => setCaret(e.target.selectionStart)}
                        placeholder={template ? "Add a note (optional)" : "What's happening? Type # to add a ziptag"}
                        className="mt-1 w-full resize-none bg-transparent text-[17px] leading-relaxed text-white placeholder:text-white/40 focus:outline-none" />
              {hashQ !== null && suggestions.length > 0 && (
                <ul role="listbox" aria-label="Ziptags" className="mb-2 overflow-hidden rounded-2xl bg-ink-700">
                  {suggestions.map((t) => (
                    <li key={t.slug}><button type="button" role="option" aria-selected="false" onMouseDown={(e) => { e.preventDefault(); insertTag(t.label); }}
                      className="w-full px-3.5 py-3 text-left text-[15px] text-jb-soft active:bg-white/10">#{t.label}</button></li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>

        {template && (
          <div className="mt-4 grid gap-5">
            {fields.map((f) => {
              if (f.type === "company") {
                return (<div key={f.key}><Band hint={f.required ? "(required)" : "(use company ziptag)"}>{f.label === "Company" ? "Company Name" : f.label}</Band>
                  <ZipPicker type="company" value={company} onChange={setCompany} placeholder="Search a company" icon={Building2} allowTyped={false} /></div>);
              }
              if (f.type === "photo") {
                const need = f.min || 1;
                return (<div key={f.key}><Band hint="(required)">{f.label}</Band>
                  <p className={`mt-2 text-[15px] ${images >= need ? "text-white/70" : "text-amber-300"}`}>{images}/{need} photo{need === 1 ? "" : "s"} added. Tap Photo below.</p></div>);
              }
              if (f.type === "checkbox_group") {
                return (<div key={f.key}><Band>{f.label}</Band><Checks options={f.options} value={answers[f.key] || []} onChange={(v) => set(f.key, v)} /></div>);
              }
              if (f.key === "contacts") {
                const names = (answers[f.key] || "").split(",").map((s) => s.trim()).filter(Boolean);
                return (<div key={f.key}><Band hint="(use person ziptag)">Contact Name</Band>
                  <ZipPicker type="person" multi value={names} onChange={(v) => set(f.key, v.join(", "))} placeholder="Search a person" icon={UserRound} /></div>);
              }
              return (
                <div key={f.key}><Band hint={f.required ? "(required)" : undefined}>{f.label}</Band>
                  {f.long
                    ? <textarea value={answers[f.key] || ""} onChange={(e) => set(f.key, e.target.value)} rows={4} aria-label={f.label}
                                className="mt-2 w-full resize-none rounded-xl bg-white/[0.06] px-3 py-2.5 text-[16px] text-white focus:outline-none focus:ring-2 focus:ring-jb" />
                    : <input value={answers[f.key] || ""} onChange={(e) => set(f.key, e.target.value)} aria-label={f.label}
                             className="mt-2 w-full rounded-xl bg-white/[0.06] px-3 py-2.5 text-[16px] text-white focus:outline-none focus:ring-2 focus:ring-jb" />}
                </div>
              );
            })}
          </div>
        )}

        {!template && (
          <div className="mt-4"><Band hint="(optional)">Event</Band>
            <ZipPicker type="event" multi value={events} onChange={(v) => setEvents(v.slice(0, 5))} placeholder="e.g. Semicon Expo 2026" icon={CalendarDays} /></div>
        )}
        {untagged && <p className="mt-3 text-[14px] text-white/60" data-testid="ziptag-nudge">Add a ziptag so this files in the right place: type # for an activity, or add an event.</p>}
        {template && missing.length > 0 && <p className="mt-4 text-[14px] text-amber-300" role="status" data-testid="template-missing">{missingLine(missing)}</p>}
        {photos.length > 0 && (
          <ul className="mt-5 flex flex-wrap gap-2">
            {photos.map((p, i) => (
              <li key={`${p.name}-${i}`} className="inline-flex items-center gap-1 rounded-full bg-white/[0.08] py-1 pl-3 pr-1 text-[13px] text-white/85">
                <span className="max-w-[10rem] truncate">{p.name}</span>
                <button type="button" aria-label={`Remove ${p.name}`} onClick={() => setPhotos((xs) => xs.filter((_, j) => j !== i))} className="grid h-7 w-7 place-items-center rounded-full active:bg-white/10"><X size={13} /></button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <footer className="flex items-center gap-2 bg-ink-800 px-3 pb-[max(0.5rem,env(safe-area-inset-bottom))] pt-2">
        <button type="button" onClick={() => fileRef.current?.click()} className="inline-flex items-center gap-2 rounded-full px-3.5 py-2.5 text-[15px] font-semibold text-jb-soft active:bg-white/10">
          <ImagePlus size={20} aria-hidden /> Photo
        </button>
        <input ref={fileRef} type="file" accept="image/*,application/pdf" multiple hidden
               onChange={(e) => { setPhotos((xs) => [...xs, ...Array.from(e.target.files || [])].slice(0, 6)); e.target.value = ""; }} />
        <span className={`ml-auto flex items-center gap-1.5 text-[13px] ${useLocation ? "text-white/70" : "text-white/40"}`}><MapPin size={14} aria-hidden /> {useLocation ? "Location on" : "Location off"}</span>
      </footer>
      {gateUi}
    </div>,
    document.body,
  );
}
