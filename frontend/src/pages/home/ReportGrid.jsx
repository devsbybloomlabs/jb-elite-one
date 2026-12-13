/**
 * Report Grid (P26F, Squadzip 18.0): the posts of one report template as a table, one column per field, with a date
 * range, an optional company and Excel or CSV export. Opens from Templates ("Open as a table").
 */
import { useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { Alert, Empty, PageHeader, Select } from "@/components/ui";
import ExportButtons from "@/components/ui/ExportButtons";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { fmtDateTime } from "@/lib/format";

const PERIODS = [{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }, { value: "365", label: "Last year" }];

export default function ReportGrid() {
  const [sp, setSp] = useSearchParams();
  const { data: tpl } = useApi("/activity/templates");
  const items = useMemo(() => tpl?.items || [], [tpl]);
  const key = sp.get("template") || tpl?.recent?.[0] || items[0]?.key || "";
  const [days, setDays] = useState("30");
  const params = { template: key, days: Number(days) };
  const { data, error, loading } = useApi(key ? "/activity/report-grid" : null, params);
  return (
    <div className="mx-auto max-w-[1180px] pb-16">
      <PageHeader title="Report grid" info="report grid" sub="The posts of one report as a table, one column for each field on the form."
        actions={data && <ExportButtons path="/activity/report-grid/export" params={params} disabled={!data.rows.length} />} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <Select aria-label="Report" value={key} onChange={(e) => setSp({ template: e.target.value })} className="w-64"
          options={items.map((t) => ({ value: t.key, label: t.label }))} />
        <Select aria-label="Period" value={days} onChange={(e) => setDays(e.target.value)} options={PERIODS} className="w-44" />
        <Link to="/templates" className="min-h-11 py-2.5 text-[14px] font-semibold text-jb-soft hover:underline">All templates</Link>
      </div>
      {error && <Alert>{error}</Alert>}
      {loading && !data && <SkeletonRows rows={4} label="Loading the grid" />}
      {data && !data.rows.length && <Empty>No {data.template.label.toLowerCase()} reports in this period.</Empty>}
      {data?.capped && <p className="mb-2 text-[13px] text-amber-300" data-testid="grid-capped">Showing the newest {data.limit} reports. Choose a shorter period to see the rest (an export holds up to 5,000).</p>}
      {data && data.rows.length > 0 && (
        <div className="overflow-x-auto rounded-2xl bg-ink-800">
          <table className="w-full min-w-[760px] border-separate border-spacing-0 text-left text-[14px]" data-testid="report-grid">
            <thead>
              <tr className="text-[12.5px] uppercase tracking-wide text-white/55">
                {["Date", "By", "Company", ...data.columns.map((c) => c.label), "Photos"].map((h) => <th key={h} className="whitespace-nowrap px-4 py-3 font-semibold">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => (
                <tr key={r.id} className="align-top">
                  <td className="whitespace-nowrap border-t border-white/[0.06] px-4 py-3 text-white/70">{fmtDateTime(r.at)}</td>
                  <td className="whitespace-nowrap border-t border-white/[0.06] px-4 py-3 text-white">{r.who}</td>
                  <td className="border-t border-white/[0.06] px-4 py-3 text-white/85">{r.customer || ""}</td>
                  {data.columns.map((c) => <td key={c.key} className="max-w-[320px] whitespace-pre-line border-t border-white/[0.06] px-4 py-3 text-white/85">{r[c.key]}</td>)}
                  <td className="border-t border-white/[0.06] px-4 py-3 tabular-nums text-white/70">{r.photos || ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
