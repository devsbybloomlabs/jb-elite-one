import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis, ReferenceLine } from "recharts";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Button, PageHeader } from "@/components/ui";
import { Card, Status, useAction } from "@/components/biz";
import { Figure, compact, php } from "./common";
import { CHART_RESIZE_MS } from "@/lib/motion";
import { useChartColors } from "@/lib/theme";
import { fmtDateTime } from "@/lib/format";
import { fmtDay } from "../dayText";
import { useFinance } from "./kit";
import { reducedMotion } from "@/lib/effects";
import { loadGate } from "@/components/ui/LoadOrError";

function Tip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const w = payload[0].payload;
  return (
    <div className="rounded-xl border border-white/10 bg-ink-900 px-3 py-2 text-xs">
      <p className="font-semibold text-white">Week of {fmtDay(w.start)}</p>
      <p className="text-emerald-300">In {php(w.in_minor)}</p>
      <p className="text-amber-300">Out {php(w.out_minor)}</p>
      <p className="text-white/80">Cash after {php(w.closing_minor)}</p>
    </div>
  );
}

// FIN-14: what each flagged budget line means (income short of budget, spending over it, or spending nobody budgeted)
const varianceText = (v) => (v.variance_pct == null ? "spent with no budget"
  : v.type === "income" ? `${Math.abs(v.variance_pct)}% below budget` : `${v.variance_pct}% over budget`);

