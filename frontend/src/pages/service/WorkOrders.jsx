import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { fmtDateTime, plural } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Button, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status, label } from "@/components/biz";
import { cn } from "@/lib/utils";
import { usePhone } from "@/components/feed/phone";
import { WO_STATUSES, isoDay, listOf, useIsManager, woType } from "./common";

const monday = (d) => { const x = new Date(d); x.setHours(0, 0, 0, 0); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const hhmm = (iso) => new Date(iso).toLocaleTimeString("en-PH", { hour: "numeric", minute: "2-digit" });
const DOT = { scheduled: "border-jb/40 bg-jb/10", en_route: "border-jb/40 bg-jb/10", on_site: "border-amber-400/40 bg-amber-400/10", completed: "border-emerald-500/30 bg-emerald-500/10", cancelled: "border-white/10 bg-white/[0.03] opacity-60" };

/** SVC-05: one row per engineer, one column per day. */
function Week({ engineerId }) {
  const [start, setStart] = useState(() => monday(new Date()));
  const days = [...Array(7)].map((_, i) => addDays(start, i));
  const { data, error } = useApi("/service/work-orders", { from: isoDay(start), to: isoDay(addDays(start, 6)), engineer_id: engineerId || undefined, limit: 500 });
  const grid = useMemo(() => {
    const rows = {};
    listOf(data).forEach((w) => {
      const k = w.engineer?.id || "none";
      rows[k] = rows[k] || { name: w.engineer?.name || "Unassigned", days: {} };
      const d = isoDay(w.scheduled_start);
      (rows[k].days[d] = rows[k].days[d] || []).push(w);
    });
    Object.values(rows).forEach((r) => Object.values(r.days).forEach((l) => l.sort((a, b) => a.scheduled_start.localeCompare(b.scheduled_start))));
    return Object.entries(rows).sort((a, b) => a[1].name.localeCompare(b[1].name));
  }, [data]);
  const today = isoDay(new Date());
  const phone = usePhone();
  // OPS-15: on a phone the week is a row of day buttons and one day's visits, opening on today
  const [picked, setPicked] = useState(null);
  const inWeek = days.some((d) => isoDay(d) === today);
  const day = picked && days.some((d) => isoDay(d) === picked) ? picked : inWeek ? today : isoDay(start);
  return (
    <section aria-label="Week schedule" className="mb-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h2 className="card-title">Week of {start.toLocaleDateString("en-PH", { month: "short", day: "numeric" })}</h2>
        <div className="flex gap-1">
          <Button variant="ghost" aria-label="Previous week" onClick={() => setStart(addDays(start, -7))}><ChevronLeft size={15} /></Button>
          <Button variant="ghost" onClick={() => setStart(monday(new Date()))}>This week</Button>
          <Button variant="ghost" aria-label="Next week" onClick={() => setStart(addDays(start, 7))}><ChevronRight size={15} /></Button>
        </div>
      </div>
      <Alert>{error}</Alert>
      {phone ? (
        <div className="card p-3">
          <div className="grid grid-cols-7 gap-1" role="group" aria-label="Day">
            {days.map((d) => {
              const k = isoDay(d);
              const n = grid.reduce((a, [, r]) => a + (r.days[k]?.length || 0), 0);
              return (
                <button key={k} type="button" aria-pressed={k === day} onClick={() => setPicked(k)}
                  aria-label={`${d.toLocaleDateString("en-US", { weekday: "long", month: "short", day: "numeric" })}, ${plural(n, "visit")}`}
                  className={cn("flex min-h-[44px] flex-col items-center justify-center rounded-xl text-xs",
                    k === day ? "bg-jb text-white" : k === today ? "bg-jb/10 text-jb-soft" : "bg-white/[0.04] text-white/70")}>
                  <span>{d.toLocaleDateString("en-US", { weekday: "short" })}</span>
                  <span className="font-semibold">{d.getDate()}</span>
                  <span className={cn("mt-0.5 h-1 w-1 rounded-full", n ? (k === day ? "bg-white" : "bg-jb") : "bg-transparent")} aria-hidden />
                </button>
              );
            })}
          </div>
          <div className="mt-3 space-y-3">
            {grid.filter(([, r]) => r.days[day]?.length).map(([k, r]) => (
              <div key={k}>
                <p className="mb-1 text-xs font-semibold text-white/70">{r.name}</p>
                <div className="space-y-1">
                  {r.days[day].map((w) => (
                    <Link key={w.id} to={`/service/work-orders/${w.id}`}
                      className={cn("block rounded-lg border px-3 py-2 text-xs hover:brightness-125", DOT[w.status])}>
                      <span className="block font-semibold text-white/90">{hhmm(w.scheduled_start)}<span className="font-normal text-white/60"> · {woType(w.type)} · {w.number}</span></span>
                      <span className="block truncate text-white/60">{w.customer_name}</span>
                    </Link>
                  ))}
                </div>
              </div>
            ))}
            {data && !grid.some(([, r]) => r.days[day]?.length) && <p className="py-4 text-center text-xs text-white/55">Nothing scheduled on this day.</p>}
          </div>
        </div>
      ) : (
      <div className="card overflow-x-auto" tabIndex={0} role="region" aria-label="Schedule grid">
        <table className="w-full min-w-[900px] table-fixed text-left text-xs">
          <thead>
            <tr className="border-b border-white/[0.06] text-white/55">
              <th className="w-36 px-3 py-2.5 font-semibold">Engineer</th>
              {days.map((d) => (
                <th key={isoDay(d)} className={cn("px-2 py-2.5 font-semibold", isoDay(d) === today && "text-jb-soft")}>
                  {d.toLocaleDateString("en-US", { weekday: "short" })} {d.getDate()}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {grid.map(([k, r]) => (
              <tr key={k} className="border-b border-white/[0.04] last:border-0 align-top">
                <th scope="row" className="px-3 py-2 font-semibold text-white/80">{r.name}</th>
                {days.map((d) => (
                  <td key={isoDay(d)} className={cn("px-1.5 py-1.5", isoDay(d) === today && "bg-jb/[0.04]")}>
                    <div className="space-y-1">
                      {(r.days[isoDay(d)] || []).map((w) => (
                        <Link key={w.id} to={`/service/work-orders/${w.id}`}
                          className={cn("block rounded-lg border px-2 py-1.5 hover:brightness-125", DOT[w.status])}>
                          <span className="block font-semibold text-white/90">{hhmm(w.scheduled_start)}<span className="font-normal text-white/60"> · {woType(w.type)}</span></span>
                          <span className="block truncate text-white/60">{w.customer_name}</span>
                        </Link>
                      ))}
                    </div>
                  </td>
                ))}
              </tr>
            ))}
            {data && !grid.length && <tr><td colSpan={8} className="px-4 py-8 text-center text-white/55">Nothing scheduled this week.</td></tr>}
          </tbody>
        </table>
      </div>
      )}
    </section>
  );
}

export default function WorkOrders() {
  const nav = useNavigate();
  const manager = useIsManager();
  const [status, setStatus] = useState("");
  const [type, setType] = useState("");
  const [eng, setEng] = useState("");
  const { data: engs } = useApi(manager ? "/service/engineers" : null);
  const { data, error, loading } = useApi("/service/work-orders", { status: status || undefined, type: type || undefined, engineer_id: eng || undefined, limit: 200 });
  return (
    <>
      <PageHeader title="Work orders" sub="Repairs, PM visits and installs booked for engineers, with on-site check-in and the after-work report." />
      {manager && (
        <div className="mb-4">
          <Select aria-label="Engineer" className="w-full sm:w-60" value={eng} onChange={(e) => setEng(e.target.value)}
            options={[{ value: "", label: "All engineers" }, ...listOf(engs).map((e) => ({ value: e.user_id, label: e.name }))]} />
        </div>
      )}
      <Week engineerId={eng} />
      <Alert>{error}</Alert>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <h2 className="card-title mr-auto">All work orders</h2>
        <Select aria-label="Status" className="w-full sm:w-40" value={status} onChange={(e) => setStatus(e.target.value)}
          options={[{ value: "", label: "Any status" }, ...WO_STATUSES.map((s) => ({ value: s, label: label(s) }))]} />
        <Select aria-label="Type" className="w-full sm:w-40" value={type} onChange={(e) => setType(e.target.value)}
          options={[{ value: "", label: "Any type" }, { value: "repair", label: "Repair" }, { value: "pm", label: "PM" }, { value: "install", label: "Install" }]} />
      </div>
      <DataTable rows={data?.items || (Array.isArray(data) ? data : undefined)} loading={loading}
        onRowClick={(w) => nav(`/service/work-orders/${w.id}`)}
        empty="No work orders."
        columns={[
          { key: "number", label: "No.", render: (w) => <span className="font-mono text-xs text-white">{w.number}</span> },
          { key: "customer_name", label: "Customer", render: (w) => <><span className="text-white">{w.customer_name}</span><span className="block text-xs text-white/55">{w.serial_no || ""}</span></> },
          { key: "type", label: "Type", render: (w) => woType(w.type) },
          { key: "engineer", label: "Engineer", render: (w) => w.engineer?.name },
          { key: "scheduled_start", label: "Scheduled", render: (w) => <span className="whitespace-nowrap">{fmtDateTime(w.scheduled_start)}</span> },
          { key: "status", label: "Status", render: (w) => <span className="inline-flex flex-wrap items-center gap-1.5"><Status value={w.status} />{w.checkin?.in_radius === false && <span className="text-xs font-semibold text-amber-300">Outside check-in radius</span>}</span> },
        ]} />
    </>
  );
}
