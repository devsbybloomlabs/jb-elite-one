import { useRef, useState } from "react";
import { RefreshCw, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Badge, Button, PageHeader } from "@/components/ui";
import MonthInput from "@/components/ui/MonthInput";
import DataTable from "@/components/ui/DataTable";
import { useAction } from "@/components/biz";
import { CompanySelect, Figure, Figures, lastMonth, money, whole } from "./common";

const TONE = { match: "green", difference: "red", missing_in_platform: "amber", missing_in_legacy: "amber" };

export default function Parallel() {
  const { can } = useAuth();
  const [company, setCompany] = useState("JBE-PH");
  const [period, setPeriod] = useState(lastMonth());
  const { data, error, reload } = useApi(company ? "/hr/parallel/compare" : null, { company_id: company, period });
  const [run, busy] = useAction();
  const file = useRef(null);
  const upload = async (f) => {
    if (!f) return;
    const fd = new FormData();
    fd.append("company_id", company);
    fd.append("period", period);
    fd.append("file", f);
    if (await run("u", () => api.post("/hr/parallel/import", fd), (r) => `${r.data.rows} register rows imported`)) reload();
    if (file.current) file.current.value = "";
  };
  const pull = async () => { if (await run("p", () => api.post("/hr/parallel/pull", { company_id: company, period }), (r) => `${r.data.rows} rows pulled from the current payroll tool`)) reload(); };
  const cur = data?.currency;
  const s = data?.summary;
  return (
    <>
      <PageHeader title="Payroll parallel run" sub="Until the platform takes over, compare the current payroll tool's register with the platform's payslips, employee by employee."
        actions={can("hr", "edit") && (
          <>
            <input ref={file} type="file" accept=".csv" className="hidden" aria-label="Register CSV" onChange={(e) => upload(e.target.files?.[0])} />
            <Button variant="ghost" busy={busy === "u"} onClick={() => file.current?.click()}><Upload size={15} /> Import register CSV</Button>
            <Button variant="ghost" busy={busy === "p"} onClick={pull}><RefreshCw size={15} /> Pull from current tool</Button>
          </>
        )} />
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <CompanySelect value={company} onChange={setCompany} />
        <MonthInput label="Period" className="w-44" value={period} onChange={(e) => setPeriod(e.target.value)} />
      </div>
      {error && <Alert>{error}</Alert>}
      {data && !data.legacy && <div className="mb-4"><Alert kind="info">No register from the current payroll tool for {period} yet. Import its CSV export (employee_no, name, gross, deductions, net) or pull it.</Alert></div>}
      {s && (
        <Figures label="Parallel run summary">
          <Figure label="Employees flagged" value={s.flagged} tone={s.flagged ? "red" : "blue"} note={`Difference over ${money(data.tolerance_minor, cur)}`} />
          <Figure label="Matched" value={s.matched} />
          <Figure label="Net pay, current tool" value={whole(s.legacy_net_minor, cur)} note={data.legacy ? `${data.legacy.source} · ${data.legacy.file || ""}` : "-"} />
          <Figure label="Net pay, platform" value={whole(s.platform_net_minor, cur)} />
        </Figures>
      )}
      <DataTable rows={data?.items} rowKey="employee_no" empty="Nothing to compare for this period."
        columns={[
          { key: "name", label: "Employee", render: (r) => <><span className="text-white">{r.name || "-"}</span><span className="block text-xs text-white/45">{r.employee_no}</span></> },
          { key: "legacy", label: "Current tool net", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.legacy_net_minor == null ? "-" : money(r.legacy_net_minor, cur)) },
          { key: "platform", label: "Platform net", className: "whitespace-nowrap text-right tabular-nums", render: (r) => (r.platform_net_minor == null ? "-" : money(r.platform_net_minor, cur)) },
          { key: "diff", label: "Difference", className: "whitespace-nowrap text-right tabular-nums", render: (r) => <span className={r.flagged ? "text-red-300" : "text-white/60"}>{money(r.diff_minor, cur)}</span> },
          { key: "status", label: "Result", render: (r) => <Badge tone={TONE[r.status]}>{r.status.replace(/_/g, " ")}</Badge> },
        ]} />
    </>
  );
}
