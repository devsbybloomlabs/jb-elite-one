import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, useAction } from "@/components/biz";
import { useCompanies } from "@/lib/companies";
import { fmtDate, plural } from "@/lib/format";
import { PERIODS, php, today } from "./Forecast";
import { SkeletonRows } from "@/components/ui/Skeleton";

/** Reps and companies forecast below target, with AI-recommended actions that become tasks (FCT-05). */

const lastDay = (end) => { const d = new Date(`${end}T00:00:00Z`); d.setUTCDate(d.getUTCDate() - 1); return d.toISOString().slice(0, 10); };
const KIND = { push_deal: "Push deal", follow_up_quote: "Follow up quote", cross_sell: "Cross-sell" };

function RepCard({ rep, start, canCreate, onDone }) {
  const [picked, setPicked] = useState(() => new Set(rep.actions.map((_, i) => i)));
  const [run, busy] = useAction();
  const short = rep.gap_minor > 0;
  const create = () => run("tasks", async () => (await api.post("/intel/forecast/shortfalls/actions", {
    rep_id: rep.rep_id,
    period_start: start,
    actions: rep.actions.filter((_, i) => picked.has(i)).map(({ kind, text, ref_type, ref_id, link }) => ({ kind, text, ref_type, ref_id, link })),
  })).data, (r) => (r.outcome === "auto" ? `${plural(r.created, "task")} created for ${rep.rep}${r.skipped ? `, ${r.skipped} already created for this period` : ""}` : "Sent for review before tasks are created")).then((r) => r && onDone?.());
  return (
    <Card title={rep.rep} className="space-y-3"
      actions={short ? <Badge tone="red">{php(rep.gap_minor)} short</Badge> : <Badge tone="green">On track</Badge>}>
      <div className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <div><p className="text-xs text-white/40">Target</p><p className="tabular-nums">{php(rep.target_minor)}</p></div>
        <div><p className="text-xs text-white/40">Actual</p><p className="tabular-nums">{php(rep.actual_minor)}</p></div>
        <div><p className="text-xs text-white/40">Most likely</p><p className="tabular-nums text-jb-soft">{php(rep.most_likely_minor)}</p></div>
        <div><p className="text-xs text-white/40">Forecast attainment</p><p className="tabular-nums">{rep.attainment_pct ?? "-"}%</p></div>
      </div>
      {rep.summary && <p className="text-sm text-white/70">{rep.summary}</p>}
      {rep.actions.length > 0 && (
        <fieldset className="space-y-2">
          <legend className="mb-1 text-xs font-semibold text-white/55">Recommended actions</legend>
          {rep.actions.map((a, i) => (
            <label key={`${a.ref_id}-${i}`} className="flex items-start gap-2 text-sm">
              <input type="checkbox" className="mt-1 accent-jb" checked={picked.has(i)} disabled={!canCreate}
                onChange={(e) => setPicked((s) => { const n = new Set(s); if (e.target.checked) n.add(i); else n.delete(i); return n; })} />
              <span><Badge tone="blue">{KIND[a.kind] || a.kind}</Badge>{" "}{a.text}
                {a.link && <> {" "}<Link className="text-xs text-jb-soft hover:underline" to={a.link}>Open</Link></>}</span>
            </label>
          ))}
          {canCreate && (
            <Button busy={busy === "tasks"} disabled={!picked.size} onClick={create}>Create tasks</Button>
          )}
        </fieldset>
      )}
    </Card>
  );
}

export default function Shortfalls() {
  const { can } = useAuth();
  const companyName = Object.fromEntries(useCompanies().map((c) => [c.value, c.label]));
  const [period, setPeriod] = useState("month");
  const [start, setStart] = useState(today());
  const { data, error, loading, reload } = useApi("/intel/forecast/shortfalls", { period, start });
  // the biggest gap first: who needs help leads the list, reps on track follow
  const reps = [...(data?.reps || [])].sort((a, b) => (b.gap_minor || 0) - (a.gap_minor || 0));
  return (
    <>
      <PageHeader title="Shortfalls against target" sub="Who is forecast below target, by how much, and what to do about it." />
      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Select label="Period" value={period} onChange={(e) => setPeriod(e.target.value)} options={PERIODS.filter((p) => p.value !== "week")} />
        <Input label="Period containing" type="date" value={start} onChange={(e) => setStart(e.target.value || today())} />
      </div>
      <Alert>{error}</Alert>
      {data && !data.ai_ok && <Alert kind="info">The AI could not write recommendations right now; the gaps below are current.</Alert>}
      {data?.companies?.length > 0 && (
        <div className="mb-4 grid gap-3 sm:grid-cols-3" data-testid="shortfall-companies">
          {data.companies.map((c) => (
            <div key={c.company_id} className="card p-4">
              <p className="text-xs text-white/50">{companyName[c.company_id] || c.company_id}</p>
              <p className="mt-1 text-xl font-bold tabular-nums">{php(c.most_likely_minor)}<span className="text-sm font-normal text-white/40"> of {php(c.target_minor)}</span></p>
              <p className={`mt-0.5 text-xs ${c.gap_minor ? "text-red-300" : "text-emerald-300"}`}>{c.gap_minor ? `${php(c.gap_minor)} gap` : "On track"}</p>
            </div>
          ))}
        </div>
      )}
      {data?.summary && <p className="mb-4 text-sm text-white/60">{data.summary}</p>}
      {loading && !data && <SkeletonRows rows={3} />}
      {data && !reps.length && <p className="text-sm text-white/40">No reps with targets in your scope.</p>}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        {reps.map((r) => <RepCard key={`${r.rep_id}-${data.start}`} rep={r} start={data.start} canCreate={can("intel", "create")} onDone={reload} />)}
      </div>
      {data && <p className="mt-3 text-xs text-white/40">{fmtDate(data.start)} to {fmtDate(lastDay(data.end))} · targets and probabilities are placeholders until JB Elite's rulebook is confirmed.</p>}
    </>
  );
}
