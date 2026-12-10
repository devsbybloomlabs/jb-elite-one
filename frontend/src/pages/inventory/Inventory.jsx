import { useId, useState } from "react";
import { NotFound } from "@/components/layout/RouteNotice";
import { Link, Navigate, Route, Routes, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeftRight, SlidersHorizontal } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, fmtMoney } from "@/lib/format";
import { useApi, useDebounced } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/shadcn/sheet";
import { FormDialog, SectionTabs, Status, label, useAction } from "@/components/biz";
import LinkedFilter, { useCompanyName } from "@/components/ui/LinkedFilter";

/** SKU with suggestions as you type, and what is on hand at the chosen location, so nobody adjusts blind. */
function SkuInput({ value, onChange, location, delta }) {
  const dq = useDebounced(value.trim());
  const { data: raw } = useApi(dq ? "/inventory/items" : null, { q: dq, limit: 40 });
  const sugg = raw && { items: [...new Map(raw.items.map((i) => [i.sku, i])).values()].slice(0, 8) };
  const exact = (sugg?.items || []).find((i) => i.sku.toLowerCase() === dq.toLowerCase());
  const { data: detail } = useApi(exact ? `/inventory/items/${exact.sku}` : null);
  const here = detail?.locations?.find((l) => l.location === location);
  let hint;
  if (dq && sugg && !exact) hint = (sugg.items || []).length ? "Pick one of the suggestions." : "No part with this SKU.";
  else if (exact && detail) {
    hint = here ? `${here.qty_on_hand} on hand at ${location}, ${here.available} free.` : `Not stocked at ${location} yet.`;
    if (here && Number.isFinite(delta) && delta !== 0) hint += here.qty_on_hand + delta < 0 ? " That is more than is on hand." : ` After this: ${here.qty_on_hand + delta}.`;
  }
  const list = useId();
  return (
    <>
      <Input label="SKU" required value={value} onChange={onChange} list={list} autoComplete="off" autoFocus={!value} hint={hint} />
      <datalist id={list}>{(sugg?.items || []).map((i) => <option key={i.sku} value={i.sku}>{i.description}</option>)}</datalist>
    </>
  );
}

function AdjustDialog({ open, onOpenChange, onDone, locations, preset }) {
  const [f, setF] = useState({ sku: preset?.sku || "", location: preset?.location || "MNL-WH1", qty: "", reason: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (await run("s", () => api.post("/inventory/adjust", { ...f, qty: parseInt(f.qty, 10) }), "Stock updated")) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Adjust stock" description="Cycle counts, damage or found stock. Use a negative number to remove." busy={busy === "s"} onSubmit={submit}>
      <SkuInput value={f.sku} onChange={set("sku")} location={f.location} delta={parseInt(f.qty, 10)} />
      <div className="grid grid-cols-2 gap-3">
        <Select label="Location" value={f.location} onChange={set("location")} options={locations.map((l) => ({ value: l.id, label: `${l.id} (${l.country})` }))} />
        <Input label="Change in quantity" type="number" required value={f.qty} onChange={set("qty")} />
      </div>
      <Input label="Reason" required value={f.reason} onChange={set("reason")} placeholder="e.g. Cycle count 28 Nov" />
    </FormDialog>
  );
}

function TransferDialog({ open, onOpenChange, onDone, locations, preset }) {
  const [f, setF] = useState({ sku: preset?.sku || "", from_location: preset?.location || "MNL-WH1", to_location: "", qty: "", note: "" });
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async () => {
    if (await run("s", () => api.post("/inventory/transfer", { ...f, qty: parseInt(f.qty, 10) }), "Transfer recorded")) { onOpenChange(false); onDone(); }
  };
  const opts = locations.map((l) => ({ value: l.id, label: `${l.id} (${l.country})` }));
  // OPS-20: "To" never offers the "From" location; changing From to the chosen To clears To
  const toOpts = opts.filter((o) => o.value !== f.from_location);
  const setFrom = (e) => setF({ ...f, from_location: e.target.value, to_location: f.to_location === e.target.value ? "" : f.to_location });
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="Transfer stock" busy={busy === "s"} onSubmit={submit}
      submitDisabled={!f.to_location || f.to_location === f.from_location}>
      <SkuInput value={f.sku} onChange={set("sku")} location={f.from_location} delta={-parseInt(f.qty, 10)} />
      <div className="grid grid-cols-3 gap-3">
        <Select label="From" value={f.from_location} onChange={setFrom} options={opts} />
        <Select label="To" value={f.to_location} onChange={set("to_location")} options={toOpts} placeholder="Choose" />
        <Input label="Quantity" type="number" min="1" required value={f.qty} onChange={set("qty")} />
      </div>
      <Input label="Note" value={f.note} onChange={set("note")} />
    </FormDialog>
  );
}

