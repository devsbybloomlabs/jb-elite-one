import { useState } from "react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Input, Select } from "@/components/ui";
import { useConfirm } from "@/components/biz";
import DataTable from "@/components/ui/DataTable";

const ENTITIES = [["customer", "Customers"], ["supplier", "Suppliers"], ["invoice", "Invoices"], ["opportunity", "Deals"], ["fixed_asset", "Fixed assets"]];
const TYPES = [["text", "Text"], ["number", "Number"], ["date", "Date"], ["checkbox", "Yes / no"], ["multi", "Multiple choice"]];
const nameOf = (list, v) => list.find(([k]) => k === v)?.[1] || v;
const EMPTY = { entity: "customer", label: "", key: "", type: "text", options: "", print: false, filterable: true };
const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, 40);

/** P13c: extra fields an admin adds to customers, suppliers, invoices, deals and fixed assets. Values are edited on the record itself. */
export default function CustomFields() {
  const [entity, setEntity] = useState("");
  const { data, loading, error, reload } = useApi("/custom-fields", entity ? { entity } : {});
  const [f, setF] = useState(EMPTY);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value });
  const add = async (e) => {
    e.preventDefault();
    setErr(""); setBusy(true);
    try {
      const options = f.type === "multi" ? f.options.split(",").map((x) => x.trim()).filter(Boolean) : [];
      await api.post("/custom-fields", { entity: f.entity, key: f.key || slug(f.label), label: f.label, type: f.type, options, print: f.print, filterable: f.filterable });
      toast.success("Field added");
      setF({ ...EMPTY, entity: f.entity });
      reload();
    } catch (e2) { setErr(errorText(e2)); } finally { setBusy(false); }
  };
  const [confirmUi, ask] = useConfirm();
  const remove = (row) => ask({ title: `Remove the field "${row.label}"?`, text: "Values already saved stay on the records but are no longer shown.", action: "Remove", hold: true }, async () => {
    try { await api.delete(`/custom-fields/${row.id}`); toast.success("Field removed"); reload(); } catch (e2) { setErr(errorText(e2)); }
  });
  return (
    <div className="space-y-5">
      {confirmUi}
      <form onSubmit={add} className="card space-y-3 p-5">
        <p className="text-sm text-white/55">Add a field to a record type. People with edit rights fill it in on the record. For bulk creation, use Paste from spreadsheet on the Customers list.</p>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select label="Applies to" value={f.entity} onChange={set("entity")} options={ENTITIES.map(([value, label]) => ({ value, label }))} />
          <Select label="Type" value={f.type} onChange={set("type")} options={TYPES.map(([value, label]) => ({ value, label }))} />
          <Input label="Label" required maxLength={80} placeholder="e.g. Preferred courier" value={f.label} onChange={set("label")} />
          <Input label="Key" placeholder={slug(f.label) || "preferred_courier"} pattern="[a-z][a-z0-9_]{1,40}" title="Lower case letters, digits and underscores" value={f.key} onChange={set("key")} />
        </div>
        {f.type === "multi" && <Input label="Choices (comma separated)" required placeholder="DHL, LBC, Own truck" value={f.options} onChange={set("options")} />}
        <div className="flex flex-wrap gap-5 text-sm text-white/80">
          <label className="flex items-center gap-2"><input type="checkbox" className="accent-jb" checked={f.print} onChange={set("print")} /> Show on printed documents</label>
          <label className="flex items-center gap-2"><input type="checkbox" className="accent-jb" checked={f.filterable} onChange={set("filterable")} /> Can be filtered on</label>
        </div>
        <Alert>{err}</Alert>
        <Button type="submit" busy={busy}>Add field</Button>
      </form>
      <Select label="Show" className="max-w-xs" value={entity} onChange={(e) => setEntity(e.target.value)}
              options={[{ value: "", label: "All record types" }, ...ENTITIES.map(([value, label]) => ({ value, label }))]} />
      <DataTable rows={data?.items} loading={loading} error={error} rowKey="id" empty="No custom fields yet."
        columns={[
          { key: "label", label: "Field", render: (r) => <><p className="font-medium text-white">{r.label}</p><p className="font-mono text-xs text-white/40">{r.key}</p></> },
          { key: "entity", label: "Applies to", render: (r) => nameOf(ENTITIES, r.entity) },
          { key: "type", label: "Type", render: (r) => <>{nameOf(TYPES, r.type)}{r.type === "multi" && r.options?.length ? <span className="block text-xs text-white/50">{r.options.join(", ")}</span> : null}</> },
          { key: "flags", label: "", render: (r) => <span className="flex gap-1">{r.print && <Badge tone="blue">Printed</Badge>}{r.filterable && <Badge tone="neutral">Filter</Badge>}</span> },
          { key: "del", label: "", render: (r) => <Button variant="ghost" onClick={() => remove(r)}>Remove</Button> },
        ]} />
    </div>
  );
}
