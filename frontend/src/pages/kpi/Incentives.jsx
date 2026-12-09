import { Download, Printer } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Button, PageHeader } from "@/components/ui";
import { Status, useAction } from "@/components/biz";
import { Figure, Filters, Loading, money, pct, periodText, useFilters } from "./common";
import { fmtDay } from "../dayText";

const peso = (m) => money(m, "PHP");

/** KPI-07 management report: commission earned per rep, worked vs windfall, attainment and incentives. Printable. */
export default function Incentives() {
  const { can } = useAuth();
  const { params } = useFilters();
  const { data, error } = useApi("/kpi/incentives", { period: params.period, company_id: params.company_id });
  const [run, busy] = useAction();
  const download = () => run("csv", async () => {
    const r = await api.get("/kpi/incentives/export", { params: { period: params.period, company_id: params.company_id }, responseType: "blob" });
    const url = URL.createObjectURL(r.data);
    const a = document.createElement("a");
    a.href = url;
    a.download = `incentives-${params.period}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  });
  const t = data?.totals;
  return (
    <>
      <PageHeader title="Incentive report" sub="Commission earned per rep from the approved runs of the period; drafts and submitted runs show as awaiting approval. PHP at today's BSP rate."
        actions={(
          <div className="flex gap-2 print:hidden">
            {can("kpi", "export") && <Button variant="ghost" busy={busy === "csv"} onClick={download}><Download size={15} /> CSV</Button>}
            <Button variant="ghost" onClick={() => window.print()}><Printer size={15} /> Print</Button>
          </div>
        )} />
      <div className="print:hidden"><Filters department={false} /></div>
      <Loading data={data} error={error} />
      {data && (
        <div className="space-y-5">
          <p className="hidden text-sm print:block">Period {periodText(data.period.label)} ({fmtDay(data.period.start)} to {fmtDay(data.period.last_day)})</p>
          <section className="card grid gap-6 p-6 sm:grid-cols-2 lg:grid-cols-4">
            <Figure small label="Commission earned" value={peso(t.earned_php_minor)} tone="blue"
              note={t.pending_php_minor ? `${peso(t.pending_php_minor)} awaiting approval` : null} />
            <Figure small label="From worked deals" value={peso(t.worked_php_minor)} />
            <Figure small label="From windfall deals" value={peso(t.windfall_php_minor)} />
            <Figure small label="Accelerators and adjustments" value={peso(t.accelerator_php_minor + t.incentives_php_minor)} note={`${t.deals} deals`} />
          </section>
          <section className="card overflow-hidden">
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Commission per rep">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead>
                  <tr className="border-b border-white/[0.06] text-xs uppercase tracking-wide text-white/40">
                    <th className="px-4 py-3 font-semibold">Rep</th>
                    <th className="px-4 py-3 text-right font-semibold">Deals</th>
                    <th className="px-4 py-3 text-right font-semibold">Worked</th>
                    <th className="px-4 py-3 text-right font-semibold">Windfall</th>
                    <th className="px-4 py-3 text-right font-semibold">Worked share</th>
                    <th className="px-4 py-3 text-right font-semibold">Accel. / adj.</th>
                    <th className="px-4 py-3 text-right font-semibold">Attainment</th>
                    <th className="px-4 py-3 text-right font-semibold">Earned</th>
                  </tr>
                </thead>
                <tbody>
                  {data.rows.map((r) => (
                    <tr key={r.employee.id} className="border-b border-white/[0.04] last:border-0">
                      <td className="px-4 py-3"><p className="font-medium text-white">{r.employee.name}</p><p className="text-xs text-white/45">{r.department}</p></td>
                      <td className="px-4 py-3 text-right tabular-nums">{r.deals}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{peso(r.worked_php_minor)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{peso(r.windfall_php_minor)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{pct(r.worked_share_pct)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{peso(r.accelerator_php_minor + r.incentives_php_minor)}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{r.attainment_pct == null ? <span className="text-white/40">n/a</span> : pct(r.attainment_pct)}</td>
                      <td className="px-4 py-3 text-right font-semibold tabular-nums text-white">{peso(r.earned_php_minor)}
                        {r.pending_php_minor ? <span className="block text-xs font-normal text-white/45">+{peso(r.pending_php_minor)} awaiting</span> : null}
                        {Object.keys(r.by_currency).some((c) => c !== "PHP") && (
                          <span className="block text-xs font-normal text-white/45">{Object.entries(r.by_currency).map(([c, v]) => money(v, c)).join(", ")}</span>)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {data.rows.length === 0 && <p className="px-4 py-10 text-center text-sm text-white/40">No commission runs in this period.</p>}
            </div>
          </section>
          {data.runs.length > 0 && (
            <section>
              <h2 className="mb-2 text-lg font-semibold">Runs in this report</h2>
              <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
                {data.runs.map((r) => (
                  <li key={r.id} className="card flex items-center justify-between gap-3 px-4 py-3 text-sm">
                    <span className="min-w-0"><span className="whitespace-nowrap font-medium text-white">{r.number}</span><span className="block text-xs text-white/50">{r.company_id} · {r.period}</span></span>
                    <span className="flex shrink-0 items-center gap-2 tabular-nums">
                      <span className="text-right">{peso(r.total_php_minor ?? r.total_minor)}
                        {r.currency !== "PHP" && <span className="block text-xs text-white/45">{money(r.total_minor, r.currency)}</span>}</span>
                      <Status value={r.status} /></span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </>
  );
}
