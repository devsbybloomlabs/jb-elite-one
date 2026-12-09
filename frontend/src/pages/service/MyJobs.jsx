import { Link } from "react-router-dom";
import { LocateFixed, MapPin } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Empty, PageHeader } from "@/components/ui";
import { Status, useAction } from "@/components/biz";
import { Priority, SlaChip, WO_OPEN, isoDay, listOf, woType } from "./common";

/** SVC-04: the engineer shares a position ping so dispatch sees where they are. */
function ShareLocation() {
  const [run, busy] = useAction();
  const share = () => run("loc", () => new Promise((resolve, reject) => {
    if (!navigator.geolocation) { reject(new Error("This device has no location service.")); return; }
    navigator.geolocation.getCurrentPosition(
      (p) => api.post("/service/me/location", { lat: p.coords.latitude, lng: p.coords.longitude, accuracy_m: Math.round(p.coords.accuracy || 0) }).then(resolve, reject),
      (e) => reject(new Error(e.code === 1 ? "Location permission is off. Allow location for this site." : "Could not get your location.")),
      { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 },
    );
  }), "Location shared with dispatch");
  return <Button variant="ghost" busy={busy === "loc"} onClick={share}><LocateFixed size={15} /> Share my location</Button>;
}

/** The engineer's day: open work orders first (today on top), then assigned tickets. */
export default function MyJobs() {
  const { data, error } = useApi("/service/me/jobs");
  const today = isoDay(new Date());
  // server order: today and upcoming first (soonest first), then past-due jobs (most recent first)
  const wos = listOf(data?.work_orders).filter((w) => WO_OPEN.includes(w.status));
  const done = listOf(data?.work_orders).filter((w) => !WO_OPEN.includes(w.status)).slice(0, 10);
  const tickets = listOf(data?.tickets);
  return (
    <>
      <PageHeader title="My jobs" sub="Your work orders and tickets. Check in on site, then file the after-work report."
        actions={<ShareLocation />} />
      <Alert>{error}</Alert>
      <section aria-label="Work orders" className="mb-6">
        <h2 className="mb-3 text-sm font-semibold text-white/70">Work orders</h2>
        {data && !wos.length && <Empty>No open work orders.</Empty>}
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {wos.map((w) => {
            const isToday = isoDay(w.scheduled_start) === today;
            return (
              <li key={w.id}>
                <Link to={`/service/work-orders/${w.id}`} className={`card flex flex-col gap-2 p-4 transition hover:bg-white/[0.04] ${isToday ? "ring-1 ring-jb/40" : ""}`}>
                  <div className="flex items-start justify-between gap-2">
                    <p className="font-semibold leading-snug">{w.customer_name}</p>
                    <Status value={w.status} />
                  </div>
                  <p className="text-xs text-white/50">{w.number} · {woType(w.type)} · {isToday ? `Today ${new Date(w.scheduled_start).toLocaleTimeString("en-PH", { hour: "numeric", minute: "2-digit" })}` : fmtDateTime(w.scheduled_start)}</p>
                  {w.ticket_subject && <div className="line-clamp-2 text-sm text-white/85">{w.ticket_subject}{w.priority && w.priority !== "normal" ? <> <Priority value={w.priority} /></> : null}</div>}
                  {w.serial_no && <p className="text-sm text-white/70">{w.serial_no}{w.model ? ` · ${w.model}` : ""}</p>}
                  {w.address && <p className="line-clamp-1 text-xs text-white/55">{typeof w.address === "string" ? w.address : [w.address.line1, w.address.city].filter(Boolean).join(", ")}</p>}
                  <p className="flex items-center gap-2 text-xs text-jb-soft">
                    <MapPin size={14} /> {w.status === "on_site" ? "On site: file the report" : "Tap to check in"}
                  </p>
                </Link>
              </li>
            );
          })}
        </ul>
      </section>
      <section aria-label="My tickets" className="mb-6">
        <h2 className="mb-3 text-sm font-semibold text-white/70">Tickets</h2>
        {data && !tickets.length && <Empty>No tickets assigned to you.</Empty>}
        <ul className="card divide-y divide-white/[0.05]">
          {tickets.map((t) => (
            <li key={t.id}>
              <Link to={`/service/tickets/${t.id}`} className="flex flex-wrap items-center gap-2 px-4 py-3 text-sm hover:bg-white/[0.03]">
                <span className="font-mono text-xs text-white/60">{t.number}</span>
                <span className="min-w-0 flex-1 truncate">{t.subject}<span className="block truncate text-xs text-white/55">{t.customer_name}</span></span>
                <Priority value={t.priority} /><Status value={t.status} /><SlaChip ticket={t} />
              </Link>
            </li>
          ))}
        </ul>
      </section>
      {done.length > 0 && (
        <section aria-label="Recently completed">
          <h2 className="mb-3 text-sm font-semibold text-white/70">Recently completed</h2>
          <ul className="card divide-y divide-white/[0.05]">
            {done.map((w) => (
              <li key={w.id}>
                <Link to={`/service/work-orders/${w.id}`} className="flex items-center gap-2 px-4 py-3 text-sm hover:bg-white/[0.03]">
                  <span className="font-mono text-xs text-white/60">{w.number}</span>
                  <span className="min-w-0 flex-1 truncate">{w.customer_name}</span><Status value={w.status} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}
