/** HR > Geofences (P13b, Sprout geofencing): office, warehouse and customer-site areas that clock-ins are checked against. */
import { useState } from "react";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { locate } from "@/lib/geo";
import { Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, useAction, useConfirm } from "@/components/biz";

const TYPES = [{ value: "office", label: "Office" }, { value: "warehouse", label: "Warehouse" }, { value: "customer_site", label: "Customer site" }];
const ROLES = ["sales_rep", "sales_manager", "service_engineer", "service_manager", "logistics_officer", "staff"];
const blank = { name: "", type: "office", company_id: "JBE-PH", lat: "", lng: "", radius_m: "200", roles: [] };

export default function Geofences() {
  const { can, user } = useAuth();
  const { data, loading, error, reload } = useApi("/geofences");
  const [f, setF] = useState(null);
  const [run, busy] = useAction();
  const companies = (user?.company_ids || []).filter((c) => c !== "*");
  const save = async () => {
    const body = { ...f, lat: Number(f.lat), lng: Number(f.lng), radius_m: Number(f.radius_m) };
    const r = await run("save", () => (f.id ? api.put(`/geofences/${f.id}`, body) : api.post("/geofences", body)), "Area saved");
    if (r) { setF(null); reload(); }
  };
  const here = async () => { try { const g = await locate(); setF((x) => ({ ...x, lat: g.lat.toFixed(6), lng: g.lng.toFixed(6) })); } catch { /* ignore */ } };
  const [confirmUi, ask] = useConfirm();
  const remove = (g) => ask({ title: `Turn off ${g.name}?`, text: "Clock-ins are no longer checked against this area.", action: "Turn off", keep: "Keep it on" },
    async () => { if (await run(`d-${g.id}`, () => api.delete(`/geofences/${g.id}`), "Area turned off")) reload(); });
  return (
    <>
      {confirmUi}
      <PageHeader title="Geofences" sub="Areas where people should clock in. Outside every area that applies to them, a clock-in is flagged and asks for a reason."
        actions={can("hr", "edit") && <Button onClick={() => setF({ ...blank, company_id: companies[0] || "JBE-PH" })}><Plus size={15} /> New area</Button>} />
      <DataTable rows={data?.items} loading={loading} error={error} empty="No areas yet. Add your offices and warehouses."
        onRowClick={can("hr", "edit") ? (g) => setF({ ...g, lat: g.lat ?? "", lng: g.lng ?? "", radius_m: g.radius_m ?? "" }) : undefined}
        columns={[
          { key: "name", label: "Area", render: (g) => <span className="text-white">{g.name}</span> },
          { key: "type", label: "Type", className: "whitespace-nowrap", render: (g) => TYPES.find((t) => t.value === g.type)?.label },
          { key: "company_id", label: "Company", className: "whitespace-nowrap" },
          { key: "where", label: "Centre and radius", className: "whitespace-nowrap tabular-nums", render: (g) => (g.polygon ? `${g.polygon.length}-point area` : `${g.lat?.toFixed(5)}, ${g.lng?.toFixed(5)} · ${g.radius_m} m`) },
          { key: "roles", label: "Applies to", className: "min-w-[10rem]", render: (g) => (g.roles?.length ? g.roles.join(", ").replace(/_/g, " ") : "Everyone") },
          { key: "active", label: "Status", className: "whitespace-nowrap", render: (g) => <Badge tone={g.active ? "green" : "neutral"}>{g.active ? "On" : "Off"}</Badge> },
          { key: "act", label: "", className: "whitespace-nowrap text-right", render: (g) => g.active && can("hr", "edit") && (
            <Button variant="ghost" onClick={(e) => { e.stopPropagation(); remove(g); }} busy={busy === `d-${g.id}`}>Turn off</Button>) },
        ]} />
      <FormDialog open={!!f} onOpenChange={(o) => !o && setF(null)} title={f?.id ? "Edit area" : "New area"} busy={busy === "save"} onSubmit={save}>
        {f && <>
          <Input label="Name" required value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="e.g. Makati office" />
          <div className="grid grid-cols-2 gap-3">
            <Select label="Type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })} options={TYPES} />
            <Select label="Company" value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value })} options={companies.length ? companies : ["JBE-PH"]} />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <Input label="Latitude" required value={f.lat} onChange={(e) => setF({ ...f, lat: e.target.value })} />
            <Input label="Longitude" required value={f.lng} onChange={(e) => setF({ ...f, lng: e.target.value })} />
            <Input label="Radius (m)" required type="number" min="10" value={f.radius_m} onChange={(e) => setF({ ...f, radius_m: e.target.value })} />
          </div>
          <button type="button" onClick={here} className="text-[14px] font-semibold text-jb-soft hover:underline">Use where I am now</button>
          <fieldset>
            <legend className="mb-1.5 text-xs font-medium text-white/60">Applies to (none ticked: everyone)</legend>
            <div className="flex flex-wrap gap-1.5">
              {ROLES.map((r) => {
                const on = f.roles.includes(r);
                return <button key={r} type="button" aria-pressed={on} onClick={() => setF({ ...f, roles: on ? f.roles.filter((x) => x !== r) : [...f.roles, r] })}
                  className={`rounded-full px-3 py-1 text-[13px] ${on ? "bg-jb text-black" : "bg-white/[0.07] text-white/80"}`}>{r.replace(/_/g, " ")}</button>;
              })}
            </div>
          </fieldset>
        </>}
      </FormDialog>
    </>
  );
}
