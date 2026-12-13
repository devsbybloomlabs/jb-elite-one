import { useState } from "react";
import { api, errorText } from "@/lib/api";
import { fmtMoney } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Button, Input, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

const CUR = ["PHP", "USD", "THB", "SGD"];

/** PLT-05: BSP reference rates and a conversion check. */
export default function FxRates() {
  const rates = useApi("/fx/rates", { limit: 60 });
  const [c, setC] = useState({ amount: "1000", from: "USD", to: "PHP", on: "" });
  const [res, setRes] = useState(null);
  const [err, setErr] = useState("");
  const [converting, setConverting] = useState(false);
  const convert = async (e) => {
    e.preventDefault();
    if (converting) return;
    setErr("");
    setConverting(true);
    try {
      const { data } = await api.get("/fx/convert", { params: { amount_minor: Math.round(Number(c.amount) * 100), from: c.from, to: c.to, on: c.on || undefined } });
      setRes(data);
    } catch (e2) { setErr(errorText(e2)); } finally { setConverting(false); }
  };
  const [pulling, setPulling] = useState(false);
  const refresh = async () => {
    if (pulling) return;
    setPulling(true);
    try { await api.post("/fx/refresh"); rates.reload(); } catch (e2) { setErr(errorText(e2)); } finally { setPulling(false); }
  };
  return (
    <div className="space-y-4">
      <form onSubmit={convert} className="card flex flex-wrap items-end gap-2 p-5">
        <Input className="w-32" label="Amount" type="number" step="0.01" value={c.amount} onChange={(e) => setC({ ...c, amount: e.target.value })} />
        <Select label="From" options={CUR} value={c.from} onChange={(e) => setC({ ...c, from: e.target.value })} />
        <Select label="To" options={CUR} value={c.to} onChange={(e) => setC({ ...c, to: e.target.value })} />
        <Input label="On date" type="date" value={c.on} onChange={(e) => setC({ ...c, on: e.target.value })} />
        <Button type="submit" busy={converting}>Convert</Button>
        <Button type="button" variant="ghost" onClick={refresh} busy={pulling}>Pull latest rates</Button>
        {res && <p className="w-full pt-2 text-sm">= <b>{fmtMoney(res.amount_minor, res.currency)}</b> <span className="text-white/45">at {res.rate} (BSP rate of {res.rate_date})</span></p>}
        <div className="w-full"><Alert>{err}</Alert></div>
      </form>
      <DataTable loading={rates.loading} error={rates.error} rows={rates.data?.items} exportDataset="fx_rates"
        columns={[
          { key: "date", label: "Date" }, { key: "currency", label: "Currency" },
          { key: "php_per_unit", label: "PHP per unit", className: "text-right" }, { key: "source", label: "Source" },
        ]} />
    </div>
  );
}
