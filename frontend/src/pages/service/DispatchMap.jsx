import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Alert, Button, PageHeader } from "@/components/ui";
import { Card, Status, label } from "@/components/biz";
import MapView from "@/pages/field/MapView";
import { CompanySelect } from "@/pages/hr/common";
import { Priority, fmtMinutes, listOf } from "./common";

const ENG_COLOR = { available: "#17C964", on_job: "#1F99DD", on_leave: "#8A8F98", absent: "#F31260" };
const TICKET_COLOR = { low: "#8A8F98", normal: "#E5E7EB", high: "#F5A524", critical: "#F31260" };

/** SVC-08: tickets close to or past their SLA. */
function SlaWatch() {
  const [state, setState] = useState("at_risk");
  const { data, error } = useApi("/service/sla", { state });
  const items = listOf(data);
  return (
    <Card title="SLA watch" actions={
      <div className="flex gap-1" role="group" aria-label="SLA state">
        {["at_risk", "breached"].map((s) => <Button key={s} variant={state === s ? "primary" : "ghost"} className="px-3 py-1.5 text-xs" onClick={() => setState(s)}>{label(s)}</Button>)}
      </div>}>
      <Alert>{error}</Alert>
      {data && !items.length && <p className="text-sm text-white/55">{state === "breached" ? "No tickets past their SLA." : "Nothing close to its SLA."}</p>}
      <ul className="divide-y divide-white/[0.05] text-sm">
        {items.slice(0, 15).map((t) => (
          <li key={t.id}>
            <Link to={`/service/tickets/${t.id}`} className="flex items-center gap-2 py-2 hover:text-white">
              <span className="font-mono text-xs">{t.number}</span>
              <span className="min-w-0 flex-1 truncate text-white/70">{t.customer_name}</span>
              <span className={`whitespace-nowrap text-xs ${t.minutes_left < 0 ? "text-red-300" : "text-amber-300"}`}>
                {t.minutes_left < 0 ? `${fmtMinutes(t.minutes_left)} over` : `${fmtMinutes(t.minutes_left)} left`}
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Card>
  );
}

export default function DispatchMap() {
  const [company, setCompany] = useState("");
  const [show, setShow] = useState("both");
  const { data, error } = useApi("/service/map", { company_id: company || undefined });
  const { data: engs } = useApi("/service/engineers");
  const markers = useMemo(() => {
    const e = (show !== "tickets" ? data?.engineers || [] : []).map((x) => ({
      key: `e-${x.user_id}`, lat: x.lat, lng: x.lng, color: ENG_COLOR[x.status] || "#1F99DD", radius: 9, ring: "#ffffff",
      popup: <div className="space-y-0.5 text-xs"><p className="text-sm font-semibold">{x.name}</p><p>{label(x.status)} · {x.open_jobs} open job(s)</p></div>,
    }));
    const t = (show !== "engineers" ? data?.tickets || [] : []).map((x) => ({
      key: `t-${x.id}`, lat: x.lat, lng: x.lng, color: TICKET_COLOR[x.priority] || "#E5E7EB", radius: 5,
      popup: <div className="space-y-0.5 text-xs"><p className="text-sm font-semibold">{x.number} · {x.customer_name}</p><p>{x.priority} · {label(x.status)}</p><Link to={`/service/tickets/${x.id}`}>Open ticket</Link></div>,
    }));
    return [...t, ...e];
  }, [data, show]);
  const list = listOf(engs).filter((e) => !company || e.company_id === company);
  const counts = list.reduce((a, e) => ({ ...a, [e.status]: (a[e.status] || 0) + 1 }), {});
  return (
    <>
      <PageHeader title="Dispatch and engineer map" sub="Where engineers are, who is free, and where the open tickets are (SVC-04)." />
      <Alert>{error}</Alert>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <CompanySelect all value={company} onChange={setCompany} className="w-full sm:w-56" />
        <div className="flex flex-wrap gap-1" role="group" aria-label="Show on map">
          {[["both", "Engineers and tickets"], ["engineers", "Engineers"], ["tickets", "Tickets"]].map(([k, l]) => (
            <Button key={k} variant={show === k ? "primary" : "ghost"} onClick={() => setShow(k)}>{l}</Button>
          ))}
        </div>
      </div>
      <div className="grid gap-5 xl:grid-cols-[1fr_360px]">
        <div className="min-w-0 space-y-3">
          <MapView label="Engineer and ticket map" markers={markers} heat={show !== "engineers" ? data?.heat : null} height={500} />
          <p className="text-xs text-white/55">
            Large ringed dots are engineers (green available, blue on a job, grey on leave, red absent). Small dots are open tickets coloured by priority; the heat shows where demand is.
          </p>
        </div>
        <div className="min-w-0 space-y-5">
          <Card title="Engineers" actions={<span className="text-xs text-white/50">{counts.available || 0} available · {counts.on_job || 0} on a job</span>}>
            {engs && !list.length && <p className="text-sm text-white/55">No engineers.</p>}
            <ul className="space-y-2 text-sm">
              {list.map((e) => (
                <li key={e.user_id} className="rounded-xl bg-ink-900 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold">{e.name}</p>
                    <Status value={e.status} />
                  </div>
                  <p className="mt-1 text-xs text-white/55">{e.company_id} · {e.open_jobs} open job(s){e.position?.at ? ` · seen ${new Date(e.position.at).toLocaleString("en-PH", { dateStyle: "short", timeStyle: "short" })}` : " · no position yet"}</p>
                  {e.skills?.length > 0 && <p className="mt-0.5 truncate text-xs text-white/55">{e.skills.map((s) => (typeof s === "string" ? s : `${s.skill || s.name}${s.level != null ? ` L${s.level}` : ""}`)).join(", ")}</p>}
                </li>
              ))}
            </ul>
          </Card>
          <SlaWatch />
          {data?.tickets?.some((t) => ["open", "triaged"].includes(t.status)) && (
            <Card title="Waiting for dispatch">
              <ul className="divide-y divide-white/[0.05] text-sm">
                {data.tickets.filter((t) => ["open", "triaged"].includes(t.status)).slice(0, 10).map((t) => (
                  <li key={t.id}><Link to={`/service/tickets/${t.id}`} className="flex items-center gap-2 py-2 hover:text-white">
                    <span className="font-mono text-xs">{t.number}</span><span className="min-w-0 flex-1 truncate text-white/70">{t.customer_name}</span><Priority value={t.priority} />
                  </Link></li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