function Analyst({ companyId }) {
  const params = companyId ? { company_id: companyId } : undefined;
  const { data, error, loading, reload } = useApi(companyId ? "/finance/insights" : null, params);
  const [run, busy] = useAction();
  const refresh = async () => { if (await run("r", () => api.post("/finance/insights/run", null, { params }), "Analysis updated")) reload(); };
  const gate = loadGate({ data, error, loading, reload }, { rows: 3, card: true });
  if (gate) return gate;
  const f = data.flags;
  return (
    <Card title="Financial analyst" actions={<Button variant="ghost" busy={busy === "r"} onClick={refresh}>Run again</Button>}>
      <div className="mb-4 flex flex-wrap items-center gap-2 text-sm text-white/60">
        <Status value={data.severity} /> <span>{fmtDateTime(data.at)}</span>
      </div>
      <p className="max-w-3xl text-lg leading-relaxed text-white">{data.summary}</p>
      {data.actions?.length > 0 && (
        <ul className="mt-4 space-y-1.5 text-sm text-white/85">
          {data.actions.map((a) => <li key={a} className="flex gap-2"><span className="text-jb-soft">→</span>{a}</li>)}
        </ul>
      )}
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <h3 className="mb-2 text-sm font-semibold text-white">Overdue collections ({f.overdue_count})</h3>
          {f.overdue.length === 0 && <p className="text-sm text-white/50">Nothing past {30} days.</p>}
          <ul className="space-y-1">
            {f.overdue.slice(0, 6).map((o) => (
              <li key={o.invoice_id}>
                <Link to={`/finance/sales-invoices/${o.invoice_id}`} className="flex justify-between gap-3 rounded-lg px-2 py-1.5 text-sm hover:bg-white/5">
                  <span className="min-w-0 truncate text-white/85">{o.number} · {o.customer}</span>
                  <span className="shrink-0 tabular-nums text-red-300">{php(o.php_minor)} · {o.days}d</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <h3 className="mb-1 text-sm font-semibold text-white">Budget lines to look at ({f.variances.length})</h3>
          <p className="mb-2 text-xs text-white/50">Income below budget or spending over it{f.variance_threshold_pct != null ? ` by more than ${f.variance_threshold_pct}%` : ""}, and spending with no budget, this month.</p>
          {f.variances.length === 0 && <p className="text-sm text-white/50">Income and spending are within budget this month.</p>}
          <ul className="space-y-1">
            {f.variances.slice(0, 6).map((v) => (
              <li key={`${v.account}-${v.department}`} className="flex justify-between gap-3 px-2 py-1.5 text-sm">
                <span className="min-w-0 truncate text-white/85">{v.name}{v.department ? ` · ${v.department}` : ""}</span>
                <span className="shrink-0 tabular-nums text-amber-300">{varianceText(v)}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Card>
  );
}

export default function Overview() {
  const cc = useChartColors();
  // FIN-13: follow the business picker like every other Treasury page
  const { companyId, company } = useFinance();
  const { data, error } = useApi(companyId ? "/finance/overview" : null, { company_id: companyId });
  const t = data?.todo;
  const name = company?.label || company?.name || companyId;
  return (
    <>
      <PageHeader title="Insights" sub={`Receivables, payables and cash for ${name || "the business picked"}, in PHP at today's BSP rate, with the financial analyst's notes.`} />
      {error && <Alert>{error}</Alert>}
      {data && (
        <div className="space-y-5">
          <section className="card grid grid-cols-2 gap-6 p-6 lg:grid-cols-4">
            {/* FIN-32: the denser size keeps "PHP 157.4M" on one line in a quarter of the page */}
            <Figure size="md" label="Owed to us" value={compact(data.receivables_php_minor)} title={php(data.receivables_php_minor)} />
            <Figure size="md" label="Overdue" value={compact(data.overdue_php_minor)} title={php(data.overdue_php_minor)} tone={data.overdue_php_minor ? "red" : undefined} />
            <Figure size="md" label="We owe suppliers" value={compact(data.payables_php_minor)} title={php(data.payables_php_minor)} note={`${php(data.payables_due_30_php_minor)} due in 30 days`} />
            <Figure size="md" label="Cash in the books" value={compact(data.cash_php_minor)} title={php(data.cash_php_minor)} tone="blue" />
          </section>
          {(t.draft_invoices || t.unmatched_bank_lines || t.payments_awaiting_approval || t.journals_awaiting_approval) > 0 && (
            <div className="flex flex-wrap gap-2 text-sm">
              {t.draft_invoices > 0 && <Link className="rounded-xl bg-white/5 px-3 py-2 text-white/85 hover:bg-white/10" to="/finance/sales-invoices?status=draft">{t.draft_invoices} invoices to issue</Link>}
              {t.unmatched_bank_lines > 0 && <Link className="rounded-xl bg-white/5 px-3 py-2 text-white/85 hover:bg-white/10" to="/finance/bank-reconciliations">{t.unmatched_bank_lines} bank lines to match</Link>}
              {t.payments_awaiting_approval > 0 && <Link className="rounded-xl bg-white/5 px-3 py-2 text-white/85 hover:bg-white/10" to="/approvals">{t.payments_awaiting_approval} payments awaiting approval</Link>}
              {t.journals_awaiting_approval > 0 && <Link className="rounded-xl bg-white/5 px-3 py-2 text-white/85 hover:bg-white/10" to="/approvals">{t.journals_awaiting_approval} journals awaiting approval</Link>}
            </div>
          )}
          <Analyst companyId={companyId} />
          <Card title="Cash, next 13 weeks">
            <p className="-mt-2 mb-4 max-w-3xl text-sm text-white/60">Money in from receivables and out to suppliers, by due date (overdue items fall in week one).
              Cash ends the period at <span className="font-semibold text-white">{php(data.projection.at(-1).closing_minor)}</span>; lowest point {php(Math.min(...data.projection.map((w) => w.closing_minor)))}.</p>
            <div className="h-64" role="img" aria-label="13-week cash in and out">
              <div className="h-full w-full overflow-x-clip"><ResponsiveContainer width="100%" height="100%" debounce={CHART_RESIZE_MS}>
                <BarChart data={data.projection.map((w) => ({ ...w, out_neg: -w.out_minor }))} stackOffset="sign" margin={{ left: 8, right: 8 }}>
                  <XAxis dataKey="start" tickFormatter={(s) => s.slice(5)} stroke="rgba(255,255,255,0.35)" fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis tickFormatter={(v) => compact(v).replace("PHP ", "")} stroke="rgba(255,255,255,0.35)" fontSize={11} tickLine={false} axisLine={false} width={52} />
                  <Tooltip content={<Tip />} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                  <ReferenceLine y={0} stroke="rgba(255,255,255,0.25)" />
                  <Bar isAnimationActive={!reducedMotion()} dataKey="in_minor" stackId="a" fill="#1F99DD" radius={[4, 4, 0, 0]} name="In" />
                  <Bar isAnimationActive={!reducedMotion()} dataKey="out_neg" stackId="a" fill={cc.muted} radius={[0, 0, 4, 4]} name="Out" />
                </BarChart>
              </ResponsiveContainer></div>
            </div>
            <p className="mt-2 text-xs text-white/50"><span className="text-jb-soft">Blue</span> money in, <span className="text-white/80">grey</span> money out.</p>
          </Card>
        </div>
      )}
    </>
  );
}
