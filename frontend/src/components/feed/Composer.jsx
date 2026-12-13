/**
 * "What's happening?" composer (P11): a free story or a two-minute report from a template, with a company, #ziptags,
 * photos, the device's location and an audience. Posting sends an Idempotency-Key so a double click posts once.
 */
import { useEffect, useMemo, useRef, useState } from "react";
import { Building2, CalendarDays, ClipboardList, ImagePlus, MapPin, X } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useLocationGate } from "@/components/attendance/LocationHelp";
import { useApi, useDebounced } from "@/lib/useApi";
import { Avatar } from "@/components/feed/StoryCard";
import { postLabel, postLocal } from "@/components/feed/PendingPost";
import { sendOrQueue } from "@/lib/offline";
import { cue } from "@/lib/haptics";
import NativeSelect from "@/components/ui/NativeSelect";
import { missingLine, templateMissing } from "@/components/feed/templateCheck";

const AUDIENCE = [
  { value: "everyone", label: "Everyone in my company" },
  { value: "team", label: "My department" },
  { value: "private", label: "Only me and people I tag" },
];

export function useTagSearch(q, type) {
  const dq = useDebounced(q, 200);
  const [items, setItems] = useState([]);
  useEffect(() => {
    let live = true;
    if (dq == null || (type !== "activity" && dq.trim().length < 2)) { setItems([]); return undefined; }
    api.get("/activity/tags", { params: { q: dq, type, limit: 6 } })
      .then((r) => live && setItems(r.data.items)).catch(() => live && setItems([]));
    return () => { live = false; };
  }, [dq, type]);
  return items;
}

