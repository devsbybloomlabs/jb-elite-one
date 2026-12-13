import { useRef, useState } from "react";
import { ArrowRight, Upload } from "lucide-react";
import { api, attendancePhotoUrl } from "@/lib/api";
import PlaceButton from "@/components/PlaceButton";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, SectionTabs, useAction } from "@/components/biz";
import { Link, Route, Routes, useSearchParams } from "react-router-dom";
import { offlineNote } from "@/lib/offline";
import { CompanySelect, Figure, Figures, thisMonth, timeOf, todayIso } from "./common";
import { NotFound } from "@/components/layout/RouteNotice";
import { fmtDay } from "../dayText";

const CHECK = {
  match: ["green", "Photo matched"], accepted: ["green", "Photo accepted"], unsure: ["amber", "Photo unsure"],
  mismatch: ["amber", "Photo unsure"], flagged: ["red", "Photo flagged"],
};

/** P18C: how the clock-in photo compared with the profile photo. Only a result worth a word is shown. */
function PhotoCheck({ fc }) {
  const c = fc && CHECK[fc.status];
  if (!c) return null;
  return <span title="Photo check"><Badge tone={c[0]}>{c[1]}</Badge></span>;
}

/** P11.1: the geo-tagged clock-in photo and where it was taken. The place opens an in-app map with the photo (P14B). */
export function ClockProof({ rec, name }) {
  const photo = rec?.clock_in_photo;
  const geo = rec?.clock_in_geo;
  if (!photo && !geo) return <span className="text-white/40">-</span>;
  const url = photo && rec.id ? attendancePhotoUrl(rec.id, "in") : null;
  return (
    <span className="flex items-center gap-3" onClick={(e) => e.stopPropagation()} role="presentation">
      {url && (
        <a href={url} target="_blank" rel="noreferrer" aria-label={`Open clock-in photo of ${name || rec.employee_name || "employee"}`}>
          <img src={url} alt="" className="h-10 w-14 rounded-md object-cover" loading="lazy" />
        </a>
      )}
      {geo && <PlaceButton geo={geo} photoUrl={url} who={name || rec.employee_name} when={`Clock-in ${timeOf(rec.time_in)}, ${fmtDay(rec.date)}`} title="Where they clocked in" />}
      <PhotoCheck fc={rec.face_check} />
    </span>
  );
}

// P20: why a clock was flagged, in plain words (the hover title says more)
export const FLAG = {
  offline_on_time: ["On time only offline", "Sent offline before the shift start but reached the server after it"],
  offline_late: ["Sent very late", "It reached the server days after it happened"],
  clock_skew: ["Phone clock ahead", "The phone's clock was ahead, so the time it arrived is kept"],
  past_day: ["Closes an earlier day", "A clock-out sent offline that closes an earlier day"],
  outside_fence: ["Outside the office area", "Clocked in outside the office or site area"],
  mocked_location: ["Location may be faked", "The phone reported a mock location"],
  low_accuracy: ["Rough location", "The location was not accurate"],
  approximate_only: ["Approximate location", "Only an approximate location was shared"],
  no_photo: ["No photo", "Sent without a photo"],
};
const hhmm = (t) => (t ? new Intl.DateTimeFormat("en-PH", { hour: "numeric", minute: "2-digit" }).format(new Date(t)) : "");

/** Flags on a day's clock-in and clock-out, plus clock events held for HR (sent offline but not applied). */
export function ClockFlags({ rec, forHr = false }) {
  const flags = [...new Set([...(rec?.clock_in_flags || []), ...(rec?.clock_out_flags || [])])].filter((f) => FLAG[f]);
  const held = rec?.offline_events || [];
  if (!flags.length && !held.length) return null;
  return (
    <span className="flex flex-wrap gap-1.5">
      {flags.map((f) => <span key={f} title={FLAG[f][1]}><Badge tone="amber">{FLAG[f][0]}</Badge></span>)}
      {held.map((ev, i) => (
        <span key={`${ev.action}-${i}`} title={ev.reason}>
          <Badge tone="red">{forHr ? `Held clock-${ev.action} ${hhmm(ev.at)}` : `Clock-${ev.action} ${hhmm(ev.at)} waits for HR`}</Badge>
        </span>
      ))}
    </span>
  );
}

export const ATT_TONE = { present: "green", late: "amber", absent: "red", leave: "blue", no_record: "neutral", holiday: "neutral", rest_day: "neutral" };
export const ST = ({ v }) => <Badge tone={ATT_TONE[v] || "neutral"}>{(v || "").replace("_", " ")}</Badge>;

