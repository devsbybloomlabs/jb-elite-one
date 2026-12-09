import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Camera, Check, ClipboardCheck, LocateFixed, Navigation, Plus, Trash2 } from "lucide-react";
import { api, fileUrl } from "@/lib/api";
import { fmtDateTime, fmtDistance } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, FileLink, FormDialog, KeyVals, SkuPicker, Status, TextArea, useAction } from "@/components/biz";
import MapView from "@/components/MapView";
import { WO_OPEN, listOf, localInput, useIsManager, woType } from "./common";
import { locate } from "@/lib/geo";
import { useDraft } from "@/lib/draft";
import { useTick } from "@/components/ui/motion/StatefulButton";
import { enqueue, offlineDelivered, sendOrQueue, usePending, useSentRefresh } from "@/lib/offline";


/** SVC-05: on-site check-in with device GPS and an arrival photo; starts the repair clock. */
function CheckIn({ wo, reload }) {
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
    const r = await run("in", () => sendOrQueue({ label: `Check in: ${wo.number}`, path: `/service/work-orders/${wo.id}/check-in`, form: fd, kind: "wo_in",
      local: { wo_id: wo.id, lat: pos.lat, lng: pos.lng, accuracy_m: pos.accuracy_m } }),
      (x) => (x.queued ? "Saved on this device. Your check-in will send with this time when you are back online." : x.conflict || "Checked in, repair clock started"));
    if (r) reload();
  };
  // SVC-10: warn when the visit is booked for another time (more than 2 hours before the start or after the end)
  const startMs = wo.scheduled_start ? new Date(wo.scheduled_start).getTime() : null;
  const endMs = wo.scheduled_end ? new Date(wo.scheduled_end).getTime() : null;
  const early = startMs && startMs - Date.now() > 2 * 3600000;
  const late = endMs && Date.now() - endMs > 2 * 3600000;
  return (
    <Card title="Check in on site">
      <div className="space-y-4">
        {(early || late) && <Alert kind="warning">This visit is booked for {fmtDateTime(wo.scheduled_start)}. Check in only if you are on site now; the repair clock starts when you do.</Alert>}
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
          <label htmlFor="wo-photo" className="mb-1.5 block text-xs font-semibold text-white/60">2. Arrival photo</label>
          <label className="flex cursor-pointer items-center justify-center gap-2 rounded-xl border border-dashed border-white/20 px-4 py-5 text-sm text-white/70 hover:bg-white/[0.04]">
            <Camera size={18} /> {photo ? "Retake photo" : "Take or choose a photo"}
            <input id="wo-photo" type="file" accept="image/*" capture="environment" className="sr-only"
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

const SEVERITIES = [{ value: "minor", label: "Minor" }, { value: "major", label: "Major" }, { value: "critical", label: "Critical" }];

/** SVC-06: the after-work report; filing it completes the work order and resolves a fixed ticket. */
function ReportForm({ wo, reload }) {
  // typed on a phone on site: kept on the device until the report is filed, so a dropped signal or a reload loses nothing
  const [f, setF, clearF, restored] = useDraft(`jb_wo_report_${wo.id}`, { findings: "", actions: "", root_cause: "", severity: "minor", fixed: true, follow_up: "", customer_signoff_name: "", repair_end: "" });
  const [parts, setParts, clearParts] = useDraft(`jb_wo_report_parts_${wo.id}`, []);
  const [photos, setPhotos] = useState([]);
  const [run, busy] = useAction();
  const [ticked, flash] = useTick();  // File report shows its tick before the filed report replaces the form
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const setPart = (i, patch) => setParts(parts.map((p, j) => (j === i ? { ...p, ...patch } : p)));
  const submit = async () => {
    const body = {
      ...f, root_cause: f.root_cause || null, follow_up: f.follow_up || null,
      repair_end: f.repair_end ? new Date(f.repair_end).toISOString() : null,
      parts_used: parts.filter((p) => p.sku).map((p) => ({ sku: p.sku, qty: Number(p.qty) || 0 })),
    };
    // P20: the report (and its photos, after it) are saved on this device when there is no connection
    const r = await run("rep", () => sendOrQueue({ label: `After-work report: ${wo.number}`, path: `/service/work-orders/${wo.id}/report`, form: body, kind: "wo_report",
      local: { wo_id: wo.id, body } }),
      (res) => (res.queued ? "Saved on this device. Your report will send with this time when you are back online." : res.conflict || `Report ${res.data?.number || ""} filed`.replace("  ", " ")));
    if (!r) return;
    clearF(); clearParts();
    for (const p of photos) {
      const fd = new FormData();
      fd.append("photo", p);
      const path = `/service/work-orders/${wo.id}/report/photos`;
      // a photo can only follow its report: if the report is waiting, the photo waits behind it
      // eslint-disable-next-line no-await-in-loop
      if (r.queued) await enqueue({ label: `Report photo: ${wo.number}`, path, form: fd, kind: "wo_report_photo", local: { wo_id: wo.id } });
      // eslint-disable-next-line no-await-in-loop
      else await run("ph", () => sendOrQueue({ label: `Report photo: ${wo.number}`, path, form: fd, kind: "wo_report_photo", local: { wo_id: wo.id } }));
    }
    await flash("rep");
    reload();
  };
  return (
    <Card title={<span className="flex items-center gap-2"><ClipboardCheck size={18} className="text-jb" /> After-work report</span>}>
      <form onSubmit={(e) => { e.preventDefault(); submit(); }} className="space-y-4">
        {restored && <p role="status" className="text-xs text-white/55">Your unsent report is back as you left it.</p>}
        <TextArea label="Findings (required)" required rows={3} value={f.findings} onChange={set("findings")} placeholder="What you found on arrival" />
        <TextArea label="Actions taken (required)" required rows={3} value={f.actions} onChange={set("actions")} placeholder="What you did to fix it" />
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Root cause" value={f.root_cause} onChange={set("root_cause")} placeholder="e.g. Worn vacuum pad" />
          <Select label="Severity" value={f.severity} onChange={set("severity")} options={SEVERITIES} />
        </div>
        <fieldset>
          <legend className="mb-1.5 text-xs font-semibold text-white/60">Parts used</legend>
          <div className="space-y-2">
            {parts.map((p, i) => (
              <div key={i} className="flex items-end gap-2">
                <div className="min-w-0 flex-1"><SkuPicker path="/inventory/parts" label={`Part ${i + 1}`} value={p.sku} companyId={wo.company_id} onChange={(it) => setPart(i, { sku: it.sku })} /></div>
                <Input aria-label={`Quantity for part ${i + 1}`} type="number" min={1} className="w-20" value={p.qty} onChange={(e) => setPart(i, { qty: e.target.value })} />
                <Button type="button" variant="ghost" aria-label={`Remove part ${i + 1}`} onClick={() => setParts(parts.filter((_, j) => j !== i))}><Trash2 size={14} /></Button>
              </div>
            ))}
            <Button type="button" variant="ghost" onClick={() => setParts([...parts, { sku: "", qty: 1 }])}><Plus size={14} /> Add part</Button>
          </div>
        </fieldset>
        <label className="flex items-center gap-2 text-sm text-white/85">
          <input type="checkbox" className="h-4 w-4 accent-[#1F99DD]" checked={f.fixed} onChange={(e) => setF({ ...f, fixed: e.target.checked })} />
          The machine is fixed (resolves the ticket)
        </label>
        {f.fixed && <p className="-mt-2 text-xs text-white/55">Filing this report will mark the ticket resolved. Untick it if the machine still needs work.</p>}
        {!f.fixed && <TextArea label="Follow-up needed" rows={2} value={f.follow_up} onChange={set("follow_up")} placeholder="Parts to order, second visit, escalation" />}
        <div className="grid gap-3 sm:grid-cols-2">
          <Input label="Customer sign-off name (required)" required minLength={2} value={f.customer_signoff_name} onChange={set("customer_signoff_name")} />
          <Input label="Repair finished" type="datetime-local" hint="Leave empty if you finished just now." value={f.repair_end} onChange={set("repair_end")} />
        </div>
        <label className="block text-xs font-medium text-white/60">
          Photos (optional)
          <input type="file" multiple accept="image/*" onChange={(e) => setPhotos([...(e.target.files || [])])}
            className="mt-1.5 block w-full rounded-xl border border-white/10 bg-ink-900 px-3 py-2 text-sm text-white/80 file:mr-3 file:rounded-lg file:border-0 file:bg-white/10 file:px-3 file:py-1 file:text-white" />
        </label>
        <Button type="submit" className="w-full sm:w-auto" state={busy === "rep" || busy === "ph" ? "busy" : ticked === "rep" ? "done" : undefined}><Check size={15} /> File report</Button>
      </form>
    </Card>
  );
}

/** OPS-27: "45 min", "2 h 5 min", "Under a minute" (a report filed right after check-in), never "0h 0m". */
const repairTime = (m) => {
  if (m == null) return null;
  if (m < 1) return "Under a minute";
  const h = Math.floor(m / 60), min = m % 60;
  return h ? `${h} h${min ? ` ${min} min` : ""}` : `${min} min`;
};

function ReportView({ r }) {
  return (
    <Card title={<span className="flex items-center gap-2"><ClipboardCheck size={18} className="text-jb" /> After-work report {r.number}</span>}
      actions={<Badge tone={r.fixed ? "green" : "amber"}>{r.fixed ? "fixed" : "follow up needed"}</Badge>}>
      <div className="space-y-4 text-sm">
        <div><h3 className="text-xs text-white/55">Findings</h3><p className="mt-0.5 whitespace-pre-wrap text-white/85">{r.findings}</p></div>
        <div><h3 className="text-xs text-white/55">Actions taken</h3><p className="mt-0.5 whitespace-pre-wrap text-white/85">{r.actions}</p></div>
        {r.follow_up && <div><h3 className="text-xs text-white/55">Follow-up</h3><p className="mt-0.5 whitespace-pre-wrap text-amber-200">{r.follow_up}</p></div>}
        <KeyVals items={[
          ["Root cause", r.root_cause], ["Severity", r.severity && <Status value={r.severity} />],
          ["Repair start", fmtDateTime(r.repair_start)], ["Repair end", fmtDateTime(r.repair_end)],
          ["Duration", repairTime(r.duration_minutes)],
          ["Signed off by", r.customer_signoff_name], ["Engineer", r.engineer?.name], ["Filed", fmtDateTime(r.created_at)],
          offlineDelivered(r) && ["Sent offline", offlineDelivered(r)],
        ]} />
        {r.parts_used?.length > 0 && (
          <div><h3 className="mb-1 text-xs text-white/55">Parts used</h3>
            <ul className="space-y-1">{r.parts_used.map((p) => <li key={p.sku} className="font-mono text-xs text-white/80">{p.sku} x {p.qty}{p.description ? <span className="font-sans text-white/55"> {p.description}</span> : null}</li>)}</ul>
          </div>
        )}
        {r.photos?.length > 0 && <div className="flex flex-wrap gap-3">{r.photos.map((p) => <FileLink key={p.id} file={p} />)}</div>}
      </div>
    </Card>
  );
}

function Reschedule({ open, onOpenChange, wo, onDone }) {
  const { data: engs } = useApi(open ? "/service/engineers" : null);
  const [f, setF] = useState({});
  useEffect(() => {
    if (open) setF({ engineer_id: wo.engineer?.id, scheduled_start: localInput(new Date(wo.scheduled_start)), scheduled_end: localInput(new Date(wo.scheduled_end || wo.scheduled_start)) });
  }, [open, wo]);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    const r = await run("re", () => api.patch(`/service/work-orders/${wo.id}`, {
      engineer_id: f.engineer_id, scheduled_start: new Date(f.scheduled_start).toISOString(), scheduled_end: new Date(f.scheduled_end).toISOString(),
    }), "Work order rescheduled");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title={`Reschedule ${wo.number}`} busy={busy === "re"} onSubmit={submit}>
      <Select label="Engineer" value={f.engineer_id} onChange={set("engineer_id")}
        options={listOf(engs).filter((e) => e.company_id === wo.company_id).map((e) => ({ value: e.user_id, label: e.name }))} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Input label="Start" type="datetime-local" required value={f.scheduled_start || ""} onChange={set("scheduled_start")} />
        <Input label="End" type="datetime-local" required value={f.scheduled_end || ""} onChange={set("scheduled_end")} />
      </div>
    </FormDialog>
  );
}