function ItemSheet({ sku, onClose, onAction, canEdit }) {
  const { data } = useApi(sku ? `/inventory/items/${sku}` : null);
  return (
    <Sheet open={!!sku} onOpenChange={(o) => !o && onClose()}>
      <SheetContent className="w-full overflow-y-auto border-white/10 bg-ink-800 text-white sm:max-w-xl">
        <SheetHeader>
          <SheetTitle className="font-mono text-white">{sku}</SheetTitle>
          <SheetDescription className="text-white/50">{data?.description}</SheetDescription>
        </SheetHeader>
        {data && (
          <div className="mt-5 space-y-5 text-sm">
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-white/40">By location</h3>
              <ul className="space-y-1.5">
                {data.locations.map((l) => (
                  <li key={l.id} className="rounded-lg bg-inset px-3 py-2">
                    <div className="flex items-center justify-between gap-2">
                      <span>{l.location} <span className="text-white/40">{l.country}</span></span>
                      <span className="tabular-nums">{l.available} free · {l.qty_reserved} reserved · {l.qty_on_hand} on hand {l.alert && <Status value={l.alert} />}</span>
                    </div>
                    {canEdit && (
                      <div className="mt-2 flex justify-end gap-2">
                        <Button variant="ghost" className="px-2.5 py-1 text-xs" aria-label={`Adjust ${sku} at ${l.location}`}
                          onClick={() => onAction("adjust", { sku, location: l.location })}><SlidersHorizontal size={13} /> Adjust</Button>
                        <Button variant="ghost" className="px-2.5 py-1 text-xs" aria-label={`Transfer ${sku} from ${l.location}`}
                          onClick={() => onAction("transfer", { sku, location: l.location })}><ArrowLeftRight size={13} /> Transfer</Button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
            {data.reservations.length > 0 && (
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-white/40">Reserved for</h3>
                <ul className="space-y-1 text-white/70">
                  {data.reservations.map((r) => <li key={r.id}>{r.qty} at {r.location} for {label(r.ref_type)} {r.expires_at ? `until ${fmtDateTime(r.expires_at)}` : "(order)"}</li>)}
                </ul>
              </div>
            )}
            <div>
              <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-white/40">Recent movements</h3>
              <ul className="space-y-1 text-white/70">
                {data.movements.map((m) => (
                  <li key={m.id} className="flex justify-between gap-2">
                    <span>{label(m.kind)} at {m.location}{m.note ? ` · ${m.note}` : ""}</span>
                    <span className="shrink-0 tabular-nums">{signedQty(m) > 0 ? "+" : ""}{signedQty(m)} · {fmtDateTime(m.at)}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}

function Stock() {
  const { can } = useAuth();
  // Command Deck links here with ?alert=urgent (below safety stock), ?in_stock=1 (what the inventory value adds up),
  // ?category= (product line) and ?company_id= (P21 D)
  const [params, setParams] = useSearchParams();
  const [f, setF] = useState({ q: params.get("q") || "", location: "", country: "", low: params.get("low") === "1" });
  const alert = ["urgent", "standard"].includes(params.get("alert")) ? params.get("alert") : "";
  const inStock = params.get("in_stock") === "1", category = params.get("category") || "", company = params.get("company_id") || "";
  const coName = useCompanyName();
  const dq = useDebounced(f.q);
  const { data, loading, error, reload } = useApi("/inventory/items", { q: dq || undefined, location: f.location || undefined, country: f.country || undefined,
    low: f.low || undefined, alert: alert || undefined, in_stock: inStock || undefined, category: category || undefined, company_id: company || undefined });
  const linked = [alert === "urgent" ? "At or below safety stock" : alert === "standard" ? "At the reorder point" : null, inStock && "Units on hand",
    category && label(category), company && coName(company)];
  const { data: locs } = useApi("/inventory/locations");
  const { data: sum, reload: reloadSum } = useApi("/inventory/summary");
  const refresh = () => { reload(); reloadSum(); };
  const [dlg, setDlg] = useState(null);
  const [preset, setPreset] = useState(null); // { sku, location } when opened from a part's panel
  const [sku, setSku] = useState(null);
  const [allLocs, setAllLocs] = useState(false);
  const openDlg = (kind, p = null) => { setPreset(p); setDlg(kind); };
  const locations = locs?.items || [];
  return (
    <>
      <PageHeader title="Stock" sub="Live stock by location and country. Free = on hand minus reserved for quotations and orders."
        actions={can("inventory", "edit") && <>
          <Button variant="ghost" onClick={() => openDlg("transfer")}><ArrowLeftRight size={15} /> Transfer</Button>
          <Button onClick={() => openDlg("adjust")}><SlidersHorizontal size={15} /> Adjust</Button>
        </>} />
      <div className="mb-4 flex snap-x gap-3 overflow-x-auto pb-1 sm:grid sm:grid-cols-2 sm:overflow-visible lg:grid-cols-4">
        {(allLocs || (sum?.locations.length || 0) <= 8 ? sum?.locations : sum?.locations.slice(0, 8))?.map((l) => (
          <button key={l.location} type="button" onClick={() => setF({ ...f, location: f.location === l.location ? "" : l.location })}
            className={`card min-w-[13rem] shrink-0 snap-start p-4 text-left transition sm:min-w-0 ${f.location === l.location ? "ring-1 ring-jb" : ""}`}>
            <p className="truncate text-sm font-semibold" title={l.location}>{l.location} <span className="text-white/40">{l.country}</span></p>
            <p className="mt-1 text-xs text-white/50">{l.skus} {l.skus === 1 ? "SKU" : "SKUs"} · {l.units} units · {l.reserved} reserved</p>
            {l.low > 0 && <div className="mt-2"><Badge tone="amber">{l.low} low</Badge></div>}
          </button>
        ))}
      </div>
      {(sum?.locations.length || 0) > 8 && (
        <button type="button" onClick={() => setAllLocs((v) => !v)} className="-mt-1 mb-4 text-sm text-jb-soft hover:underline">
          {allLocs ? "Show fewer locations" : `Show all ${sum.locations.length} locations`}
        </button>
      )}
      <div className="mb-4 flex flex-wrap gap-3">
        <Input aria-label="Search stock" placeholder="Search SKU or description" value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} className="w-64" />
        <Select aria-label="Country" className="w-40" value={f.country} onChange={(e) => setF({ ...f, country: e.target.value })}
          options={[{ value: "", label: "All countries" }, "PH", "TH", "SG", "US"]} />
        <Button variant={f.low ? "primary" : "ghost"} onClick={() => setF({ ...f, low: !f.low })}>Low stock only</Button>
      </div>
      <LinkedFilter parts={linked} count={data?.total} noun="stock line" onClear={() => setParams({}, { replace: true })} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="inventory" onRowClick={(r) => setSku(r.sku)}
        columns={[
          { key: "sku", label: "SKU", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.sku}</span> },
          { key: "description", label: "Description" },
          { key: "location", label: "Location" },
          { key: "qty_on_hand", label: "On hand", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "qty_reserved", label: "Reserved", className: "whitespace-nowrap text-right tabular-nums" },
          // OPS-9: the reorder tier sits beside the free count (no column of its own), so Unit cost fits at 1440 px
          { key: "available", label: "Free", className: "whitespace-nowrap text-right font-semibold tabular-nums",
            render: (r) => <span className="inline-flex items-center justify-end gap-2">{r.alert && <Status value={r.alert} />}{r.available}</span> },
          { key: "reorder_point", label: "Reorder at", className: "whitespace-nowrap text-right tabular-nums" },
          { key: "cost", label: "Unit cost", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.unit_cost ? fmtMoney(r.unit_cost, r.currency) : "") },
        ]} />
      {dlg === "adjust" && <AdjustDialog open onOpenChange={(o) => !o && setDlg(null)} onDone={refresh} locations={locations} preset={preset} />}
      {dlg === "transfer" && <TransferDialog open onOpenChange={(o) => !o && setDlg(null)} onDone={refresh} locations={locations} preset={preset} />}
      <ItemSheet sku={sku} onClose={() => setSku(null)} canEdit={can("inventory", "edit")}
        onAction={(kind, p) => { setSku(null); openDlg(kind, p); }} />
    </>
  );
}

/** Stock leaving a location (issues, transfers out) reads as a minus even where the log stores the units unsigned. */
const signedQty = (m) => (["issue", "transfer_out"].includes(m.kind) ? -Math.abs(m.qty) : m.qty);

function Movements() {
  const [kind, setKind] = useState("");
  const [sku, setSku] = useState("");
  const { data, loading, error } = useApi("/inventory/movements", { kind: kind || undefined, sku: sku || undefined });
  return (
    <>
      <PageHeader title="Stock movements" sub="Every unit in, out, between locations, reserved and released." />
      <div className="mb-4 flex flex-wrap gap-3">
        <Input aria-label="SKU" placeholder="Search SKU" value={sku} onChange={(e) => setSku(e.target.value)} className="w-52" />
        <Select aria-label="Type" className="w-48" value={kind} onChange={(e) => setKind(e.target.value)}
          options={[{ value: "", label: "All types" }, ...["receipt", "issue", "transfer_in", "transfer_out", "adjustment", "reserve", "release"].map((k) => ({ value: k, label: label(k) }))]} />
      </div>
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="stock_movements" columns={[
        { key: "at", label: "When", className: "whitespace-nowrap", render: (m) => fmtDateTime(m.at) },
        { key: "kind", label: "Type", render: (m) => label(m.kind) },
        { key: "sku", label: "SKU", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.sku}</span> },
        { key: "location", label: "Location" },
        { key: "qty", label: "Qty", className: "whitespace-nowrap text-right tabular-nums", render: (m) => <span className={signedQty(m) < 0 ? "text-red-300" : ""}>{signedQty(m) > 0 ? "+" : ""}{signedQty(m)}</span> },
        { key: "ref", label: "Reference", render: (m) => (m.ref_link ? <Link className="text-jb-soft hover:underline" to={m.ref_link} onClick={(e) => e.stopPropagation()}>{m.ref_number}</Link> : m.ref_type ? label(m.ref_type) : m.note || "") },
        { key: "by", label: "By", render: (m) => m.by?.name },
      ]} />
    </>
  );
}

function Alerts() {
  const { can } = useAuth();
  const nav = useNavigate();
  const { data, loading, error, reload } = useApi("/inventory/alerts");
  const [run, busy] = useAction();
  const raise = async (r) => {
    const qty = Math.max(1, (r.reorder_point || 0) * 2 - r.available, (r.safety_stock || 0) + 1 - r.available);
    const pr = await run(r.id, () => api.post("/purchasing/requests", { company_id: r.company_id, lines: [{ sku: r.sku, qty, description: r.description, location: r.location }], note: "Raised from a reorder alert" }),
      (res) => `Purchase request ${res.data.number} raised for ${qty} x ${r.sku}`);
    if (pr) reload();
  };
  return (
    <>
      <PageHeader title="Reorder alerts" sub={data ? `${data.urgent} urgent, ${data.standard} standard. Purchase requests are raised automatically twice a day; the Request column shows what already covers an alert.` : ""} />
      <DataTable rows={data?.items} loading={loading} error={error} empty="Nothing is low." onRowClick={(r) => nav(`/inventory?q=${encodeURIComponent(r.sku)}`)} columns={[
        { key: "alert", label: "Tier", render: (r) => <Status value={r.alert} /> },
        { key: "sku", label: "SKU", className: "whitespace-nowrap", render: (r) => <span className="font-mono text-xs">{r.sku}</span> },
        { key: "description", label: "Description" },
        { key: "location", label: "Location" },
        { key: "available", label: "Free", className: "whitespace-nowrap text-right tabular-nums" },
        { key: "reorder_point", label: "Reorder at", className: "whitespace-nowrap text-right tabular-nums" },
        { key: "safety_stock", label: "Safety", className: "whitespace-nowrap text-right tabular-nums" },
        { key: "covered_by", label: "Request", className: "whitespace-nowrap", render: (r) => (r.covered_by
          ? <Link className="text-jb-soft hover:underline" to={r.covered_by.link} onClick={(e) => e.stopPropagation()}>{r.covered_by.number}</Link>
          : can("purchasing", "create") ? <Button variant="ghost" className="px-2.5 py-1 text-xs" busy={busy === r.id} onClick={(e) => { e.stopPropagation(); raise(r); }}>Raise request</Button> : <span className="text-white/40">none</span>) },
      ]} />
    </>
  );
}

export default function Inventory() {
  return (
    <>
      <SectionTabs tabs={[{ to: "/inventory", label: "Stock", end: true }, { to: "/inventory/movements", label: "Movements" }, { to: "/inventory/alerts", label: "Reorder alerts" }]} />
      <Routes>
        <Route index element={<Stock />} />
        <Route path="movements" element={<Movements />} />
        <Route path="alerts" element={<Alerts />} />
        <Route path="*" element={<NotFound />} />{/* PLAT-6: an unknown address says so */}
      </Routes>
    </>
  );
}