function Board() {
  const { can } = useAuth();
  const [sp] = useSearchParams();
  const [day, setDay] = useState(() => (/^\d{4}-\d{2}-\d{2}$/.test(sp.get("on") || "") ? sp.get("on") : todayIso()));  // P21 C: the Overview links to a day
  const [company, setCompany] = useState("");
  const { data, loading, error, reload } = useApi("/hr/attendance/board", { on: day, company_id: company || undefined });
  // P20: offline clock events waiting for HR (held, on time only offline, very late)
  const { data: checks } = useApi(can("hr", "approve") ? "/ai/reviews" : null, { action: "offline_review", mine: false, limit: 100 });
  const [run, busy] = useAction();
  const [f, setF] = useState(null);
  const file = useRef(null);
  const save = async () => {
    if (await run("s", () => api.put("/hr/attendance", { employee_id: f.employee_id, date: day, time_in: f.time_in || null,
      time_out: f.time_out || null, status: f.status || null }), "Saved")) { setF(null); reload(); }
  };
  const upload = async (fl) => {
    if (!fl) return;
    const fd = new FormData();
    fd.append("file", fl);
    const r = await run("up", () => api.post("/hr/attendance/import", fd), (res) => `${res.data.imported} records imported${res.data.errors.length ? `, ${res.data.errors.length} rows skipped` : ""}`);
    if (file.current) file.current.value = "";
    if (r) reload();
  };
  const c = data?.counts || {};
  const looks = checks?.items?.length || 0;
  return (
    <>
      {looks > 0 && (
        <Link to="/ai/reviews?kind=offline_review" className="mb-4 flex min-h-11 items-center justify-between gap-3 rounded-2xl bg-amber-400/10 px-4 py-2.5 text-[14px] text-amber-200 light:text-amber-800 hover:bg-amber-400/15">
          <span>{looks === 1 ? "1 clock-in or clock-out done offline needs a look" : `${looks >= 100 ? "100+" : looks} clock-ins or clock-outs done offline need a look`}</span>
          <ArrowRight size={16} aria-hidden className="shrink-0" />
        </Link>
      )}
      <PageHeader title="Attendance" sub="Daily board from clock-ins, the biometric import and HR corrections."
        actions={can("hr", "edit") && (
          <>
            <input ref={file} type="file" accept=".csv" className="hidden" aria-label="Attendance CSV" onChange={(e) => upload(e.target.files?.[0])} />
            <Button variant="ghost" busy={busy === "up"} onClick={() => file.current?.click()}><Upload size={15} /> Import CSV</Button>
          </>
        )} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Input label="Day" type="date" className="w-44" value={day} onChange={(e) => setDay(e.target.value)} />
        <CompanySelect all value={company} onChange={setCompany} />
      </div>
      <Figures label="Attendance today">
        <Figure label="Present" value={(c.present || 0) + (c.late || 0)} note={`${c.late || 0} late`} />
        <Figure label="On leave" value={c.leave || 0} tone="blue" />
        <Figure label="Absent" value={c.absent || 0} tone={c.absent ? "red" : undefined} />
        <Figure label="No record yet" value={c.no_record || 0} />
      </Figures>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items} rowKey="employee_id" loading={loading} exportDataset="attendance"
        onRowClick={can("hr", "edit") ? (r) => setF({ employee_id: r.employee_id, name: r.name, status: r.record?.status || "",
          time_in: r.record?.time_in ? new Date(r.record.time_in).toTimeString().slice(0, 5) : "",
          time_out: r.record?.time_out ? new Date(r.record.time_out).toTimeString().slice(0, 5) : "" }) : undefined}
        columns={[
          { key: "name", label: "Employee", render: (r) => <><span className="text-white">{r.name}</span><span className="block text-xs text-white/45">{r.department} · {r.company_id}</span></> },
          { key: "status", label: "Status", className: "whitespace-nowrap", render: (r) => <ST v={r.status} /> },
          { key: "in", label: "In", className: "whitespace-nowrap", render: (r) => <>{timeOf(r.record?.time_in)}{r.record?.clock_in_offline && <span className="block max-w-[11rem] whitespace-normal text-[11px] text-white/45">{offlineNote(r.record, "clock_in_offline")}</span>}</> },
          { key: "out", label: "Out", className: "whitespace-nowrap", render: (r) => <>{timeOf(r.record?.time_out)}{r.record?.clock_out_offline && <span className="block max-w-[11rem] whitespace-normal text-[11px] text-white/45">{offlineNote(r.record, "clock_out_offline")}</span>}</> },
          { key: "proof", label: "Clock-in photo and place", render: (r) => <span className="flex flex-col gap-1.5"><ClockProof rec={r.record} name={r.name} /><ClockFlags rec={r.record} forHr /></span> },
          { key: "late", label: "Late", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.record?.late_minutes ? `${r.record.late_minutes} min` : "-") },
          { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums", render: (r) => r.record?.hours || "-" },
        ]} />
      <p className="mt-3 text-xs text-white/45">CSV columns: employee_no, date (YYYY-MM-DD), time_in, time_out (HH:MM), status (optional). Clock-ins later than the shift start plus grace count as late (the grace minutes come from the attendance policy).</p>
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title={`Correct ${f.name}, ${fmtDay(day)}`} busy={busy === "s"} onSubmit={save}>
          <div className="grid gap-3 sm:grid-cols-3">
            <Input label="Time in" type="time" value={f.time_in} onChange={(e) => setF({ ...f, time_in: e.target.value })} />
            <Input label="Time out" type="time" value={f.time_out} onChange={(e) => setF({ ...f, time_out: e.target.value })} />
            <Select label="Status" value={f.status} onChange={(e) => setF({ ...f, status: e.target.value })}
              options={[{ value: "", label: "From the times" }, "present", "late", "absent", "leave", "holiday", "rest_day"]} />
          </div>
        </FormDialog>
      )}
    </>
  );
}

