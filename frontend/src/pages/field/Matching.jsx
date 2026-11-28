import { useState } from "react";
import { Link } from "react-router-dom";
import { RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, useAction } from "@/components/biz";

const php = (m) => fmtMoney(m, "PHP");

function Override({ so, onOpenChange, onDone }) {
  const [f, setF] = useState({ type: so?.deal?.type === "worked" ? "windfall" : "worked", reason: "" });
  const [run, busy] = useAction();
  const submit = async () => {
    const r = await run("o", () => api.post(`/field/matching/${so.id}/override`, f), "Deal type corrected");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open={!!so} onOpenChange={onOpenChange} title={`Correct ${so?.number}`} busy={busy === "o"} onSubmit={submit}
      description="For example a phone campaign that never logged a visit. Your correction is kept when matching runs again.">
      <Select label="Deal type" value={f.type} onChange={(e) => setF({ ...f, type: e.target.value })}
        options={[{ value: "worked", label: "Worked" }, { value: "windfall", label: "Windfall" },
          ...(so?.deal?.override ? [{ value: "auto", label: "Automatic (remove my correction)" }] : [])]} />
      <Input label="Reason" required minLength={3} value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
    </FormDialog>
  );
}

function Tile({ label, value, sub, tone }) {
  return (
    <div className="card p-4">
      <p className="text-xs text-white/50">{label}</p>
      <p className={`mt-1 text-2xl font-bold tabular-nums ${tone || ""}`}>{value}</p>
      {sub && <p className="mt-0.5 text-xs text-white/40">{sub}</p>}
    </div>
  );
}

export default function Matching() {
  const { can } = useAuth();
  const manager = can("field", "approve");
  const [type, setType] = useState("");
  const [fix, setFix] = useState(null);
  const { data, error, loading, reload } = useApi("/field/matching", { type: type || undefined, limit: 300 });
  const [run, busy] = useAction();
  const s = data?.summary;
  const total = s ? s.worked.php_minor + s.windfall.php_minor : 0;
  const rerun = () => run("run", () => api.post("/field/matching/run"), (r) => `Matched: ${r.data.worked} worked, ${r.data.windfall} windfall`).then((r) => r && reload());
  return (
    <>
      <PageHeader title="Visit-to-PO matching" sub="Customer POs from the last 12 months, compared with the visits and forecasts behind them (SAL-10)."
        actions={manager && <Button variant="ghost" busy={busy === "run"} onClick={rerun}><RefreshCw size={15} /> Run matching</Button>} />
      <Alert>{error}</Alert>
      {s && (
        <div className="mb-5 grid gap-3 sm:grid-cols-3">
          <Tile label="Worked deals" value={s.worked.count} sub={php(s.worked.php_minor)} tone="text-emerald-300" />
          <Tile label="Windfall deals" value={s.windfall.count} sub={php(s.windfall.php_minor)} tone="text-amber-300" />
          <Tile label="Worked share of PO value" value={total ? `${Math.round((100 * s.worked.php_minor) / total)}%` : "-"}
            sub={data.unclassified ? `${data.unclassified} not matched yet` : "All POs matched"} />
        </div>
      )}
      <div className="mb-3 flex flex-wrap gap-1" role="group" aria-label="Filter by deal type">
        {[["", "All"], ["worked", "Worked"], ["windfall", "Windfall"]].map(([k, l]) => (
          <Button key={l} variant={type === k ? "primary" : "ghost"} onClick={() => setType(k)}>{l}</Button>
        ))}
      </div>
      <DataTable rows={data?.items} loading={loading} empty="No POs matched yet."
        columns={[
          { key: "number", label: "Order", render: (r) => <span>{r.number}<span className="block text-xs text-white/40">PO {r.customer_po}</span></span> },
          { key: "customer_name", label: "Customer" },
          { key: "po_date", label: "PO date" },
          { key: "value", label: "Value", className: "text-right", render: (r) => <span className="tabular-nums">{fmtMoney(r.total_minor, r.currency)}</span> },
          { key: "rep", label: "Credited to", render: (r) => r.deal.rep?.name || "-" },
          { key: "type", label: "Deal", render: (r) => <span className="flex items-center gap-1"><Status value={r.deal.type} />{r.deal.override && <span className="text-[11px] text-white/40">corrected</span>}</span> },
          { key: "evidence", label: "Behind it", render: (r) => r.deal.evidence.length ? (
            <ul className="space-y-0.5 text-xs">{r.deal.evidence.slice(0, 3).map((e) => (
              <li key={e.id}>{e.kind === "visit" ? <Link className="text-jb-soft hover:underline" to={`/field/visits/${e.id}`}>{e.number}</Link> : `${e.kind.replace("_", " ")} ${e.number || ""}`} <span className="text-white/40">{String(e.at).slice(0, 10)}</span></li>
            ))}</ul>
          ) : <span className="text-xs text-amber-300">{r.deal.override_reason || "No visit or forecast"}</span> },
          ...(manager ? [{ key: "fix", label: "", render: (r) => <Button variant="ghost" onClick={(e) => { e.stopPropagation(); setFix(r); }}>Correct</Button> }] : []),
        ]} />
      {fix && <Override so={fix} onOpenChange={(o) => !o && setFix(null)} onDone={reload} />}
    </>
  );
}
