import { useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Status, useAction } from "@/components/biz";
import { cn } from "@/lib/utils";
import { CompanyPicker, periodOptions, php, whole } from "./common";
import { CHART_RESIZE_MS } from "@/lib/motion";
import { reducedMotion } from "@/lib/effects";
import { companyYear, fmtMonth } from "@/lib/format";
import { loadGate } from "@/components/ui/LoadOrError";
import ChartTip from "@/components/ui/ChartTip";
import { useChartColors } from "@/lib/theme";

const DIMS = [["product_line", "Product line"], ["company", "Company"], ["department", "Department"], ["country", "Country"],
  ["customer", "Customer"], ["supplier", "Supplier"]];

function BudgetVsActual({ company, period }) {
  const { data, error, loading, reload } = useApi("/finance/budget-vs-actual", { company_id: company, period });
  const gate = loadGate({ data, error, loading, reload }, { card: true });
  if (gate) return gate;
  const cur = data.currency;
  const t = data.totals;
  return (
    <>
      <section className="card mb-5 grid grid-cols-1 gap-6 p-5 sm:grid-cols-2 sm:p-6 lg:grid-cols-3 [&>div]:min-w-0">
        <div><p className="break-words text-2xl font-bold tabular-nums sm:text-3xl">{whole(t.income_actual_minor, cur)}</p><p className="text-sm text-white/70">Income, budget {whole(t.income_budget_minor, cur)}</p></div>
        <div><p className="break-words text-2xl font-bold tabular-nums sm:text-3xl">{whole(t.expense_actual_minor, cur)}</p><p className="text-sm text-white/70">Spending, budget {whole(t.expense_budget_minor, cur)}</p></div>
        <div><p className={cn("text-2xl font-bold tabular-nums sm:text-3xl", data.flagged ? "text-amber-300" : "text-emerald-300")}>{data.flagged}</p><p className="text-sm text-white/70">Lines over the {data.threshold_pct}% threshold</p></div>
      </section>
      <DataTable rows={data.items.map((r) => ({ ...r, id: `${r.account}:${r.department || "-"}` }))} empty="No budget or actuals in this period."
        columns={[
          { key: "acct", label: "Account", render: (r) => `${r.account} ${r.name}` },
          { key: "department", label: "Department", render: (r) => r.department || "" },
          { key: "b", label: "Budget", className: "whitespace-nowrap text-right tabular-nums", render: (r) => whole(r.budget_minor, cur) },
          { key: "a", label: "Actual", className: "whitespace-nowrap text-right tabular-nums", render: (r) => whole(r.actual_minor, cur) },
          { key: "v", label: "Variance", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (
            <span className={r.favourable ? "text-emerald-300" : "text-amber-300"}>{whole(r.variance_minor, cur)}{r.variance_pct != null ? ` (${r.variance_pct > 0 ? "+" : ""}${r.variance_pct}%)` : r.budget_minor ? "" : " (no budget)"}</span>) },
          { key: "f", label: "", render: (r) => (r.flag ? <Status value="watch" /> : "") },
        ]} />
    </>
  );
}

function Patterns({ company }) {
  const { can } = useAuth();
  const year = companyYear() + 1;
  const { data, error, loading, reload } = useApi(company === "consolidated" ? null : "/finance/budget-suggestions", { company_id: company, year });
  const [run, busy] = useAction();
  const [pick, setPick] = useState(0);
  const cc = useChartColors();
  if (company === "consolidated") return <p className="text-sm text-white/55">Choose a company to see its spending patterns and next year's suggested budget.</p>;
  const gate = loadGate({ data, error, loading, reload }, { card: true });
  if (gate) return gate;
  const item = data.items[pick];
  const apply = () => run("a", () => api.post("/finance/budget-suggestions/apply", { company_id: company, year }),
    (r) => `${r.data.saved} budget lines saved for ${year}${r.data.skipped ? `, ${r.data.skipped} kept as they were` : ""}`);
  return (
    <section className="card p-6">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">Spending patterns</h2>
          <p className="mt-1 max-w-2xl text-sm text-white/60">Learned from the last 12 months of postings. Next year's suggestion blends each month's actual with the yearly average; unusual months are more than two standard deviations above it.</p>
        </div>
        {can("finance", "edit") && data.items.length > 0 && <Button busy={busy === "a"} onClick={apply}>Use as {year} budget</Button>}
      </div>
      {!data.items.length && <p className="text-sm text-white/50">Not enough history yet.</p>}
      {item && (
        <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
          <ul className="max-h-80 space-y-1 overflow-y-auto pr-1">
            {data.items.map((s, i) => (
              <li key={`${s.account}-${s.department}`}>
                <button type="button" onClick={() => setPick(i)} aria-pressed={i === pick}
                  className={cn("w-full rounded-lg px-2.5 py-2 text-left text-sm transition", i === pick ? "bg-white/10 text-white" : "text-white/70 hover:bg-white/5")}>
                  <span className="block truncate">{s.name}{s.department ? ` · ${s.department}` : ""}</span>
                  <span className="text-xs text-white/45">{whole(s.average_minor, data.currency)} a month · {s.trend}{s.unusual.length ? ` · ${s.unusual.length} unusual` : ""}</span>
                </button>
              </li>
            ))}
          </ul>
          <div>
            <p className="mb-1 text-sm text-white/70">{item.name}{item.department ? ` · ${item.department}` : ""}: last 12 months</p>
            <div className="h-56" role="img" aria-label={`Monthly spending on ${item.name}`}>
              <div className="h-full w-full overflow-x-clip"><ResponsiveContainer width="100%" height="100%" debounce={CHART_RESIZE_MS}>
                <BarChart data={item.months.map((m, i) => ({ m, v: item.history[i], unusual: item.unusual.some((u) => u.month === m) }))}>
                  <XAxis dataKey="m" tickFormatter={(m) => m.slice(5)} stroke={cc.axis} fontSize={11} tickLine={false} axisLine={false} />
                  <YAxis hide />
                  <Tooltip cursor={{ fill: cc.cursor }} content={<ChartTip title={(p) => fmtMonth(p[0].payload.m)} rows={(p) => [{ value: whole(p[0].value, data.currency) }]} />} />
                  <Bar isAnimationActive={!reducedMotion()} dataKey="v" radius={[4, 4, 0, 0]} fill={cc.accent} />
                </BarChart>
              </ResponsiveContainer></div>
            </div>
            <p className="mt-2 text-sm text-white/70">Suggested for {year}: <span className="font-semibold text-white">{whole(item.suggested_total_minor, data.currency)}</span>
              {item.unusual.length > 0 && <> · unusual: {item.unusual.map((u) => u.month).join(", ")}</>}</p>
          </div>
        </div>
      )}
    </section>
  );
}

