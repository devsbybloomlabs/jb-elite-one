import { useState } from "react";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, PageHeader } from "@/components/ui";

/** AI-09: actions the AI could not take alone, waiting for a named person. */
export default function AiReviews() {
  const [status, setStatus] = useState("open");
  const { data, error, reload } = useApi("/ai/reviews", { status });
  const [err, setErr] = useState("");
  const resolve = async (id, approve) => {
    setErr("");
    try { await api.post(`/ai/reviews/${id}/resolve`, { approve }); reload(); } catch (e) { setErr(errorText(e)); }
  };
  return (
    <>
      <PageHeader title="AI review queue" sub="Low-confidence, out-of-rulebook and always-human actions the AI handed to you."
        actions={["open", "approved", "rejected"].map((s) => (
          <Button key={s} variant={status === s ? "primary" : "ghost"} onClick={() => setStatus(s)}>{s}</Button>
        ))} />
      <Alert>{error || err}</Alert>
      <div className="space-y-3">
        {data?.items.length === 0 && <p className="card px-4 py-10 text-center text-sm text-white/40">Nothing to review.</p>}
        {data?.items.map((r) => (
          <div key={r.id} className="card space-y-2 p-5">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="blue">{r.label}</Badge>
              <Badge tone="amber">{r.reason}</Badge>
              <span className="ml-auto text-xs text-white/40">{fmtDateTime(r.created_at)}</span>
            </div>
            {r.summary && <p className="text-sm">{r.summary}</p>}
            {r.proposed != null && (
              <pre className="max-h-48 overflow-auto rounded-xl bg-ink-900 p-3 text-xs text-white/70">{JSON.stringify(r.proposed, null, 2)}</pre>
            )}
            {r.status === "open" && (
              <div className="flex gap-2 pt-1">
                <Button onClick={() => resolve(r.id, true)}>Approve</Button>
                <Button variant="danger" onClick={() => resolve(r.id, false)}>Reject</Button>
              </div>
            )}
          </div>
        ))}
      </div>
    </>
  );
}