function CompanyPicker({ value, onChange }) {
  const [q, setQ] = useState("");
  const items = useTagSearch(q, "company");
  if (value) {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.07] py-1 pl-3 pr-1 text-[14px] text-white">
        <Building2 size={14} className="text-white/55" /> {value.label}
        <button type="button" aria-label={`Remove ${value.label}`} onClick={() => onChange(null)}
                className="grid h-6 w-6 place-items-center rounded-full text-white/55 hover:bg-white/10 hover:text-white"><X size={13} /></button>
      </span>
    );
  }
  return (
    <div className="relative">
      <label htmlFor="composer-company" className="sr-only">Company</label>
      <input id="composer-company" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search a company"
             className="w-full rounded-xl bg-white/[0.06] px-3 py-2 text-[14px] text-white placeholder:text-white/35 focus:outline-none focus:ring-2 focus:ring-jb" />
      {items.length > 0 && (
        <ul role="listbox" className="absolute z-30 mt-1 max-h-64 w-full overflow-auto rounded-xl bg-ink-700 p-1 shadow-2xl" data-overlay="true"> {/* taste-skill-ignore: floating overlay */}
          {items.map((t) => (
            <li key={t.slug}>
              <button type="button" role="option" aria-selected="false" onClick={() => { onChange(t); setQ(""); }}
                      className="w-full rounded-lg px-3 py-2 text-left text-[14px] text-white hover:bg-white/10">{t.label}</button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** P23 event ziptags (a trade show, an installation and qualification, a training): pick a used one or type a new one. */
function EventPicker({ value, onChange }) {
  const [q, setQ] = useState("");
  const items = useTagSearch(q.trim().length >= 2 ? q : null, "event");
  const add = (label) => { const l = label.trim(); if (l.length >= 2 && !value.includes(l)) onChange([...value, l].slice(0, 5)); setQ(""); };
  return (
    <div className="relative">
      <div className="flex flex-wrap items-center gap-1.5">
        {value.map((v) => (
          <span key={v} className="inline-flex items-center gap-1.5 rounded-full bg-white/[0.07] py-1 pl-3 pr-1 text-[14px] text-white">
            <CalendarDays size={14} className="text-white/55" aria-hidden /> {v}
            <button type="button" aria-label={`Remove ${v}`} onClick={() => onChange(value.filter((x) => x !== v))}
                    className="grid h-6 w-6 place-items-center rounded-full text-white/55 hover:bg-white/10 hover:text-white"><X size={13} /></button>
          </span>
        ))}
        <label htmlFor="composer-event" className="sr-only">Event</label>
        <input id="composer-event" value={q} onChange={(e) => setQ(e.target.value)} maxLength={60} placeholder="Event, e.g. Semicon Expo 2026"
               onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); add(q); } }}
               className="min-w-[14rem] flex-1 rounded-xl bg-white/[0.06] px-3 py-2 text-[14px] text-white placeholder:text-white/35 focus:outline-none focus:ring-2 focus:ring-jb" />
      </div>
      {q.trim().length >= 2 && (
        <ul role="listbox" className="absolute z-30 mt-1 max-h-64 w-full overflow-auto rounded-xl bg-ink-700 p-1 shadow-2xl" data-overlay="true"> {/* taste-skill-ignore: floating overlay */}
          {items.map((t) => (
            <li key={t.slug}><button type="button" role="option" aria-selected="false" onClick={() => add(t.label)}
              className="w-full rounded-lg px-3 py-2 text-left text-[14px] text-white hover:bg-white/10">{t.label}</button></li>
          ))}
          <li><button type="button" onClick={() => add(q)} className="w-full rounded-lg px-3 py-2 text-left text-[14px] text-white/65 hover:bg-white/10">Add "{q.trim()}" as a new event</button></li>
        </ul>
      )}
    </div>
  );
}

function TemplateFields({ template, answers, setAnswers, photoCount = 0 }) {
  const set = (k, v) => setAnswers((a) => ({ ...a, [k]: v }));
  return (
    <div className="grid gap-4">
      {template.fields.filter((f) => f.type !== "company").map((f) => (
        <fieldset key={f.key}>
          <legend className="mb-1.5 text-[13px] text-white/55">{f.label}{(f.required || f.type === "photo") && <span className="text-white/40"> (required)</span>}</legend>
          {f.type === "photo" ? (
            <p className={`text-[14px] ${photoCount >= (f.min || 1) ? "text-white/70" : "text-amber-300"}`}>
              {photoCount}/{f.min || 1} photo{(f.min || 1) === 1 ? "" : "s"} added. Use Photo below to add {f.min > 1 ? "them" : "one"}.
            </p>
          ) : f.type === "checkbox_group" ? (
            <div className="flex flex-wrap gap-1.5">
              {f.options.map((o) => {
                const on = (answers[f.key] || []).includes(o.tag);
                return (
                  <button key={o.tag} type="button" aria-pressed={on}
                          onClick={() => set(f.key, on ? answers[f.key].filter((x) => x !== o.tag) : [...(answers[f.key] || []), o.tag])}
                          className={`rounded-full px-3 py-1.5 text-[14px] transition active:scale-[0.97] ${on ? "bg-jb text-black" : "bg-white/[0.07] text-white/85 hover:bg-white/[0.12]"}`}>
                    {o.label}
                  </button>
                );
              })}
            </div>
          ) : f.long ? (
            <textarea value={answers[f.key] || ""} onChange={(e) => set(f.key, e.target.value)} rows={3} aria-label={f.label}
                      className="w-full resize-y rounded-xl bg-white/[0.06] px-3 py-2 text-[15px] text-white focus:outline-none focus:ring-2 focus:ring-jb" />
          ) : (
            <input value={answers[f.key] || ""} onChange={(e) => set(f.key, e.target.value)} aria-label={f.label}
                   className="w-full rounded-xl bg-white/[0.06] px-3 py-2 text-[15px] text-white focus:outline-none focus:ring-2 focus:ring-jb" />
          )}
        </fieldset>
      ))}
    </div>
  );
}

export function hashAt(text, caret) {
  if (caret < 0) return null;  // Escape closed the suggestions until the next keystroke
  const m = /(?:^|\s)#([A-Za-z0-9_]*)$/.exec(text.slice(0, caret));
  return m ? m[1] : null;
}

export default function Composer({ user, onPosted, customer: fixedCustomer, presetTemplate }) {
  const { data: tpl } = useApi("/activity/templates");
  const templates = useMemo(() => tpl?.items || [], [tpl]);
  const [body, setBody] = useState("");
  const [caret, setCaret] = useState(0);
  const [templateKey, setTemplateKey] = useState("");
  const [answers, setAnswers] = useState({});
  const [company, setCompany] = useState(fixedCustomer ? { slug: `company:${fixedCustomer.code}`, label: fixedCustomer.name } : null);
  const [showCompany, setShowCompany] = useState(false);
  const [photos, setPhotos] = useState([]);
  const [events, setEvents] = useState([]);   // P23 event ziptags
  const [showEvent, setShowEvent] = useState(false);
  const [useLocation, setUseLocation] = useState(true);
  const [audience, setAudience] = useState("everyone");
  const [busy, setBusy] = useState(false);
  const [gate, gateUi] = useLocationGate();
  const fileRef = useRef(null);
  const textRef = useRef(null);
  const template = useMemo(() => templates.find((t) => t.key === templateKey), [templates, templateKey]);
  useEffect(() => {
    if (presetTemplate?.key) { setTemplateKey(presetTemplate.key); setAnswers({}); }
    if (presetTemplate?.body) setBody((b) => b || presetTemplate.body);  // a tag page starts the post with its #tag
  }, [presetTemplate]);
  const hashQ = hashAt(body, caret);
  const suggestions = useTagSearch(hashQ, "activity");

  const insertTag = (label) => {
    const before = body.slice(0, caret).replace(/#([A-Za-z0-9_]*)$/, `#${label} `);
    const next = before + body.slice(caret);
    setBody(next);
    setCaret(before.length);
    requestAnimationFrame(() => { textRef.current?.focus(); textRef.current?.setSelectionRange(before.length, before.length); });
  };

  const reset = () => {
    setBody(""); setAnswers({}); setTemplateKey(""); setPhotos([]); setShowCompany(false); setEvents([]); setShowEvent(false);
    if (!fixedCustomer) setCompany(null);
  };

  const companyMissing = !!template?.fields.some((f) => f.type === "company" && f.required) && !company;
  const hasContent = body.trim() || photos.length || Object.values(answers).some((v) => (Array.isArray(v) ? v.length : String(v || "").trim()));
  const missing = templateMissing(template, { answers, company, photos });
  // P23 SOP step 6 ("ensure proper zip tagging"): a free story with no ziptag gets a gentle reminder (never blocks)
  const untagged = !!body.trim() && !template && !company && !fixedCustomer && !events.length && !/(^|\s)#[A-Za-z]/.test(body);

  const submit = async (e) => {
    e.preventDefault();
    if (!hasContent || companyMissing) return;
    if (missing.length) { toast.error(missingLine(missing)); return; }
    setBusy(true);
    try {
      const fd = new FormData();
      if (body.trim()) fd.append("body", body.trim());
      if (template) { fd.append("template_key", template.key); fd.append("answers", JSON.stringify(answers)); }
      if (company) fd.append("customer_code", company.slug.replace(/^company:/, ""));
      if (events.length) fd.append("events", JSON.stringify(events));
      fd.append("visibility", audience);
      photos.forEach((p) => fd.append("photos", p));
      if (useLocation) {
        // a location that cannot be had is explained, and the person decides: try again, post without it, or cancel
        const g = await gate({ skipLabel: "Post without location", subject: "You switched Location on for this post." });
        if (g === null) { setBusy(false); return; }
        if (g !== "skip") { fd.append("lat", g.lat); fd.append("lng", g.lng); fd.append("accuracy_m", g.accuracy_m); }
      }
      const r = await sendOrQueue({ label: postLabel({ body, template, photos }), path: "/activity/stories", form: fd, kind: "post",
        local: postLocal({ user, body, template, answers, audience, company }) });
      if (r.queued) {
        reset();
        toast.message("Saved offline. It will post when you are back online.");
      } else {
        onPosted?.(r.data);
        reset();
        cue("sent");
        toast.success("Posted");
      }
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
    <form onSubmit={submit} data-tour="composer" className="rounded-[20px] bg-ink-800 p-4 sm:p-5" aria-label="Write a story">
      <div className="flex gap-3">
        <Avatar name={user?.name} userId={user?.id} />
        <div className="relative min-w-0 flex-1">
          <label htmlFor="composer-body" className="sr-only">What's happening?</label>
          <textarea id="composer-body" ref={textRef} value={body} rows={body ? 3 : 2}
                    onChange={(e) => { setBody(e.target.value); setCaret(e.target.selectionStart); }}
                    onSelect={(e) => setCaret(e.target.selectionStart)}
                    onKeyDown={(e) => { if (e.key === "Escape" && hashQ !== null) { e.preventDefault(); setCaret(-1); } }}
                    placeholder={template ? "Add a note (optional)" : "What did you do? Posting is optional. Type # to add a tag"}
                    className="max-h-56 min-h-[44px] w-full resize-none bg-transparent pt-2 text-[16px] [field-sizing:content] leading-relaxed text-white placeholder:text-white/40 focus:outline-none" />
          {hashQ !== null && suggestions.length > 0 && (
            <ul role="listbox" aria-label="Ziptags" className="absolute z-20 mt-1 w-64 rounded-xl bg-ink-700 p-1 shadow-2xl" data-overlay="true"> {/* taste-skill-ignore: floating overlay */}
              {suggestions.map((t) => (
                <li key={t.slug}>
                  <button type="button" role="option" aria-selected="false" onMouseDown={(e) => { e.preventDefault(); insertTag(t.label); }}
                          className="w-full rounded-lg px-3 py-1.5 text-left text-[14px] text-white hover:bg-white/10">#{t.label}</button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {(template || showCompany || company) && (
        <div className="mt-4 grid gap-4 sm:pl-[52px]">
          {template && (
            <div className="flex items-center justify-between">
              <p className="text-[15px] font-semibold text-white">{template.label}</p>
              <button type="button" onClick={() => { setTemplateKey(""); setAnswers({}); }}
                      className="rounded-full px-3 py-1 text-[14px] text-white/65 hover:bg-white/[0.06] hover:text-white">Close report</button>
            </div>
          )}
          {(showCompany || company || template?.fields.some((f) => f.type === "company")) && !fixedCustomer && (
            <CompanyPicker value={company} onChange={setCompany} />
          )}
          {companyMissing && <p className="-mt-2 text-[13px] text-amber-300" role="status">Pick a company to post this report.</p>}
          {template && <TemplateFields template={template} answers={answers} setAnswers={setAnswers} photoCount={photos.filter((p) => (p.type || "").startsWith("image/")).length} />}
          {template && missing.length > 0 && !companyMissing && <p className="text-[13px] text-amber-300" role="status" data-testid="template-missing">{missingLine(missing)}</p>}
        </div>
      )}

      {showEvent && <div className="mt-3 sm:pl-[52px]"><EventPicker value={events} onChange={setEvents} /></div>}
      {untagged && (
        <p className="mt-3 text-[13px] text-white/60 sm:pl-[52px]" data-testid="ziptag-nudge">
          Add a ziptag so this files in the right place: type # for an activity, or add a <button type="button" onClick={() => setShowCompany(true)} className="font-semibold text-jb-soft hover:underline">company</button> or an <button type="button" onClick={() => setShowEvent(true)} className="font-semibold text-jb-soft hover:underline">event</button>.
        </p>
      )}
      {photos.length > 0 && (
        <ul className="mt-3 flex flex-wrap gap-2 sm:pl-[52px]">
          {photos.map((p, i) => (
            <li key={`${p.name}-${i}`} className="inline-flex items-center gap-1 rounded-full bg-white/[0.07] py-1 pl-3 pr-1 text-[13px] text-white/85">
              {p.name}
              <button type="button" aria-label={`Remove ${p.name}`} onClick={() => setPhotos((xs) => xs.filter((_, j) => j !== i))}
                      className="grid h-6 w-6 place-items-center rounded-full hover:bg-white/10"><X size={12} /></button>
            </li>
          ))}
        </ul>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-x-1 gap-y-2 sm:pl-[44px]">
        <label className="sr-only" htmlFor="composer-template">Report template</label>
        <span className="inline-flex items-center gap-1.5 rounded-full px-2 py-1.5 text-[14px] text-white/70 hover:bg-white/[0.06]">
          <ClipboardList size={16} aria-hidden />
          <NativeSelect variant="pill" id="composer-template" value={templateKey} onChange={(e) => { setTemplateKey(e.target.value); setAnswers({}); }}
                  className="pl-0 hover:bg-transparent">
            <option value="">Report</option>
            {templates.map((t) => <option key={t.key} value={t.key}>{t.label}</option>)}
          </NativeSelect>
        </span>
        {!fixedCustomer && !template?.fields.some((f) => f.type === "company") && (
          <button type="button" onClick={() => setShowCompany((s) => !s)} aria-pressed={showCompany || !!company}
                  className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[14px] text-white/70 hover:bg-white/[0.06] hover:text-white">
            <Building2 size={16} aria-hidden /> Company
          </button>
        )}
        <button type="button" onClick={() => setShowEvent((s) => !s)} aria-pressed={showEvent || events.length > 0}
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[14px] text-white/70 hover:bg-white/[0.06] hover:text-white">
          <CalendarDays size={16} aria-hidden /> Event
        </button>
        <button type="button" onClick={() => fileRef.current?.click()}
                className="inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[14px] text-white/70 hover:bg-white/[0.06] hover:text-white">
          <ImagePlus size={16} aria-hidden /> Photo
        </button>
        <input ref={fileRef} type="file" accept="image/*,application/pdf" multiple hidden
               onChange={(e) => { setPhotos((xs) => [...xs, ...Array.from(e.target.files || [])].slice(0, 6)); e.target.value = ""; }} />
        <button type="button" onClick={() => setUseLocation((v) => !v)} aria-pressed={useLocation}
                className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-[14px] hover:bg-white/[0.06] ${useLocation ? "text-white" : "text-white/45 line-through"}`}>
          <MapPin size={16} aria-hidden /> Location
        </button>
        <span className="ml-auto flex items-center gap-2">
          <label className="sr-only" htmlFor="composer-audience">Who can see this</label>
          <NativeSelect variant="pill" id="composer-audience" value={audience} onChange={(e) => setAudience(e.target.value)}>
            {AUDIENCE.map((a) => <option key={a.value} value={a.value}>{a.label}</option>)}
          </NativeSelect>
          <button type="submit" disabled={busy || !hasContent || companyMissing || missing.length > 0}
                  className="rounded-full bg-jb px-5 py-2 text-[15px] font-semibold text-black transition active:scale-[0.97] disabled:opacity-40">
            {busy ? "Posting" : "Post"}
          </button>
        </span>
      </div>
    </form>
    {gateUi}
    </>
  );
}
