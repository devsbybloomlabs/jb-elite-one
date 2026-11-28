import { useState } from "react";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Badge, Button, Input, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

function Changes({ c }) {
  if (!c || !Object.keys(c).length) return null;
  return (
    <ul className="space-y-0.5 text-xs text-white/50">
      {Object.entries(c).slice(0, 4).map(([k, v]) => (
        <li key={k}><span className="text-white/70">{k}</span>: {JSON.stringify(v.from)?.slice(0, 40)} → {JSON.stringify(v.to)?.slice(0, 40)}</li>
      ))}
    </ul>
  );
}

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
          { key: "actor", label: "Who", render: (e) => <><Badge tone={e.actor.type === "ai" ? "blue" : "neutral"}>{e.actor.type}</Badge> <span>{e.actor.name}</span></> },
          { key: "action", label: "What", render: (e) => <><p className="font-mono text-xs text-white">{e.action}</p><p className="text-xs text-white/40">{e.entity} {e.entity_id}</p></> },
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