export default function WorkOrderDetail() {
  const { id } = useParams();
  const { user, can } = useAuth();
  const manager = useIsManager();
  const canWork = can("service", "edit"); // the work order routes need service:edit (view-only approvers like the CEO lack it)
  const { data: base, error, reload } = useApi(`/service/work-orders/${id}`);
  // P20: a check-in or report made offline shows at once, with the time it was done, until it is delivered
  const queued = usePending(["wo_in", "wo_report", "wo_report_photo"]);
  const waiting = useMemo(() => queued.filter((it) => String(it.local?.wo_id) === String(id) && it.status !== "failed"), [queued, id]);
  useSentRefresh(["wo_in", "wo_report", "wo_report_photo"], reload);
  const w = useMemo(() => {
    if (!base || !waiting.length) return base;
    const out = { ...base };
    waiting.forEach((it) => {
      if (it.kind === "wo_in" && ["scheduled", "en_route"].includes(out.status)) {
        out.status = "on_site";
        out.checkin = { at: it.captured_at, lat: it.local.lat, lng: it.local.lng, accuracy_m: it.local.accuracy_m };
        out.repair_start = it.captured_at;
      }
      if (it.kind === "wo_report" && out.status === "on_site") {
        out.status = "completed";
        out.report = { ...it.local.body, number: "(waiting to send)", created_at: it.captured_at, engineer: out.engineer, repair_start: out.repair_start,
          parts_used: it.local.body.parts_used || [] };
      }
    });
    return out;
  }, [base, waiting]);
  const rid = w && !w.report && w.report_id ? w.report_id : null;
  const { data: fetched } = useApi(rid ? `/service/reports/${rid}` : null);
  const [run, busy] = useAction();
  const [resched, setResched] = useState(false);
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  if (error) return <><Alert>{error}</Alert><Link to="/service/work-orders" className="mt-3 inline-block text-sm text-jb-soft hover:underline">Back to work orders</Link></>;
  if (!w) return null;
  const mine = w.engineer?.id === user?.id;
  const report = w.report || fetched;
  const ci = w.checkin;
  const cust = w.customer || {};
  const cancel = async () => {
    const r = await run("cancel", () => api.post(`/service/work-orders/${w.id}/cancel`, { reason }), "Work order cancelled");
    if (r) { setCancelling(false); reload(); }
  };
  const enRoute = () => run("go", () => api.post(`/service/work-orders/${w.id}/en-route`), "Marked on the way").then((r) => r && reload());
  const markers = [
    cust.lat != null && { key: "cust", lat: cust.lat, lng: cust.lng, color: "#1F99DD", radius: 8, popup: w.customer_name },
    ci?.lat != null && { key: "in", lat: ci.lat, lng: ci.lng, color: ci.in_radius === false ? "#F31260" : "#17C964", radius: 6, popup: "Check-in" },
  ].filter(Boolean);
  return (
    <>
      <PageHeader title={<span><span className="font-mono text-lg text-white/50">{w.number}</span> {w.customer_name}</span>}
        sub={`${woType(w.type)} · ${w.engineer?.name} · ${fmtDateTime(w.scheduled_start)}`}
        actions={<>
          <Link to={manager ? "/service/work-orders" : "/service/my"}><Button variant="ghost">Back</Button></Link>
          {w.ticket_id && <Link to={`/service/tickets/${w.ticket_id}`}><Button variant="ghost">Open ticket</Button></Link>}
          {mine && w.status === "scheduled" && <Button variant="ghost" busy={busy === "go"} onClick={enRoute}><Navigation size={14} /> On my way</Button>}
          {manager && canWork && w.status === "scheduled" && <Button variant="ghost" onClick={() => setResched(true)}>Reschedule</Button>}
          {manager && canWork && WO_OPEN.includes(w.status) && <Button variant="danger" onClick={() => setCancelling(true)}>Cancel</Button>}
        </>} />
      <div className="-mt-2 mb-5 flex flex-wrap items-center gap-2"><Status value={w.status} /></div>
      <div className="grid gap-5 lg:grid-cols-[1fr_380px]">
        <div className="min-w-0 space-y-5">
          {waiting.length > 0 && <Alert kind="info">Saved on this device, waiting to send. It goes with the time you did it.</Alert>}
          {ci?.in_radius === false && (
            <Alert kind="warning">
              {mine ? "You" : w.engineer?.name} checked in {fmtDistance(ci.distance_m)} from the customer's location,
              outside the {fmtDistance(ci.radius_m || 0)} check-in radius. The check-in was allowed but is flagged.
            </Alert>
          )}
          {ci && ci.in_radius == null && ci.pin_set && <Alert kind="info">The customer had no map location yet, so this check-in set it.</Alert>}
          {["scheduled", "en_route"].includes(w.status) && mine && can("service", "edit") && <CheckIn wo={w} reload={reload} />}
          {["scheduled", "en_route"].includes(w.status) && !mine && <Alert kind="info">Waiting for {w.engineer?.name} to check in on site.</Alert>}
          {w.status === "on_site" && !report && (mine || manager) && canWork && <ReportForm wo={w} reload={reload} />}
          {w.status === "on_site" && !report && !((mine || manager) && canWork) && <Alert kind="info">{w.engineer?.name} is on site.</Alert>}
          {report && <ReportView r={report} />}
          {w.notes && <Card title="Notes for the engineer"><p className="whitespace-pre-wrap text-sm text-white/80">{w.notes}</p></Card>}
        </div>
        <div className="min-w-0 space-y-5">
          <Card title="Work order">
            <KeyVals narrow items={[
              ["Type", woType(w.type)], ["Engineer", w.engineer?.name],
              ["Scheduled", fmtDateTime(w.scheduled_start)], ["Until", fmtDateTime(w.scheduled_end)],
              ["Machine", w.serial_no ? `${w.serial_no}${w.machine?.model || w.model ? ` · ${w.machine?.model || w.model}` : ""}` : null],
              ["Ticket", w.ticket_number || w.ticket?.number || null],
              ["Checked in", ci ? fmtDateTime(ci.at) : null],
              offlineDelivered(w, "checkin_offline") && ["Check-in sent offline", offlineDelivered(w, "checkin_offline")],
              ["Distance", ci?.distance_m != null ? `${fmtDistance(ci.distance_m)} from site${ci.in_radius === false ? " (outside radius)" : ""}` : null],
              ["Repair start", w.repair_start ? fmtDateTime(w.repair_start) : null],
              ["Address", cust.address],
            ]} />
            {w.cancel_reason && <p className="mt-3 text-xs text-white/50">Cancelled: {w.cancel_reason}</p>}
          </Card>
          {ci?.photo?.id && (
            <Card title="Arrival photo">
              <img src={fileUrl(ci.photo.id)} alt={`Arrival at ${w.customer_name}`} className="w-full rounded-xl object-cover" />
            </Card>
          )}
          {markers.length > 0 && (
            <MapView label="Work order location" height={240} markers={markers}
              circles={cust.lat != null ? [{ lat: cust.lat, lng: cust.lng, radius: ci?.radius_m || 500 }] : []} />
          )}
        </div>
      </div>
      <Reschedule open={resched} onOpenChange={setResched} wo={w} onDone={reload} />
      <FormDialog open={cancelling} onOpenChange={setCancelling} title={`Cancel ${w.number}?`} submitLabel="Cancel work order"
        busy={busy === "cancel"} onSubmit={cancel} description="The engineer is told. The ticket stays open.">
        <Input label="Reason" required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} />
      </FormDialog>
    </>
  );
}
