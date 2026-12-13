// CSX-04 order status and delivery tracking.
import { useState } from "react";
import { Route, Routes, useParams } from "react-router-dom";
import { Check, Truck } from "lucide-react";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { Alert, Input, Select } from "@/components/ui";
import { cn } from "@/lib/utils";
import { BackLink, Facts, fmtDate, Header, Pager, Panel, Pill, RowList, usePortalApi, PortalNotFound } from "@/pages/portal/ui";

const LIMIT = 20;

function OrderList() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [skip, setSkip] = useState(0);
  const { data, error, loading } = usePortalApi("/orders", { q: q || undefined, status: status || undefined, limit: LIMIT, skip });
  return (
    <>
      <Header title="Orders" sub="Order status and deliveries for your company" />
      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_200px]">
        <Input label="Search orders" placeholder="Order or PO number" value={q} onChange={(e) => { setQ(e.target.value); setSkip(0); }} />
        <Select label="Show" value={status} onChange={(e) => { setStatus(e.target.value); setSkip(0); }}
                options={[{ value: "", label: "All orders" }, { value: "open", label: "Open" }, { value: "delivered", label: "Delivered" }]} />
      </div>
      <RowList label="Orders" items={data?.items} loading={loading} error={error} empty="No orders found."
        to={(o) => `/portal/orders/${o.id}`}
        render={(o) => (
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <div className="min-w-0">
              <p className="font-semibold text-white">{o.number}</p>
              <p className="text-xs text-white/65">Your PO {o.customer_po || "-"} · ordered {fmtDate(o.po_date)}</p>
              {o.latest_shipment?.tracking_no && (
                <p className="mt-0.5 flex items-center gap-1 text-xs text-white/75">
                  <Truck size={12} aria-hidden="true" /> {o.latest_shipment.carrier} {o.latest_shipment.tracking_no}
                </p>
              )}
            </div>
            <div className="sm:text-right">
              <Pill value={o.status}>{o.status_text}</Pill>
              <p className="mt-1 text-xs text-white/65">
                {o.delivered_date ? `Delivered ${fmtDate(o.delivered_date)}` : o.expected_date ? `Expected ${fmtDate(o.expected_date)}` : ""}
              </p>
            </div>
          </div>
        )} />
      <Pager total={data?.total} skip={skip} limit={LIMIT} onChange={setSkip} />
    </>
  );
}

function Milestones({ items }) {
  return (
    <ol aria-label="Order progress" className="grid grid-cols-2 gap-3 sm:grid-cols-4">
      {items.map((m) => (
        <li key={m.key} className="flex items-start gap-2">
          <span className={cn("mt-0.5 grid h-5 w-5 shrink-0 place-items-center rounded-full",
            m.done ? "bg-jb text-black" : m.partial ? "border-2 border-jb" : "border border-white/30")}>
            {m.done && <Check size={12} aria-hidden="true" />}
            {!m.done && m.partial && <span className="h-2 w-2 rounded-full bg-jb" aria-hidden="true" />}
          </span>
          <span>
            <span className="block text-sm font-semibold text-white">{m.label}<span className="sr-only">{m.done ? " (done)" : m.partial ? " (in part)" : " (not yet)"}</span></span>
            {m.date && <span className="block text-xs text-white/65">{fmtDate(m.date)}</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

function Shipment({ s }) {
  return (
    <article className="rounded-xl border border-white/10 p-4" aria-label={`Shipment ${s.number}`}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="font-semibold text-white">{s.number}</p>
          <p className="text-sm text-white/75">{s.carrier || "Carrier"}{s.tracking_no ? ` · tracking ${s.tracking_no}` : ""}</p>
        </div>
        <Pill value={s.status} />
      </div>
      <Facts className="mt-3" items={[["Dispatched", fmtDate(s.dispatched_date)], ["Carrier ETA", fmtDate(s.eta)],
        ["Delivered", fmtDate(s.delivered_date)]]} />
      {s.events.length > 0 && (
        <ol aria-label="Tracking updates" className="mt-4 space-y-2 border-l border-white/15 pl-4">
          {s.events.map((e, i) => (
            <li key={i} className="text-sm">
              <p className="text-white/90">{e.description || e.status?.replace(/_/g, " ")}</p>
              <p className="text-xs text-white/60">{fmtDateTime(e.at)}{e.location ? ` · ${e.location}` : ""}</p>
            </li>
          ))}
        </ol>
      )}
    </article>
  );
}

function OrderDetail() {
  const { id } = useParams();
  const { data: o, error } = usePortalApi(`/orders/${id}`);
  if (error) return <><BackLink to="/portal/orders">Back to orders</BackLink><Alert>{error}</Alert></>;
  if (!o) return null;
  return (
    <>
      <BackLink to="/portal/orders">Back to orders</BackLink>
      <Header title={o.number} sub={`Your PO ${o.customer_po || "-"}`} actions={<Pill value={o.status}>{o.status_text}</Pill>} />
      <div className="space-y-4">
        <Panel>
          <Milestones items={o.milestones} />
          {o.delayed && <p className="mt-3 text-sm text-amber-300">This order is running later than planned. Expected {fmtDate(o.expected_date)}.</p>}
        </Panel>
        <Panel title="Details">
          <Facts items={[["Ordered", fmtDate(o.po_date)], ["Expected delivery", fmtDate(o.expected_date)],
            ["Delivered", fmtDate(o.delivered_date)], o.prices && ["Order total", fmtMoney(o.total_minor, o.currency)]]} />
        </Panel>
        <Panel title={`Deliveries (${o.shipments.length})`}>
          {o.shipments.length ? <div className="space-y-3">{o.shipments.map((s) => <Shipment key={s.id} s={s} />)}</div>
            : <p className="text-sm text-white/65">Nothing has shipped yet.</p>}
        </Panel>
        <Panel title="Items">
          <ul className="divide-y divide-white/[0.06]">
            {o.lines.map((l, i) => (
              <li key={i} className="flex flex-wrap justify-between gap-2 py-2.5 text-sm">
                <span className="min-w-0">
                  <span className="block text-white">{l.description}</span>
                  <span className="block text-xs text-white/60">{l.sku}</span>
                </span>
                <span className="text-right text-white/85">
                  {l.shipped_qty || 0} of {l.qty} shipped
                  {o.prices && <span className="block text-xs text-white/60">{fmtMoney(l.line_total_minor, o.currency)}</span>}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </>
  );
}

export default function Orders() {
  return (
    <Routes>
      <Route index element={<OrderList />} />
      <Route path=":id" element={<OrderDetail />} />
      <Route path="*" element={<PortalNotFound />} />
    </Routes>
  );
}
