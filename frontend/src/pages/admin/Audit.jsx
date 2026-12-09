import { useState } from "react";
import { fmtDate, fmtDateTime } from "@/lib/format";
import { label } from "@/components/biz";
import { useApi } from "@/lib/useApi";
import { Badge, Button, Input, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

const ISO_TIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/;
const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;
/** One changed value in words: times and dates as the app writes them, yes/no, "empty", short text. */
function shown(v) {
  if (v == null || v === "") return "empty";
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "string") return ISO_TIME.test(v) ? fmtDateTime(v) : ISO_DAY.test(v) ? fmtDate(v) : v.length > 40 ? `${v.slice(0, 40)}…` : v;
  if (typeof v === "number") return v.toLocaleString();
  if (Array.isArray(v)) return v.length ? v.map((x) => (typeof x === "object" ? "…" : shown(x))).join(", ").slice(0, 40) : "none";
  if (typeof v === "object") return v.name || v.label || v.number || `${Object.keys(v).length} fields`;
  return String(v);
}

function Changes({ c }) {
  if (!c || !Object.keys(c).length) return null;
  return (
    <ul className="space-y-0.5 text-xs text-white/50">
      {Object.entries(c).slice(0, 4).map(([k, v]) => (
        <li key={k}><span className="text-white/70">{label(k.replace(/\./g, "_"))}</span>: {shown(v?.from)} → {shown(v?.to)}</li>
      ))}
    </ul>
  );
}

const ACTOR = { user: "Person", ai: "AI", system: "System" };

export default function Audit() {
  const [f, setF] = useState({ action: "", actor_type: "", entity: "" });
  const [applied, setApplied] = useState(f);
  const [page, setPage] = useState(0);
  const params = { ...Object.fromEntries(Object.entries(applied).filter(([, v]) => v)), limit: 50, skip: page * 50 };
  const { data, loading, error } = useApi("/admin/audit", params);
  return (
    <div className="space-y-4">
      <form onSubmit={(e) => { e.preventDefault(); setPage(0); setApplied(f); }} className="flex flex-wrap items-end gap-2">
        <Input label="Action starts with" placeholder="e.g. rule. or auth.login" value={f.action} onChange={(e) => setF({ ...f, action: e.target.value })} />
        <Input label="Entity" placeholder="user, rule, expense…" value={f.entity} onChange={(e) => setF({ ...f, entity: e.target.value })} />
        <Select label="Actor" value={f.actor_type} onChange={(e) => setF({ ...f, actor_type: e.target.value })}
                options={[{ value: "", label: "Anyone" }, { value: "user", label: "People" }, { value: "ai", label: "AI" }, { value: "system", label: "System" }]} />
        <Button type="submit">Filter</Button>
      </form>
      <DataTable loading={loading} error={error} rows={data?.items} exportDataset="audit_log"
        columns={[
          { key: "at", label: "When", render: (e) => <span className="whitespace-nowrap">{fmtDateTime(e.at)}</span> },
          { key: "actor", label: "Who", render: (e) => <><Badge tone={e.actor.type === "ai" ? "blue" : "neutral"}>{ACTOR[e.actor.type] || label(e.actor.type)}</Badge> <span>{e.actor.name}</span></> },
          { key: "action", label: "What", render: (e) => <><p className="text-sm text-white" title={e.action}>{label(String(e.action || "").replace(/\./g, "_"))}</p><p className="text-xs text-white/40" title={e.entity_id || undefined}>{label(e.entity)}{e.entity_number ? ` ${e.entity_number}` : ""}</p></> },
          { key: "reason", label: "Why", render: (e) => e.reason || "" },
          { key: "changes", label: "Changes", render: (e) => <Changes c={e.changes} /> },
        ]} />
      {data && (
        <div className="flex items-center justify-end gap-2 text-sm text-white/50">
          {page * 50 + 1}–{Math.min((page + 1) * 50, data.total)} of {data.total}
          <Button variant="ghost" disabled={page === 0} onClick={() => setPage(page - 1)}>Previous</Button>
          <Button variant="ghost" disabled={(page + 1) * 50 >= data.total} onClick={() => setPage(page + 1)}>Next</Button>
        </div>
      )}
    </div>
  );
}