function Segments({ company, period }) {
  const [by, setBy] = useState("product_line");
  const { data, error } = useApi("/finance/segments", { by, period, company_id: company });
  return (
    <section aria-labelledby="segments-h">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <h2 id="segments-h" className="text-xl font-semibold">Segments</h2>
        <Select label="By" className="w-48" value={by} onChange={(e) => setBy(e.target.value)} options={DIMS.map(([v, l]) => ({ value: v, label: l }))} />
      </div>
      {error && <Alert>{error}</Alert>}
      <DataTable rows={data?.items?.map((s) => ({ ...s, id: s.segment }))} empty="Nothing posted for this period."
        columns={[
          { key: "name", label: DIMS.find(([v]) => v === by)[1], render: (s) => { const n = s.name.replace(/_/g, " "); return n.charAt(0).toUpperCase() + n.slice(1); } },
          { key: "r", label: "Revenue", className: "whitespace-nowrap text-right tabular-nums", render: (s) => php(s.revenue_minor) },
          { key: "c", label: "Cost of sales", className: "whitespace-nowrap text-right tabular-nums", render: (s) => php(s.cost_of_sales_minor) },
          { key: "g", label: "Gross margin", className: "whitespace-nowrap text-right tabular-nums", render: (s) => (s.margin_pct != null ? `${s.margin_pct}%` : "") },
          { key: "e", label: "Expenses", className: "whitespace-nowrap text-right tabular-nums", render: (s) => php(s.expenses_minor) },
          ...(by === "supplier" ? [{ key: "p", label: "Purchases", className: "whitespace-nowrap text-right tabular-nums", render: (s) => php(s.purchases_minor) }] : []),
          { key: "n", label: "Net", className: "whitespace-nowrap text-right tabular-nums", render: (s) => php(s.net_minor) },
        ]} />
    </section>
  );
}

export default function Budget() {
  const { can } = useAuth();
  const [company, setCompany] = useState("consolidated");
  const opts = periodOptions();
  const [period, setPeriod] = useState(opts[0].value);
  const [run, busy] = useAction();
  const upload = async (file) => {
    if (!file || company === "consolidated") return;
    const fd = new FormData();
    fd.append("file", file);
    await run("u", () => api.post("/finance/budgets/import", fd, { params: { company_id: company, year: Number(period.slice(0, 4)) } }),
      (r) => `${r.data.saved} budget lines saved${r.data.errors.length ? `; ${r.data.errors.length} rows skipped: ${r.data.errors[0]}` : ""}`);
  };
  return (
    <>
      <PageHeader title="Budget and segments" sub="Budget against actual, spending patterns, and results by segment."
        actions={can("finance", "edit") && company !== "consolidated" && (
          <label className={cn("inline-flex cursor-pointer items-center gap-2 rounded-xl bg-white/5 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/10", busy === "u" && "opacity-60")}>
            <Upload size={15} /> Import budget
            <input type="file" className="sr-only" accept=".csv,.xlsx" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
          </label>
        )} />
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <CompanyPicker group value={company} onChange={setCompany} />
        <Select label="Period" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} options={opts} />
      </div>
      <div className="space-y-8">
        <BudgetVsActual company={company} period={period} />
        <Patterns company={company} />
        <Segments company={company} period={period} />
      </div>
    </>
  );
}
