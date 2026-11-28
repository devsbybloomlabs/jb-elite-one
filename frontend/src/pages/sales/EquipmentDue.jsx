import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useApi } from "@/lib/useApi";
import { PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

export default function EquipmentDue() {
  const nav = useNavigate();
  const [days, setDays] = useState("365");
  const { data, loading, error } = useApi("/equipment/due", { within_days: days });
  return (
    <>
      <PageHeader title="Equipment due for replacement or upgrade" sub="Installed units by replacement date, ready to turn into deals (SAL-02)."
        actions={<Select aria-label="Window" value={days} onChange={(e) => setDays(e.target.value)}
          options={[{ value: "180", label: "Next 6 months" }, { value: "365", label: "Next 12 months" }, { value: "730", label: "Next 2 years" }]} />} />
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="installed_equipment" empty="Nothing due in this window."
        onRowClick={(e) => nav(`/sales/customers/${e.customer_code}`)}
        columns={[
          { key: "replacement_date", label: "Due" }, { key: "customer_code", label: "Customer", className: "font-mono text-xs" },
          { key: "model", label: "Model" }, { key: "serial_no", label: "Serial", className: "font-mono text-xs" },
          { key: "install_date", label: "Installed" }, { key: "upgrade_note", label: "Plan" },
        ]} />
    </>
  );
}
