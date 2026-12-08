import { useRef, useState } from "react";
import { Upload } from "lucide-react";
import { api, fileUrl } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, SectionTabs, useAction } from "@/components/biz";
import { Route, Routes } from "react-router-dom";
import { CompanySelect, Figure, Figures, thisMonth, timeOf, todayIso } from "./common";

/** P11.1: the geo-tagged clock-in photo and where it was taken, with its GPS accuracy. */
function ClockProof({ rec }) {
  const photo = rec?.clock_in_photo;
  const geo = rec?.clock_in_geo;
  if (!photo && !geo) return <span className="text-white/40">-</span>;
  const vague = geo?.accuracy_m > 150;
  return (
    <span className="flex items-center gap-3" onClick={(e) => e.stopPropagation()} role="presentation">
      {photo && (
        <a href={fileUrl(photo.id)} target="_blank" rel="noreferrer" aria-label={`Open clock-in photo of ${rec.employee_name || "employee"}`}>
          <img src={fileUrl(photo.id)} alt="" className="h-10 w-14 rounded-md object-cover" loading="lazy" />
        </a>
      )}
      {geo && (
        <a href={`https://www.openstreetmap.org/?mlat=${geo.lat}&mlon=${geo.lng}#map=17/${geo.lat}/${geo.lng}`} target="_blank" rel="noreferrer"
           className={`text-xs hover:underline ${vague ? "text-amber-300" : "text-white/65"}`}>
          {geo.lat.toFixed(4)}, {geo.lng.toFixed(4)} · {Math.round(geo.accuracy_m ?? 0)} m
        </a>
      )}
    </span>
  );
}

export const ATT_TONE = { present: "green", late: "amber", absent: "red", leave: "blue", no_record: "neutral", holiday: "neutral", rest_day: "neutral" };
export const ST = ({ v }) => <Badge tone={ATT_TONE[v] || "neutral"}>{(v || "").replace("_", " ")}</Badge>;

function Board() {
  const { can } = useAuth();
  const [day, setDay] = useState(todayIso());
  const [company, setCompany] = useState("");
  const { data, loading, error, reload } = useApi("/hr/attendance/board", { on: day, company_id: company || undefined });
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
  return (
    <>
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
          { key: "status", label: "Status", render: (r) => <ST v={r.status} /> },
          { key: "in", label: "In", render: (r) => timeOf(r.record?.time_in) },
          { key: "out", label: "Out", render: (r) => timeOf(r.record?.time_out) },
          { key: "proof", label: "Clock-in photo and place", render: (r) => <ClockProof rec={r.record} /> },
          { key: "late", label: "Late", className: "text-right", render: (r) => (r.record?.late_minutes ? `${r.record.late_minutes} min` : "-") },
          { key: "hours", label: "Hours", className: "text-right", render: (r) => r.record?.hours || "-" },
        ]} />
      <p className="mt-3 text-xs text-white/45">CSV columns: employee_no, date (YYYY-MM-DD), time_in, time_out (HH:MM), status (optional). Clock-ins later than the shift start plus grace count as late (the grace minutes come from the attendance policy).</p>
      {f && (
        <FormDialog open onOpenChange={() => setF(null)} title={`Correct ${f.name}, ${day}`} busy={busy === "s"} onSubmit={save}>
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
          { key: "present", label: "Present", className: "text-right" },
          { key: "late", label: "Late", className: "text-right", render: (r) => <span className={r.late ? "text-amber-300" : ""}>{r.late}</span> },
          { key: "late_minutes", label: "Late min", className: "text-right" },
          { key: "absent", label: "Absent", className: "text-right", render: (r) => <span className={r.absent ? "text-red-300" : ""}>{r.absent}</span> },
          { key: "leave", label: "Leave", className: "text-right" },
          { key: "hours", label: "Hours", className: "text-right" },
          { key: "ot_hours", label: "OT h", className: "text-right" },
        ]} />
    </>
  );
}

export default function Attendance() {
  return (
    <>
      <SectionTabs tabs={[{ to: "/hr/attendance", label: "Daily board", end: true }, { to: "/hr/attendance/summary", label: "Monthly summary" }]} />
      <Routes>
        <Route index element={<Board />} />
        <Route path="summary" element={<Summary />} />
      </Routes>
    </>
  );
}
