// CSX-03/05 machine and technical data for the customer's engineers (read only).
import { useState } from "react";
import { Link, Route, Routes, useParams } from "react-router-dom";
import { Alert, Input } from "@/components/ui";
import { usePortal, BackLink, Facts, fmtDate, Header, Panel, Pill, RowList, usePortalApi, PortalNotFound } from "@/pages/portal/ui";

function MachineList() {
  const [q, setQ] = useState("");
  const { data, error, loading } = usePortalApi("/machines", { q: q || undefined });
  return (
    <>
      <Header title="Machines" sub="Equipment JB Elite installed and services at your sites" />
      <Input label="Search machines" placeholder="Serial, model or site" className="mb-4 max-w-md" value={q} onChange={(e) => setQ(e.target.value)} />
      <RowList label="Machines" items={data?.items} loading={loading} error={error} empty="No machines on record."
        to={(m) => `/portal/machines/${encodeURIComponent(m.serial_no)}`}
        render={(m) => (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="font-semibold text-white">{m.model}</p>
              <p className="text-xs text-white/65">Serial {m.serial_no}{m.site ? ` · ${m.site}` : ""}</p>
            </div>
            {m.open_tickets > 0 && <Pill value="open">{m.open_tickets} open ticket{m.open_tickets === 1 ? "" : "s"}</Pill>}
          </div>
        )} />
    </>
  );
}

function MachineDetail() {
  const { serial } = useParams();
  const { me } = usePortal();
  const { data: m, error } = usePortalApi(`/machines/${encodeURIComponent(serial)}`);
  if (error) return <><BackLink to="/portal/machines">Back to machines</BackLink><Alert>{error}</Alert></>;
  if (!m) return null;
  return (
    <>
      <BackLink to="/portal/machines">Back to machines</BackLink>
      <Header title={m.model} sub={`Serial ${m.serial_no}`}
              actions={me.sections.includes("tickets") && (
                <Link to={`/portal/tickets/new?serial=${encodeURIComponent(m.serial_no)}`}
                      className="rounded-xl bg-jb px-4 py-2 text-sm font-semibold text-black hover:bg-jb-soft">Report a problem</Link>)} />
      <div className="space-y-4">
        <Panel>
          <Facts items={[["Manufacturer", m.manufacturer], ["Installed", fmtDate(m.install_date)], ["Site", m.site]]} />
        </Panel>
        <Panel title="Parts due for replacement">
          {m.parts.length ? (
            <ul className="divide-y divide-white/[0.06]">
              {m.parts.slice(0, 10).map((p) => (
                <li key={p.sku} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                  <span className="min-w-0">
                    <span className="block text-white">{p.description}</span>
                    <span className="block text-xs text-white/60">Due around {fmtDate(p.predicted_due)}</span>
                  </span>
                  <Pill value={p.risk}>{p.days_left < 0 ? "overdue" : `${p.risk} risk`}</Pill>
                </li>
              ))}
            </ul>
          ) : <p className="text-sm text-white/65">No predictions yet.</p>}
          <p className="mt-3 text-xs text-white/60">Estimates from service history and typical part life. Your JB Elite engineer confirms on site.</p>
        </Panel>
        {m.tickets && (
          <Panel title="Tickets for this machine">
            <RowList label="Machine tickets" items={m.tickets} empty="No tickets for this machine."
              to={(t) => `/portal/tickets/${t.id}`}
              render={(t) => (
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="min-w-0"><span className="block text-white">{t.subject}</span>
                    <span className="block text-xs text-white/60">{t.number} · {fmtDate(t.created_at)}</span></span>
                  <Pill value={t.status} />
                </div>
              )} />
          </Panel>
        )}
      </div>
    </>
  );
}

export default function Machines() {
  return (
    <Routes>
      <Route index element={<MachineList />} />
      <Route path=":serial" element={<MachineDetail />} />
      <Route path="*" element={<PortalNotFound />} />
    </Routes>
  );
}
