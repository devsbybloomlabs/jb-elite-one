/**
 * Control Room > Templates (P23, SOP JBE-ADM-008 step 4): build the report templates people file from Home and the
 * Templates page, without editing JSON. Each template has a name, a ziptag, the roles it is meant for, and fields:
 * short or long text, a checkbox group whose options become ziptags, the company, or photos (at least N). Saving writes
 * the `report_templates` rule (checked on the server, with the reason in the audit trail).
 */
import { useEffect, useMemo, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { api, errorText } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import { SkeletonRows } from "@/components/ui/Skeleton";

const TYPES = [{ value: "text", label: "Text" }, { value: "checkbox_group", label: "Checkboxes (become ziptags)" },
  { value: "company", label: "Company" }, { value: "photo", label: "Photos" }];
const slug = (s, sep = "_") => s.trim().replace(/[^A-Za-z0-9]+/g, sep).replace(/^_+|_+$/g, "");
const keyOf = (s) => slug(s).toLowerCase().replace(/^[^a-z]+/, "").slice(0, 40) || "field";
const tagOf = (s) => slug(s).replace(/^[^A-Za-z]+/, "").slice(0, 40);
const newField = (n) => ({ key: `field_${n}`, type: "text", label: "", required: false });

function FieldEditor({ f, i, n, set, move, remove }) {
  const upd = (patch) => set({ ...f, ...patch });
  return (
    <li className="grid gap-3 rounded-xl bg-inset p-3" data-testid="builder-field">
      <div className="grid gap-3 sm:grid-cols-[1fr_220px]">
        <Input label="Field label" value={f.label} onChange={(e) => upd({ label: e.target.value, ...(f._new ? { key: keyOf(e.target.value) } : {}) })} placeholder="e.g. Area inspected" />
        <Select label="Type" value={f.type} onChange={(e) => upd({ type: e.target.value, ...(e.target.value === "checkbox_group" && !f.options ? { options: [] } : {}), ...(e.target.value === "photo" ? { min: f.min || 1 } : {}) })} options={TYPES} />
      </div>
      {f.type === "checkbox_group" && (
        <label className="block text-[13px] text-white/70">Options, one per line (each becomes a ziptag)
          <textarea rows={3} value={(f.options || []).map((o) => o.label).join("\n")}
            onChange={(e) => upd({ options: e.target.value.split("\n").map((l) => ({ label: l, tag: tagOf(l) })) })}
            className="mt-1 w-full rounded-xl bg-ink-900 px-3 py-2 text-[14px] text-white outline-none focus:ring-2 focus:ring-jb" />
        </label>
      )}
      <div className="flex flex-wrap items-center gap-4 text-[14px] text-white/80">
        {f.type === "photo" ? (
          <label className="flex items-center gap-2">At least
            <input type="number" min={1} max={6} value={f.min || 1} onChange={(e) => upd({ min: Math.max(1, Math.min(6, Number(e.target.value) || 1)) })}
              className="w-16 rounded-lg bg-ink-900 px-2 py-1.5 text-white" aria-label="Photos needed" /> photos</label>
        ) : f.type !== "checkbox_group" && (
          <label className="flex min-h-9 items-center gap-2"><input type="checkbox" checked={!!f.required} onChange={(e) => upd({ required: e.target.checked })} className="h-5 w-5 accent-jb" /> Required</label>
        )}
        {f.type === "text" && <label className="flex min-h-9 items-center gap-2"><input type="checkbox" checked={!!f.long} onChange={(e) => upd({ long: e.target.checked })} className="h-5 w-5 accent-jb" /> Long answer</label>}
        <span className="ml-auto flex gap-1">
          <button type="button" disabled={i === 0} onClick={() => move(-1)} aria-label={`Move ${f.label || "field"} up`} className="hit-44 grid h-9 w-9 place-items-center rounded-full text-white/70 hover:bg-white/[0.06] disabled:opacity-30"><ArrowUp size={15} /></button>
          <button type="button" disabled={i === n - 1} onClick={() => move(1)} aria-label={`Move ${f.label || "field"} down`} className="hit-44 grid h-9 w-9 place-items-center rounded-full text-white/70 hover:bg-white/[0.06] disabled:opacity-30"><ArrowDown size={15} /></button>
          <button type="button" onClick={remove} aria-label={`Remove ${f.label || "field"}`} className="hit-44 grid h-9 w-9 place-items-center rounded-full text-white/70 hover:bg-white/[0.06]"><Trash2 size={15} /></button>
        </span>
      </div>
    </li>
  );
}

/** What gets saved: helper flags dropped, empty option lines removed. */
const clean = (list) => list.map(({ _new, ...t }) => ({
  ...t, roles: t.roles || [],
  fields: t.fields.map(({ _new: _n, ...f }) => {
    const out = { ...f };
    if (f.type === "checkbox_group") out.options = (f.options || []).filter((o) => o.label.trim()).map((o) => ({ label: o.label.trim(), tag: o.tag || tagOf(o.label) }));
    else delete out.options;
    if (f.type !== "photo") delete out.min;
    if (f.type !== "text") delete out.long;
    return out;
  }),
}));

export default function TemplateBuilder() {
  const rule = useApi("/admin/rules/report_templates");
  const roles = useApi("/admin/roles");
  const [list, setList] = useState(null);
  const [sel, setSel] = useState(0);
  const [reason, setReason] = useState("");
  const [err, setErr] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (rule.data && !list) setList(rule.data.value || []); }, [rule.data, list]);
  const t = list?.[sel];
  const dirty = useMemo(() => list && rule.data && JSON.stringify(clean(list)) !== JSON.stringify(clean(rule.data.value || [])), [list, rule.data]);
  const setT = (patch) => setList((l) => l.map((x, i) => (i === sel ? { ...x, ...patch } : x)));
  const setField = (fi, f) => setT({ fields: t.fields.map((x, i) => (i === fi ? f : x)) });
  const moveField = (fi, d) => { const fs = [...t.fields]; [fs[fi], fs[fi + d]] = [fs[fi + d], fs[fi]]; setT({ fields: fs }); };
  const add = () => {
    setList((l) => [...l, { _new: true, key: `template_${l.length + 1}`, label: "", tag: "", roles: [], fields: [{ ...newField(1), _new: true, key: "remarks", label: "Remarks", long: true }] }]);
    setSel(list.length);
  };
  const save = async () => {
    if (!reason.trim()) { toast.error("Say why you are changing the templates."); return; }
    setBusy(true); setErr(null);
    try {
      const r = await api.put("/admin/rules/report_templates", { value: clean(list), reason: reason.trim() });
      toast.success("Templates saved");
      setList(r.data.value); setReason(""); rule.reload();
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  };
  if (rule.error) return <Alert>{rule.error}</Alert>;
  if (!list) return <SkeletonRows rows={3} label="Loading templates" />;
  return (
    <div>
      <PageHeader plain title="Report templates" sub="The forms people fill in from Home and the Templates page. Ticked options become ziptags." />
      <div className="grid gap-5 lg:grid-cols-[260px_minmax(0,1fr)]">
        <aside>
          <ul className="grid gap-1">
            {list.map((x, i) => (
              <li key={`${x.key}-${i}`}>
                <button type="button" onClick={() => setSel(i)} aria-current={i === sel}
                  className={`w-full rounded-xl px-3 py-2.5 text-left text-[14.5px] ${i === sel ? "bg-white/[0.08] font-semibold text-white" : "text-white/75 hover:bg-white/[0.04]"}`}>
                  {x.label || "Untitled template"}<span className="block text-[12.5px] font-normal text-white/50">{(x.fields || []).length} fields{x.roles?.length ? ` · ${x.roles.length} role${x.roles.length === 1 ? "" : "s"}` : " · everyone"}</span>
                </button>
              </li>
            ))}
          </ul>
          <Button variant="ghost" className="mt-2 w-full" onClick={add} data-testid="builder-add"><Plus size={15} /> New template</Button>
        </aside>
        {t && (
          <section className="grid gap-4 rounded-2xl bg-ink-800 p-4" aria-label="Template">
            <div className="grid gap-3 sm:grid-cols-2">
              <Input label="Name" value={t.label} onChange={(e) => setT({ label: e.target.value, ...(t._new ? { key: keyOf(e.target.value), tag: tagOf(e.target.value) } : {}) })} placeholder="e.g. Site inspection" />
              <Input label="Ziptag" value={t.tag} onChange={(e) => setT({ tag: tagOf(e.target.value) })} placeholder="e.g. Site_Inspection" />
            </div>
            <fieldset>
              <legend className="mb-1.5 text-[13px] text-white/60">Meant for (none ticked: everyone)</legend>
              <div className="flex flex-wrap gap-1.5">
                {(roles.data?.items || []).map((r) => {
                  const on = (t.roles || []).includes(r.id);
                  return (
                    <button key={r.id} type="button" aria-pressed={on} onClick={() => setT({ roles: on ? t.roles.filter((x) => x !== r.id) : [...(t.roles || []), r.id] })}
                      className={`rounded-full px-3 py-1.5 text-[13.5px] ${on ? "bg-jb text-black" : "bg-white/[0.07] text-white/80 hover:bg-white/[0.12]"}`}>{r.name}</button>
                  );
                })}
              </div>
            </fieldset>
            <div>
              <h3 className="mb-2 text-[15px] font-semibold text-white">Fields</h3>
              <ol className="grid gap-2">
                {t.fields.map((f, fi) => (
                  <FieldEditor key={fi} f={f} i={fi} n={t.fields.length} set={(nf) => setField(fi, nf)} move={(d) => moveField(fi, d)}
                    remove={() => setT({ fields: t.fields.filter((_, i) => i !== fi) })} />
                ))}
              </ol>
              <Button variant="ghost" className="mt-2" onClick={() => setT({ fields: [...t.fields, { ...newField(t.fields.length + 1), _new: true }] })} data-testid="builder-add-field"><Plus size={15} /> Add field</Button>
            </div>
            <button type="button" onClick={() => { setList((l) => l.filter((_, i) => i !== sel)); setSel(0); }}
              className="justify-self-start text-[14px] font-semibold text-red-300 hover:underline">Remove this template</button>
          </section>
        )}
      </div>
      <div className="mt-5 grid gap-3 rounded-2xl bg-ink-800 p-4 sm:grid-cols-[1fr_auto] sm:items-end">
        <Input label="Why are you changing the templates?" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Added the site inspection report for service" />
        <Button onClick={save} busy={busy} disabled={!dirty} data-testid="builder-save">Save templates</Button>
      </div>
      {err && <div className="mt-3"><Alert>{err}</Alert></div>}
    </div>
  );
}