function Summary() {
  const [month, setMonth] = useState(thisMonth());
  const [company, setCompany] = useState("");
  const { data, loading, error } = useApi("/hr/attendance/summary", { month, company_id: company || undefined });
  return (
    <>
      <PageHeader title="Monthly summary" sub={data ? `${data.working_days_to_date} working days so far in ${data.month}.` : ""} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Input label="Month" type="month" className="w-44" value={month} onChange={(e) => setMonth(e.target.value)} />
        <CompanySelect all value={company} onChange={setCompany} />
      </div>
      <DataTable rows={data?.items} rowKey="employee_id" loading={loading} error={error}
        columns={[
          { key: "name", label: "Employee", render: (r) => <><span className="text-white">{r.name}</span><span className="block text-xs text-white/45">{r.department}</span></> },
          { key: "present", label: "Present", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "late", label: "Late", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className={r.late ? "text-amber-300" : ""}>{r.late}</span> },
          { key: "late_minutes", label: "Late min", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "absent", label: "Absent", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className={r.absent ? "text-red-300" : ""}>{r.absent}</span> },
          { key: "leave", label: "Leave", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "hours", label: "Hours", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "ot_hours", label: "OT h", className: "whitespace-nowrap text-right tabular-nums" },
        ]} />
    </>
  );
}

/** P21 C: clock-ins with a flag in the last days (GET /hr/attendance/flagged), the Overview's "Flagged clock-ins". */
function Flagged() {
  const [days, setDays] = useState("7");
  const [company, setCompany] = useState("");
  const { data, loading, error } = useApi("/hr/attendance/flagged", { days, company_id: company || undefined });
  const { data: checks } = useApi("/ai/reviews", { action: "clockin_face_check", limit: 100 });
  const open = checks?.items?.length || 0;
  const total = data?.total ?? 0;
  return (
    <>
      <PageHeader title="Flagged clock-ins" sub={data ? `${total} in the last ${data.days} ${data.days === 1 ? "day" : "days"}. Open a day to correct the record.` : ""} />
      {open > 0 && (
        <Link to="/ai/reviews?kind=clockin_face_check" className="mb-4 flex min-h-11 items-center justify-between gap-3 rounded-2xl bg-amber-400/10 px-4 py-2.5 text-[14px] text-amber-200 light:text-amber-800 hover:bg-amber-400/15">
          <span>{open === 1 ? "1 clock-in photo to check" : `${open >= 100 ? "100+" : open} clock-in photos to check`}</span>
          <ArrowRight size={16} aria-hidden className="shrink-0" />
        </Link>
      )}
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select label="Show" className="w-44" value={days} onChange={(e) => setDays(e.target.value)}
          options={[{ value: "1", label: "Today" }, { value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }]} />
        <CompanySelect all value={company} onChange={setCompany} />
      </div>
      {total > (data?.items?.length || 0) && <p className="mb-3 text-sm text-white/55">Showing the newest {data.items.length}.</p>}
      <DataTable rows={data?.items} loading={loading} error={error} empty="No flagged clock-ins in this period."
        columns={[
          { key: "employee_name", label: "Employee", render: (r) => <><span className="text-white">{r.employee_name}</span><span className="block text-xs text-white/45">{r.department}</span></> },
          { key: "date", label: "Day", className: "whitespace-nowrap", render: (r) => <Link to={`/hr/attendance?on=${r.date}`} className="text-jb-soft hover:underline">{fmtDay(r.date)}</Link> },
          { key: "in", label: "In", className: "whitespace-nowrap", render: (r) => timeOf(r.time_in) },
          { key: "why", label: "Why it is flagged", render: (r) => (
            <span className="flex flex-col gap-1.5">
              <ClockFlags rec={r} forHr />
              {r.out_of_fence_reason && <span className="text-xs text-white/55">Reason given: {r.out_of_fence_reason}</span>}
            </span>
          ) },
          { key: "proof", label: "Clock-in photo and place", render: (r) => <ClockProof rec={r} name={r.employee_name} /> },
        ]} />
    </>
  );
}

export default function Attendance() {
  return (
    <>
      <SectionTabs tabs={[{ to: "/hr/attendance", label: "Daily board", end: true }, { to: "/hr/attendance/flagged", label: "Flagged clock-ins" }, { to: "/hr/attendance/summary", label: "Monthly summary" }]} />
      <Routes>
        <Route index element={<Board />} />
        <Route path="flagged" element={<Flagged />} />
        <Route path="summary" element={<Summary />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </>
  );
}
