import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";
import { Alert, Badge, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { Stat, Stats, num } from "./common";

const RISK_TONE = { high: "red", medium: "amber", low: "green", unknown: "neutral" };
const RISK_LABEL = { high: "High risk", medium: "Medium risk", low: "Low risk", unknown: "No data" };

export function Risk({ value }) {
  return <Badge tone={RISK_TONE[value] || "neutral"}>{RISK_LABEL[value] || value}</Badge>;
}

/** MAI-02/06: fleet of machines with uploaded data, worst first; search finds any machine in the installed base. */
export default function Machines() {
  const nav = useNavigate();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [deb, setDeb] = useState("");
  const [risk, setRisk] = useState("");
  useEffect(() => { const t = setTimeout(() => setDeb(q.trim()), 250); return () => clearTimeout(t); }, [q]);
  const { data, error, loading } = useApi("/service/machines", { q: deb || undefined, risk: risk || undefined });
  const s = data?.summary;
  return (
    <>
      <PageHeader title="Machines"
        sub="Machine data uploads, fault analysis, remote diagnosis and parts predictions per handler (MAI-01 to MAI-06)." />
      <Alert>{error}</Alert>
      {s && (
        <Stats label="Fleet health">
          <Stat label="Machines with data" value={s.machines} />
          <Stat label="High risk" value={s.high} tone={s.high ? "red" : undefined} />
          <Stat label="Medium risk" value={s.medium} tone={s.medium ? "amber" : undefined} />
          <Stat label="Low risk" value={s.low} />
          <Stat label="Diagnosed" value={s.diagnosed} />
          <Stat label="Remote fix likely" value={s.remote_resolvable} tone="blue" note="No site visit needed" />
        </Stats>
      )}
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <Input aria-label="Search machines" placeholder="Search serial, model or customer" className="w-full sm:w-80"
          value={q} onChange={(e) => setQ(e.target.value)} />
        <Select aria-label="Risk" className="w-full sm:w-44" value={risk} onChange={(e) => setRisk(e.target.value)}
          options={[{ value: "", label: "Any risk" }, { value: "high", label: "High risk" }, { value: "medium", label: "Medium risk" },
            { value: "low", label: "Low risk" }, ...(deb ? [{ value: "unknown", label: "No data" }] : [])]} />
        {data && <p className="pb-2 text-xs text-white/55" role="status">{data.total} machine(s){deb ? " found" : " with data"}</p>}
      </div>
      <DataTable rows={data?.items} loading={loading} rowKey="serial_no" onRowClick={(m) => nav(`/service/machines/${encodeURIComponent(m.serial_no)}`)}
        exportDataset={can("service", "export") ? "machine_health" : undefined}
        empty={deb ? "No machine matches. Try a serial number or customer name." : "No machine data uploaded yet. Search for a machine to upload its export."}
        columns={[
          { key: "serial_no", label: "Serial", render: (m) => <span className="whitespace-nowrap font-mono text-xs text-white">{m.serial_no}</span> },
          { key: "model", label: "Model", render: (m) => <span className="whitespace-nowrap">{(m.model || "").replace("Test handler ", "")}</span> },
          { key: "customer_name", label: "Customer", render: (m) => m.customer_name || m.customer_code },
          { key: "risk", label: "Risk", render: (m) => <Risk value={m.risk} /> },
          { key: "reason", label: "Why", render: (m) => <span className="text-white/75">{m.reason}</span> },
          { key: "ppj", label: "Latest PPJ", className: "text-right", render: (m) => <span className="tabular-nums">{num(m.latest?.ppj, 0)}</span> },
          { key: "last_upload_at", label: "Last upload", render: (m) => <span className="whitespace-nowrap">{m.last_upload_at ? fmtDateTime(m.last_upload_at) : "-"}</span> },
        ]} />
    </>
  );
}
