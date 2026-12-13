import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Bot, Camera, Check, LocateFixed, Mic, Square, Trash2, Upload } from "lucide-react";
import { api, fileUrl } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader } from "@/components/ui";
import { Card, FileLink, FormDialog, KeyVals, Status, TextArea, useAction } from "@/components/biz";
import MapView from "@/components/MapView";
import AtSite from "./AtSite";
import Composer from "@/components/feed/Composer";
import Feed from "@/components/feed/Feed";
import { locate } from "@/lib/geo";
import { offlineDelivered, sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";
import NativeSelect from "@/components/ui/NativeSelect";
import { StageBadge } from "@/pages/sales/deals";

const NATIVE_SELECT = "rounded-xl border border-white/10 bg-ink-900 px-2 py-2 text-sm text-white focus:border-jb focus:outline-none";

/** SAL-07: arrival photo (camera on phones) + device GPS. */
function CheckIn({ visit, reload }) {
  const [photo, setPhoto] = useState(null);
  const [preview, setPreview] = useState(null);
  const [pos, setPos] = useState(null);
  const [err, setErr] = useState(null);
  const [locating, setLocating] = useState(false);
  const [run, busy] = useAction();
  useEffect(() => () => preview && URL.revokeObjectURL(preview), [preview]);
  const pick = (f) => { setPhoto(f); setPreview(f ? URL.createObjectURL(f) : null); };
  const getPos = async () => {
    setErr(null); setLocating(true);
    try { setPos(await locate()); } catch (e) { setErr(e.message); } finally { setLocating(false); }
  };
  useEffect(() => { getPos(); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const submit = async () => {
    const fd = new FormData();
    fd.append("photo", photo);
    fd.append("lat", pos.lat); fd.append("lng", pos.lng); fd.append("accuracy_m", pos.accuracy_m);
    // P20: with no connection the check-in is saved with this time and sends later
    const r = await run("in", () => sendOrQueue({ label: `Check in: ${visit.customer_name}`, path: `/field/visits/${visit.id}/check-in`, form: fd, kind: "visit_in",
      local: { visit_id: visit.id, lat: pos.lat, lng: pos.lng, accuracy_m: pos.accuracy_m } }),
      (x) => (x.queued ? "Saved on this device. Your check-in will send with this time when you are back online." : x.conflict || "Checked in"));
    if (r) reload();
  };
  return (
    <Card title="Check in">
      <div className="space-y-4">
        <div>
          <p className="mb-1.5 text-xs font-semibold text-white/60">1. Location</p>
          {pos ? (
            <p className="text-sm text-white/80">Got your position (accuracy about {pos.accuracy_m} m).{" "}
              <button type="button" className="text-jb-soft underline" onClick={getPos}>Refresh</button></p>
          ) : (
            <Button variant="ghost" onClick={getPos} busy={locating}><LocateFixed size={15} /> Get my location</Button>
          )}
          {err && <p role="alert" className="mt-2 text-sm text-red-300">{err}</p>}
        </div>
        <div>
          <label htmlFor="arrival-photo" className="mb-1.5 block text-xs font-semibold text-white/60">2. Arrival photo</label>
          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-white/20 px-4 py-5 text-sm text-white/70 hover:bg-white/[0.04]">
            <Camera size={18} /> {photo ? "Retake photo" : "Take or choose a photo"}
            <input id="arrival-photo" type="file" accept="image/*" capture="environment" className="sr-only"
              onChange={(e) => pick(e.target.files?.[0] || null)} />
          </label>
          {preview && <img src={preview} alt="Arrival preview" className="mt-3 max-h-48 rounded-xl object-cover" />}
        </div>
        <Button className="w-full sm:w-auto" disabled={!photo || !pos} busy={busy === "in"} onClick={submit}>
          <Check size={15} /> Check in
        </Button>
        {(!photo || !pos) && <p className="-mt-2 text-xs text-white/50">{!pos ? "Allow your location first, then add an arrival photo." : "Add an arrival photo to check in."}</p>}
      </div>
    </Card>
  );
}

/** SAL-08: record in the browser (MediaRecorder) or upload a file; customer consent is required. */
function Recording({ visit, reload }) {
  const [consent, setConsent] = useState(false);
  const [rec, setRec] = useState(null);
  const [secs, setSecs] = useState(0);
  const [notes, setNotes] = useState(visit.notes || "");
  const chunks = useRef([]);
  const timer = useRef(null);
  const [run, busy] = useAction();
  const upload = async (blob, name) => {
    const fd = new FormData();
    fd.append("audio", blob, name);
    fd.append("consent", "true");
    const r = await run("up", () => api.post(`/field/visits/${visit.id}/recording`, fd), "Recording transcribed into draft minutes");
    if (r) reload();
  };
  const start = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      chunks.current = [];
      mr.ondataavailable = (e) => e.data.size && chunks.current.push(e.data);
      mr.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        if (left.current) return; // page closed mid-recording: just release the mic
        clearInterval(timer.current);
        const type = (mr.mimeType || "audio/webm").split(";")[0];
        upload(new Blob(chunks.current, { type }), `meeting.${type.includes("mp4") ? "m4a" : "webm"}`);
      };
      mr.start(1000);
      setSecs(0);
      timer.current = setInterval(() => setSecs((s) => s + 1), 1000);
      setRec(mr);
    } catch {
      run("mic", () => Promise.reject(new Error("Microphone is blocked. Allow it, or upload a recording file instead.")));
    }
  };
  const stop = () => { rec?.stop(); setRec(null); };
  const left = useRef(false);
  const live = useRef(null);
  live.current = rec;
  useEffect(() => () => {
    clearInterval(timer.current);
    left.current = true;
    if (live.current?.state === "recording") live.current.stop(); // its onstop stops the mic tracks
  }, []);
  const saveNotes = async () => {
    const r = await run("notes", () => api.post(`/field/visits/${visit.id}/notes`, { notes }), "Minutes drafted from your notes");
    if (r) reload();
  };
  return (
    <Card title="Meeting record">
      <div className="space-y-4">
        {visit.recording?.id && (
          <div className="space-y-2">
            <audio controls src={fileUrl(visit.recording.id)} className="w-full" aria-label="Meeting recording" />
            <p className="text-xs text-white/40">Recorded with customer consent · transcribed by {visit.recording.provider}</p>
          </div>
        )}
        {!visit.recording?.id && (
          <>
            <label className="flex items-start gap-2 text-sm text-white/80">
              <input type="checkbox" className="mt-0.5 h-4 w-4 accent-[#1F99DD]" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
              The customer agreed to this meeting being recorded.
            </label>
            <div className="flex flex-wrap items-center gap-2">
              {rec ? (
                <Button variant="ghost" onClick={stop}><Square size={15} className="text-red-400" /> Stop ({Math.floor(secs / 60)}:{String(secs % 60).padStart(2, "0")})</Button>
              ) : (
                <Button disabled={!consent || busy === "up"} busy={busy === "up"} onClick={start}><Mic size={15} /> Record meeting</Button>
              )}
              <label className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-sm font-semibold ${consent ? "cursor-pointer text-white/70 hover:bg-white/5" : "cursor-not-allowed text-white/30"}`}>
                <Upload size={15} /> Upload recording
                <input type="file" accept="audio/*" className="sr-only" disabled={!consent} aria-label="Upload recording"
                  onChange={(e) => e.target.files?.[0] && upload(e.target.files[0], e.target.files[0].name)} />
              </label>
            </div>
          </>
        )}
        {visit.transcript && (
          <details className="rounded-xl bg-ink-900 p-3 text-sm">
            <summary className="cursor-pointer text-white/60">Transcript</summary>
            <p className="mt-2 whitespace-pre-wrap leading-relaxed text-white/80">{visit.transcript}</p>
          </details>
        )}
        <TextArea label="Notes (instead of, or as well as, a recording)" rows={4} value={notes} onChange={(e) => setNotes(e.target.value)}
          placeholder="What was discussed, what they need, who follows up." />
        <Button variant="ghost" disabled={notes.trim().length < 3} busy={busy === "notes"} onClick={saveNotes}>
          <Bot size={15} /> {visit.minutes ? "Redraft minutes from notes" : "Draft minutes from notes"}
        </Button>
        {visit.minutes?.edited_at && <p className="text-xs text-amber-300">Redrafting replaces the minutes you edited below.</p>}
      </div>
    </Card>
  );
}

const itemsText = (items) => items.map((i) => `${i.sku} x ${i.qty}`).join(", ");
/** "KIT-A x 4, HX-100 x 2" -> items. Only a trailing "x <number>" is a quantity, so SKUs may contain x;
 *  a bad quantity is kept as 0 so the API rejects it instead of silently becoming 1. */
export const parseItems = (s) => s.split(/\s*[,;]\s*(?=[^\d\s])/).map((x) => x.trim()).filter(Boolean).map((x) => {
  const m = x.match(/^(.*?)\s*[x×]\s*(-?[\d,]+)$/i);
  if (!m) return { sku: x.toUpperCase(), qty: 1 };
  const qty = parseInt(m[2].replace(/,/g, ""), 10);
  return { sku: m[1].trim().toUpperCase(), qty: qty > 0 ? qty : 0 };
});

/** SAL-09 / AI-01: review and edit the AI draft, then confirm to create the follow-ups. */
function Minutes({ visit, reload, editable }) {
  const [m, setM] = useState(visit.minutes);
  useEffect(() => setM(visit.minutes), [visit.minutes]);
  const [run, busy] = useAction();
  if (!m) return null;
  const set = (k, v) => setM({ ...m, [k]: v });
  const setAt = (k, i, patch) => set(k, m[k].map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const drop = (k, i) => set(k, m[k].filter((_, j) => j !== i));
  const body = () => ({
    summary: m.summary, discussed: m.discussed || [], decisions: m.decisions || [], next_best_actions: m.next_best_actions || [],
    action_items: m.action_items,
    opportunities: m.opportunities.map((o) => ({ title: o.title, items: o._text != null ? parseItems(o._text) : o.items, note: o.note })),
    forecast: m.forecast.map((f) => ({ items: f.items, period: f.period, note: f.note })),
  });
  const save = () => run("save", () => api.put(`/field/visits/${visit.id}/minutes`, body()), "Draft saved").then((r) => r && reload());
  const confirm = () => run("ok", () => api.post(`/field/visits/${visit.id}/confirm`, { minutes: body() }), "Minutes confirmed, follow-ups created").then((r) => r && reload());
  const ro = !editable;
  return (
    <Card title={<span className="flex items-center gap-2"><Bot size={16} className="text-jb" /> Minutes of meeting</span>}
      actions={<Status value={visit.minutes_status} />}>
      {m.injection_signals?.length > 0 && <Alert kind="warning">Possible instructions inside the transcript ({m.injection_signals.join("; ")}). The AI did not act on them.</Alert>}
      <div className="space-y-5">
        <TextArea label="Summary" rows={3} value={m.summary} readOnly={ro} onChange={(e) => set("summary", e.target.value)} />
        {m.discussed?.length > 0 && (
          <div>
            <p className="mb-1 text-xs font-semibold text-white/60">Discussed</p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-white/75">{m.discussed.map((d, i) => <li key={i}>{d}</li>)}</ul>
          </div>
        )}
        <div>
          <p className="mb-2 text-xs font-semibold text-white/60">Action items</p>
          {!m.action_items.length && <p className="text-sm text-white/40">None</p>}
          <ul className="space-y-2">
            {m.action_items.map((a, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2 rounded-xl bg-ink-900 p-2">
                <input aria-label={`Action ${i + 1}`} className="min-w-0 flex-1 bg-transparent px-1 text-sm text-white focus:outline-none" value={a.text} readOnly={ro}
                  onChange={(e) => setAt("action_items", i, { text: e.target.value })} />
                <NativeSelect aria-label={`Action ${i + 1} owner`} wrapClassName="w-auto" value={a.kind} disabled={ro} onChange={(e) => setAt("action_items", i, { kind: e.target.value })}>
                  <option value="task">Me (task)</option><option value="logistics">Freight Hub (logistics)</option>
                </NativeSelect>
                <label className="flex items-center gap-1 text-xs text-white/50">due in
                  <input aria-label={`Action ${i + 1} due days`} type="number" min="0" className={`${NATIVE_SELECT} w-16`} value={a.due_days} readOnly={ro}
                    onChange={(e) => setAt("action_items", i, { due_days: Math.max(0, parseInt(e.target.value, 10) || 0) })} /> d</label>
                {!ro && <Button variant="ghost" aria-label={`Remove action ${i + 1}`} onClick={() => drop("action_items", i)}><Trash2 size={14} /></Button>}
              </li>
            ))}
          </ul>
          {!ro && <Button variant="ghost" className="mt-2" onClick={() => set("action_items", [...m.action_items, { text: "", kind: "task", due_days: 3 }])}>Add action</Button>}
        </div>
        <div>
          <p className="mb-2 text-xs font-semibold text-white/60">Quotation requests (become pipeline opportunities)</p>
          {!m.opportunities.length && <p className="text-sm text-white/40">None</p>}
          <ul className="space-y-2">
            {m.opportunities.map((o, i) => (
              <li key={i} className="space-y-2 rounded-xl bg-ink-900 p-3">
                <div className="flex gap-2">
                  <Input aria-label={`Opportunity ${i + 1} title`} className="flex-1" value={o.title} readOnly={ro} onChange={(e) => setAt("opportunities", i, { title: e.target.value })} />
                  {!ro && <Button variant="ghost" aria-label={`Remove opportunity ${i + 1}`} onClick={() => drop("opportunities", i)}><Trash2 size={14} /></Button>}
                </div>
                <Input aria-label={`Opportunity ${i + 1} items`} hint="SKU x qty, comma separated" readOnly={ro}
                  value={o._text ?? itemsText(o.items)} onChange={(e) => setAt("opportunities", i, { _text: e.target.value })} />
              </li>
            ))}
          </ul>
        </div>
        <div>
          <p className="mb-2 text-xs font-semibold text-white/60">Forecast signals (saved for sales forecasting)</p>
          {!m.forecast.length && <p className="text-sm text-white/40">None</p>}
          <ul className="space-y-2">
            {m.forecast.map((f, i) => (
              <li key={i} className="flex flex-wrap items-center gap-2 rounded-xl bg-ink-900 p-2 text-sm">
                <span className="flex-1 text-white/80">{itemsText(f.items)}</span>
                <NativeSelect aria-label={`Forecast ${i + 1} period`} wrapClassName="w-auto" value={f.period} disabled={ro} onChange={(e) => setAt("forecast", i, { period: e.target.value })}>
                  {["this_quarter", "next_month", "next_quarter", "next_year"].map((p) => <option key={p} value={p}>{p.replace("_", " ")}</option>)}
                </NativeSelect>
                {!ro && <Button variant="ghost" aria-label={`Remove forecast ${i + 1}`} onClick={() => drop("forecast", i)}><Trash2 size={14} /></Button>}
              </li>
            ))}
          </ul>
        </div>
        {m.next_best_actions?.length > 0 && (
          <div className="rounded-xl border border-jb/30 bg-jb/[0.06] p-3">
            <p className="mb-1 text-xs font-semibold text-jb-soft">Next best actions</p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-white/80">{m.next_best_actions.map((n, i) => <li key={i}>{n}</li>)}</ul>
          </div>
        )}
        {editable && (
          <div className="flex flex-wrap gap-2">
            <Button variant="ghost" busy={busy === "save"} onClick={save}>Save draft</Button>
            <Button busy={busy === "ok"} onClick={confirm} disabled={!m.summary || m.action_items.some((a) => a.text.trim().length < 3)}>
              <Check size={15} /> Confirm and create follow-ups
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}

function Created({ v }) {
  if (v.minutes_status !== "confirmed") return null;
  return (
    <Card title="Created from this visit">
      <div className="space-y-3 text-sm">
        {!v.opportunities.length && !v.tasks.length && !v.forecast_signals.length && (
          <p className="text-white/55">The minutes are confirmed. This meeting had no action items, quotation requests or forecast signals, so nothing was created.</p>
        )}
        {v.opportunities.map((o) => (
          <div key={o.id} className="flex flex-wrap items-center gap-x-1.5 gap-y-1"><Link className="text-jb-soft hover:underline" to={`/sales/customers/${v.customer_code}`}>{o.number}</Link> {o.title} · <StageBadge stage={o.stage} /> {o.value_minor ? fmtMoney(o.value_minor, o.currency) : ""}</div>
        ))}
        {v.tasks.map((t) => (
          <p key={t.id} className="text-white/80">Task for {t.assigned_to?.name || t.department}: {t.title} <span className="text-white/40">· due {fmtDateTime(t.due_at)}</span></p>
        ))}
        {v.forecast_signals.map((s) => (
          <p key={s.id} className="text-white/80">Forecast: {itemsText(s.items)} from {fmtDate(s.period_start)} {s.value_minor ? `· ${fmtMoney(s.value_minor, s.currency)}` : ""}</p>
        ))}
      </div>
    </Card>
  );
}

export default function VisitDetail() {
  const { id } = useParams();
  const { user, can } = useAuth();
  const storyFeed = useRef(null);
  const { data: base, error, reload } = useApi(`/field/visits/${id}`);
  const [run, busy] = useAction();
  // P20: a check-in or check-out made offline shows at once, with the time it was done
  const queued = usePending(["visit_in", "visit_out"]);
  const waiting = useMemo(() => queued.filter((it) => it.local?.visit_id === id && it.status !== "failed"), [queued, id]);
  useSentRefresh(["visit_in", "visit_out"], reload);
  const v = useMemo(() => {
    if (!base || !waiting.length) return base;
    const out = { ...base };
    waiting.forEach((it) => {
      if (it.kind === "visit_in" && out.status === "planned") {
        out.status = "checked_in";
        out.checkin = { at: it.captured_at, lat: it.local.lat, lng: it.local.lng, accuracy_m: it.local.accuracy_m };
      }
      if (it.kind === "visit_out" && out.status === "checked_in") { out.status = "completed"; out.checkout_at = it.captured_at; }
    });
    return out;
  }, [base, waiting]);
  const [cancelOpen, setCancelOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (error) return <><Alert>{error}</Alert><Link to="/field" className="mt-3 inline-block text-sm text-jb-soft hover:underline">Back to visits</Link></>;
  if (!v) return null;
  const mine = v.rep.id === user?.id;
  const walkIn = v.walk_in || (v.created_at && Math.abs(new Date(v.planned_at) - new Date(v.created_at)) < 2 * 60000);
  const editable = mine && can("field", "edit") && ["checked_in", "completed"].includes(v.status) && v.minutes_status !== "confirmed";
  const c = v.customer || {};
  const markers = [
    c.lat != null && { key: "cust", lat: c.lat, lng: c.lng, color: "#1F99DD", radius: 8, popup: c.name },
    v.checkin && { key: "in", lat: v.checkin.lat, lng: v.checkin.lng, color: v.checkin.in_radius === false ? "#F31260" : "#17C964", radius: 6, popup: "Check-in" },
  ].filter(Boolean);
  const cancel = async () => {
    const r = await run("cancel", () => api.post(`/field/visits/${id}/cancel`, { reason }), "Visit cancelled");
    if (r) { setCancelOpen(false); reload(); }
  };
  const canCancel = v.status === "planned" && (mine || can("field", "approve"));
  const checkout = () => run("out", () => sendOrQueue({ label: `Check out: ${v.customer_name}`, path: `/field/visits/${id}/check-out`, form: {}, kind: "visit_out", local: { visit_id: id } }),
    (x) => (x.queued ? "Saved on this device. Your check-out will send with this time when you are back online." : x.conflict || "Checked out")).then((r) => r && reload());
  return (
    <>
      {/* SALES-24: a walk-in ("Start visit now") was never planned; say when it started */}
      <PageHeader title={v.customer_name} sub={<>{v.number} · {v.rep.name} · {walkIn ? `walk-in, started ${fmtDateTime(v.checkin?.at || v.created_at)}` : `planned ${fmtDateTime(v.planned_at)}`}</>}
        actions={<>
          <Link to="/field"><Button variant="ghost">Back to visits</Button></Link>
          {mine && v.status === "checked_in" && <Button variant="ghost" busy={busy === "out"} onClick={checkout}>Check out</Button>}
          {canCancel && <Button variant="ghost" onClick={() => setCancelOpen(true)}>Cancel visit</Button>}
        </>} />
      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <div className="space-y-5">
          {waiting.length > 0 && <Alert kind="info">Saved on this device, waiting to send. It goes with the time you did it.</Alert>}
          {v.status === "planned" && mine && can("field", "edit") && <CheckIn visit={v} reload={reload} />}
          {v.status === "planned" && !mine && <Alert kind="info">Waiting for {v.rep.name} to check in on site.</Alert>}
          {!editable && v.notes && (
            <Card title="Rep's notes"><p className="whitespace-pre-wrap text-sm leading-relaxed text-white/80">{v.notes}</p></Card>
          )}
          {["checked_in", "completed"].includes(v.status) && (mine || v.recording || v.transcript) && (editable ? <Recording visit={v} reload={reload} /> : v.transcript && (
            <Card title="Transcript"><p className="whitespace-pre-wrap text-sm leading-relaxed text-white/80">{v.transcript}</p></Card>
          ))}
          {v.minutes_status === "failed" && <Alert kind="warning">The AI could not draft minutes. Type notes and try again, or write the minutes yourself.</Alert>}
          <Minutes visit={v} reload={reload} editable={editable} />
          <Created v={v} />
          {["checked_in", "completed"].includes(v.status) && (
            <section aria-label="Visit stories" className="grid gap-4">
              {/* P11: a two-minute Squadzip-style report about this customer, beside the AI minutes */}
              <h2 className="text-lg font-semibold">Reports and stories for {v.customer_name}</h2>
              {mine && <Composer user={user} customer={{ code: v.customer_code, name: v.customer_name }} onPosted={(p) => storyFeed.current?.prepend(p)} />}
              <Feed ref={storyFeed} params={{ customer: v.customer_code }} empty="No stories about this customer yet." />
            </section>
          )}
        </div>
        <div className="space-y-5">
          <Card title="Visit">
            <KeyVals narrow items={[
              ["Status", <Status value={v.status} />],
              ["Purpose", v.purpose],
              ["Checked in", v.checkin ? fmtDateTime(v.checkin.at) : null],
              offlineDelivered(v, "checkin_offline") && ["Check-in sent offline", offlineDelivered(v, "checkin_offline")],
              ["Location", v.checkin ? <AtSite checkin={v.checkin} /> : null],
              ["GPS accuracy", v.checkin?.accuracy_m != null ? `${v.checkin.accuracy_m} m` : null],
              ["Checked out", v.checkout_at ? fmtDateTime(v.checkout_at) : null],
              offlineDelivered(v, "checkout_offline") && ["Check-out sent offline", offlineDelivered(v, "checkout_offline")],
              ["Address", c.address],
              ["Customer", <Link className="text-jb-soft hover:underline" to={`/sales/customers/${v.customer_code}`}>{v.customer_name}</Link>],
            ]} />
            {v.cancel_reason && <p className="mt-3 text-xs text-white/50">Cancelled: {v.cancel_reason}</p>}
          </Card>
          {v.checkin?.photo && (
            <Card title="Arrival photo">
              <img src={fileUrl(v.checkin.photo.id)} alt={`Arrival at ${v.customer_name}`} className="max-h-64 w-full rounded-xl object-cover" />
              <div className="mt-2 text-xs"><FileLink file={v.checkin.photo} /></div>
            </Card>
          )}
          {markers.length > 0 && (
            <MapView label="Visit location" height={260} markers={markers}
              circles={c.lat != null ? [{ lat: c.lat, lng: c.lng, radius: v.checkin?.radius_m || 500 }] : []} />
          )}
        </div>
      </div>
      <FormDialog open={cancelOpen} onOpenChange={setCancelOpen} title="Cancel this visit" submitLabel="Cancel visit" cancelLabel="Keep visit"
        busy={busy === "cancel"} onSubmit={cancel} description="The rep and managers see the reason on the visit.">
        <Input label="Reason" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      </FormDialog>
    </>
  );
}
