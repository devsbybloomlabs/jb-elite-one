import { useState } from "react";
import { useApi } from "@/lib/useApi";
import { Badge, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { label } from "@/components/biz";

/** AI-10: model calls and tokens per task, billed to JB Elite's own AI provider account. */
export default function AiUsage() {
  const [days, setDays] = useState("30");
  const { data, loading, error } = useApi("/comms/ai-usage", { days });
  const total = (k) => (data?.rows || []).reduce((s, r) => s + (r[k] || 0), 0);
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <div className="text-sm text-white/60">Provider: {data && <Badge tone={data.provider === "mock" ? "amber" : "green"}>{data.provider === "mock" ? "Mock (no model calls)" : data.provider === "routed" ? "Routed across providers (live)" : "Claude (live)"}</Badge>}</div>
        <Select aria-label="Period" className="w-40" value={days} onChange={(e) => setDays(e.target.value)}
          options={[{ value: "7", label: "Last 7 days" }, { value: "30", label: "Last 30 days" }, { value: "90", label: "Last 90 days" }]} />
        <p className="ml-auto text-sm text-white/60 tabular-nums">{total("calls")} calls · {total("input_tokens").toLocaleString()} in / {total("output_tokens").toLocaleString()} out tokens</p>
      </div>
      <h3 className="mb-2 text-sm font-semibold text-white/80">By provider</h3>
      <div className="mb-6">
        <DataTable rows={data?.providers?.map((r, i) => ({ ...r, rowId: `${r.provider}|${i}` }))} loading={loading} error={error} rowKey="rowId" empty="No AI calls in this period."
          columns={[
            { key: "provider", label: "Provider", render: (r) => label(r.provider) },
            { key: "calls", label: "Answered", className: "text-right tabular-nums" },
            { key: "failed", label: "Failed", className: "text-right tabular-nums" },
            { key: "fallbacks", label: "Answered after a fallback", className: "text-right tabular-nums" },
            { key: "input_tokens", label: "Input tokens", className: "text-right tabular-nums", render: (r) => r.input_tokens.toLocaleString() },
            { key: "output_tokens", label: "Output tokens", className: "text-right tabular-nums", render: (r) => r.output_tokens.toLocaleString() },
          ]} />
      </div>
      <h3 className="mb-2 text-sm font-semibold text-white/80">By task</h3>
      <DataTable rows={data?.rows?.map((r, i) => ({ ...r, rowId: `${r.task}|${r.model}|${i}` }))} loading={loading} error={error} rowKey="rowId" empty="No AI calls in this period."
        columns={[
          { key: "task", label: "Task", render: (r) => label(r.task) },
          { key: "model", label: "Model", render: (r) => <span className="font-mono text-xs">{r.model}</span> },
          { key: "calls", label: "Calls", className: "text-right tabular-nums" },
          { key: "failed", label: "Failed", className: "text-right tabular-nums" },
          { key: "input_tokens", label: "Input tokens", className: "text-right tabular-nums", render: (r) => r.input_tokens.toLocaleString() },
          { key: "output_tokens", label: "Output tokens", className: "text-right tabular-nums", render: (r) => r.output_tokens.toLocaleString() },
        ]} />
    </>
  );
}
