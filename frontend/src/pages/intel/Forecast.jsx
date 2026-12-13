import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ChevronDown, Download } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDate, fmtDateTime, fmtMonth, fmtWhole, localToday, plural } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, Input, PageHeader, Select } from "@/components/ui";
import { Card, Tile, useAction } from "@/components/biz";
import DataTable from "@/components/ui/DataTable";
import { STAGES } from "@/pages/sales/deals";

/** Sales forecast by period and dimension with best / most likely / worst (FCT-01/02/04/07/08, SAL-13). */

// Stage keys in the pipeline board's words.
export const STAGE_WORDS = Object.fromEntries(STAGES.map((s) => [s.value, s.label]));  // one set of stage labels (sales/deals)

export const php = (m) => (m == null ? "-" : fmtWhole(m, "PHP"));
export const pct = (p) => (p == null ? "-" : `${Math.round(p * 100)}%`);
export const today = () => localToday();

export const PERIODS = [
  { value: "week", label: "Week" }, { value: "month", label: "Month" },
  { value: "quarter", label: "Quarter" }, { value: "year", label: "Year" },
];
const DIMENSIONS = [
  { value: "customer", label: "Customer" }, { value: "product_line", label: "Product line" },
  { value: "supplier", label: "Supplier" }, { value: "rep", label: "Salesperson" }, { value: "country", label: "Country" },
];
const COUNTRIES = [{ value: "", label: "All countries" }, { value: "PH", label: "Philippines" },
  { value: "TH", label: "Thailand" }, { value: "SG", label: "Singapore" }];

const COMPANY_NAMES = { "JBE-PH": "JB Elite Philippines", "JBE-TH": "JB Elite Thailand", "JBE-SG": "JB Elite Singapore" };

export function companyOptions(user) {
  const all = Object.keys(COMPANY_NAMES);
  const mine = (user?.company_ids || []).includes("*") ? all : (user?.company_ids || []).filter((c) => all.includes(c));
  return [{ value: "", label: "All companies" }, ...mine.map((c) => ({ value: c, label: COMPANY_NAMES[c] }))];
}


