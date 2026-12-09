/**
 * HR > Statutory reports (P13d, Sprout parity): SSS, PhilHealth and Pag-IBIG remittance lists, BIR 1601-C, the year-end
 * alphalist with 2316 figures, and 13th month pay. Every figure comes from paid payslips. Download as CSV.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { Download } from "lucide-react";
import { API, getToken } from "@/lib/api";
import { fmtMoney, localMonth } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Figure } from "@/components/biz";
import { useCompanyName } from "./common";

const REPORTS = [
  { value: "sss", label: "SSS remittance", kind: "month" },
  { value: "philhealth", label: "PhilHealth remittance", kind: "month" },
  { value: "pagibig", label: "Pag-IBIG remittance", kind: "month" },
  { value: "1601c", label: "BIR 1601-C (monthly tax withheld)", kind: "month" },
  { value: "alphalist", label: "Alphalist and 2316 figures (year)", kind: "year" },
  { value: "13th-month", label: "13th month pay (year)", kind: "year" },
];
const lastMonth = () => localMonth(1);  // FIN-10: the user's own month, not UTC's

export default function Statutory() {
  const [report, setReport] = useState("sss");
  const [period, setPeriod] = useState(lastMonth());
  const [year, setYear] = useState(String(new Date().getFullYear()));
  const [company, setCompany] = useState("JBE-PH");
  const coName = useCompanyName();
  const r = REPORTS.find((x) => x.value === report);
  const path = ["sss", "philhealth", "pagibig"].includes(report) ? "/hr/statutory/remittance" : `/hr/statutory/${report}`;
  const params = { company_id: company, ...(r.kind === "month" ? { period } : { year }), ...(path.endsWith("remittance") ? { form: report } : {}) };
  const { data, loading, error } = useApi(path, params);
  const money = (v) => fmtMoney(v, "PHP");
  const csv = `${API}${path}?${new URLSearchParams({ ...params, format: "csv" })}`;
  const download = async () => {
    const res = await fetch(csv, { headers: { Authorization: `Bearer ${getToken()}` } });
    const url = URL.createObjectURL(await res.blob());
    const a = Object.assign(document.createElement("a"), { href: url, download: `${report}-${company}-${r.kind === "month" ? period : year}.csv` });
    a.click();
    URL.revokeObjectURL(url);
  };
  const cols = (data?.columns || []).map((c) => ({ key: c.key, label: c.label, className: c.key.endsWith("_minor") ? "whitespace-nowrap text-right tabular-nums" : /date|_on$|^period|^employee_no$/.test(c.key) ? "whitespace-nowrap" : "",
    render: (row) => (c.key.endsWith("_minor") ? money(row[c.key]) : row[c.key] ?? "") }));
  return (
    <>
      <PageHeader title="Statutory reports" sub={<>Philippine contribution and tax reports from paid payslips. The filled BIR forms (1601-C, 1604-C, 2316 and more) are under <Link to="/finance/tax-forms" className="text-jb-soft hover:underline">Finance, Tax forms</Link>.</>}
        actions={<button type="button" onClick={download} className="inline-flex items-center gap-2 rounded-full bg-white/[0.06] px-4 py-2 text-[14px] font-semibold text-white hover:bg-white/[0.1]"><Download size={15} /> Download CSV</button>} />
      <div className="mb-5 flex flex-wrap items-end gap-3">
        <Select label="Report" className="w-80" value={report} onChange={(e) => setReport(e.target.value)} options={REPORTS} />
        {r.kind === "month" ? <Input label="Month" type="month" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} />
          : <Input label="Year" type="number" className="w-32" value={year} onChange={(e) => setYear(e.target.value)} />}
        <Select label="Company" className="w-56" value={company} onChange={(e) => setCompany(e.target.value)} options={[{ value: "JBE-PH", label: coName("JBE-PH") }]} />
      </div>
      {data?.totals && (
        <section className="card mb-5 grid grid-cols-1 gap-6 p-6 sm:grid-cols-3">
          <Figure label="Employee share" value={money(data.totals.ee_minor)} info="What employees paid through payroll this month." />
          <Figure label="Employer share" value={money(data.totals.er_minor)} info="What the company adds on top, per the statutory table." />
          <Figure label="Total to remit" value={money(data.totals.total_minor)} tone="blue" info="Employee plus employer share: the amount to pay the agency." />
        </section>
      )}
      {report === "13th-month" && data && (
        <section className="card mb-5 p-6"><Figure label="13th month pay, all employees" value={money(data.total_minor)} tone="blue"
          info="Basic pay earned in the year (after tardiness) divided by 12, per PD 851. Up to PHP 90,000 per person is tax-exempt." /></section>
      )}
      <DataTable rows={data?.items} loading={loading} error={error} columns={cols} rowKey={data?.items?.[0]?.employee_id ? "employee_id" : (data?.items?.[0]?.employee_no ? "employee_no" : "period")}
        empty="No paid payslips in this period." />
    </>
  );
}