export async function download(path, params, filename) {
  const r = await api.get(path, { params, responseType: "blob" });
  const url = URL.createObjectURL(r.data);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** True on a phone-width screen (under the sm breakpoint), where the filters fold away. */
function useNarrow() {
  const q = "(max-width: 639.98px)";
  const [n, setN] = useState(() => typeof window !== "undefined" && !!window.matchMedia?.(q).matches);
  useEffect(() => {
    const m = window.matchMedia?.(q);
    if (!m) return undefined;
    const on = () => setN(m.matches);
    m.addEventListener?.("change", on);
    return () => m.removeEventListener?.("change", on);
  }, []);
  return n;
}

function Range({ worst, likely, best, target }) {
  const max = Math.max(best, target || 0, 1);
  const w = (v) => `${Math.min(100, (100 * v) / max)}%`;
  return (
    <div className="relative h-2.5 w-36 rounded-full bg-white/10" aria-hidden>
      <div className="absolute h-2.5 rounded-full bg-jb/25" style={{ width: w(best) }} />
      <div className="absolute h-2.5 rounded-full bg-jb/60" style={{ width: w(likely) }} />
      <div className="absolute h-2.5 rounded-full bg-jb" style={{ width: w(worst) }} />
      {target ? <div className="absolute -top-1 w-0.5 bg-white/70" style={{ left: w(target), height: 18 }} /> : null}
    </div>
  );
}

export default function Forecast() {
  const { user, can } = useAuth();
  const phone = useNarrow();
  const [period, setPeriod] = useState("month");
  const [start, setStart] = useState(today());
  const [dimension, setDimension] = useState("customer");
  const [companyId, setCompanyId] = useState("");
  const [country, setCountry] = useState("");
  const params = { period, start, dimension, company_id: companyId || undefined, country: country || undefined };
  const { data, error, loading } = useApi("/intel/forecast", params);
  const method = useApi("/intel/forecast/method");
  const [run, busy] = useAction();
  const t = data?.totals;
  const exp = (format) => run(format, () => download("/intel/forecast/export", { ...params, format },
    `forecast-${period}-${data?.start || start}-${dimension}.${format}`));
  const m = method.data;
  return (
    <>
      <PageHeader title="Sales forecast" sub="Actual POs plus open deals and visit signals expected in the period, in PHP."
        actions={<>
          <Button variant="ghost" busy={busy === "csv"} onClick={() => exp("csv")}><Download size={14} /> CSV</Button>
          <Button variant="ghost" busy={busy === "xlsx"} onClick={() => exp("xlsx")}><Download size={14} /> Excel</Button>
        </>} />
      {/* phone: the figures come first and the five filters fold into one row that says what is chosen */}
      <details open={!phone} className="group mb-4">
        <summary className="mb-3 flex min-h-11 cursor-pointer list-none items-center justify-between rounded-xl bg-white/[0.04] px-3 text-sm text-white/70 sm:hidden [&::-webkit-details-marker]:hidden">
          <span><span className="font-semibold text-white">Filters</span> · {PERIODS.find((p) => p.value === period)?.label} · {DIMENSIONS.find((d) => d.value === dimension)?.label}{companyId ? ` · ${companyOptions(user).find((c) => c.value === companyId)?.label}` : ""}{country ? ` · ${country}` : ""}</span>
          <ChevronDown size={16} className="transition-transform group-open:rotate-180" aria-hidden />
        </summary>
        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <Select label="Period" value={period} onChange={(e) => setPeriod(e.target.value)} options={PERIODS} />
          <Input label="Period containing" type="date" value={start} onChange={(e) => setStart(e.target.value || today())} />
          <Select label="View by" value={dimension} onChange={(e) => setDimension(e.target.value)} options={DIMENSIONS} />
          <Select label="Company" value={companyId} onChange={(e) => setCompanyId(e.target.value)} options={companyOptions(user)} />
          <Select label="Country" value={country} onChange={(e) => setCountry(e.target.value)} options={COUNTRIES} />
        </div>
      </details>
      <Alert>{error}</Alert>
      {t && (
        <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5" data-testid="forecast-totals">
          <Tile label="Actual POs" value={php(t.actual_minor)} sub={plural(t.orders, "order")} />
          <Tile label="Worst case" value={php(t.worst_minor)} sub="Only likely deals, scaled down" />
          <Tile label="Most likely" value={php(t.most_likely_minor)} tone="text-jb-soft"
            sub={`${plural(t.opportunities, "deal")}, ${plural(t.signals, "visit signal")}`} />
          <Tile label="Best case" value={php(t.best_minor)} sub="Probabilities scaled up" />
          <Tile label="Target" value={t.target_minor == null ? "-" : php(t.target_minor)}
            sub={t.target_minor ? `${Math.round((100 * t.most_likely_minor) / t.target_minor)}% forecast attainment` : "Targets apply to company and rep views"} />
        </div>
      )}
      <DataTable rows={data?.rows?.map((r) => ({ ...r, id: r.key }))} loading={loading}
        empty="Nothing forecast for this period yet."
        columns={[
          { key: "label", label: DIMENSIONS.find((d) => d.value === dimension)?.label || "Key",
            render: (r) => (dimension === "customer" && can("sales") && r.key ? <Link to={`/sales/customers/${encodeURIComponent(r.key)}`} className="text-white hover:underline">{r.label}</Link> : r.label) },
          { key: "actual", label: "Actual", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.actual_minor)}</span> },
          { key: "worst", label: "Worst", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.worst_minor)}</span> },
          { key: "likely", label: "Most likely", className: "text-right", render: (r) => <span className="tabular-nums font-semibold text-jb-soft">{php(r.most_likely_minor)}</span> },
          { key: "best", label: "Best", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.best_minor)}</span> },
          { key: "range", label: "Range", render: (r) => <Range worst={r.worst_minor} likely={r.most_likely_minor} best={r.best_minor} target={r.target_minor} /> },
          ...(dimension === "rep" ? [{ key: "target", label: "Target", className: "text-right", render: (r) => <span className="tabular-nums">{php(r.target_minor)}</span> }] : []),
          { key: "deals", label: "Deals", className: "text-right", render: (r) => r.opportunities },
          { key: "signals", label: "Signals", className: "text-right", render: (r) => r.signals },
        ]} />
      {data && (
        <p className="mt-3 text-xs text-white/40">
          {fmtDate(data.start)} to {fmtDate(data.last_day)} · as of {fmtDateTime(data.as_of)}
          {data.rep_only && " · showing your own deals and orders"} · stage probabilities{" "}
          {Object.entries(data.assumptions.stage_probability).map(([k, v]) => `${STAGE_WORDS[k] || k} ${pct(v)}`).join(", ")}; visit signals{" "}
          {pct(data.assumptions.signal_probability)}. Rates are placeholders until JB Elite's rulebook is confirmed.
        </p>
      )}
      {m && (
        <Card title="Forecast method and accuracy" className="mt-5">
          <div className="mb-3 flex flex-wrap items-center gap-2 text-sm text-white/70" data-testid="forecast-method">
            <Badge tone={m.method === "history" ? "green" : "blue"}>{m.method === "history" ? "History model" : "Weighted pipeline"}</Badge>
            <span>{m.closed_deals} closed deals ({m.won} won, {m.lost} lost); the history model takes over at {m.threshold}.</span>
            {m.win_rate_pct != null && <span className="text-white/50">Win rate {m.win_rate_pct}%.</span>}
          </div>
          {m.accuracy_last_periods.length ? (
            <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Forecast accuracy">
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead><tr className="text-xs uppercase tracking-wide text-white/40">
                  <th className="py-2">Month</th><th className="py-2 text-right">Forecast</th><th className="py-2 text-right">Actual</th>
                  <th className="py-2 text-right">Accuracy</th><th className="py-2">Within range</th></tr></thead>
                <tbody>{m.accuracy_last_periods.map((a) => (
                  <tr key={a.start} className="border-t border-white/[0.05]">
                    <td className="py-2">{fmtMonth(a.start)}</td>
                    <td className="py-2 text-right tabular-nums">{php(a.forecast_minor)}</td>
                    <td className="py-2 text-right tabular-nums">{php(a.actual_minor)}</td>
                    <td className="py-2 text-right tabular-nums">{a.accuracy_pct == null ? "-" : `${a.accuracy_pct}%`}</td>
                    <td className="py-2">{!a.forecast_minor && !a.actual_minor ? "-" : a.within_range ? <Badge tone="green">Yes</Badge> : <Badge tone="amber">No</Badge>}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          ) : <p className="text-sm text-white/40">No closed months with a snapshot yet. The forecast is snapshotted daily.</p>}
        </Card>
      )}
    </>
  );
}
