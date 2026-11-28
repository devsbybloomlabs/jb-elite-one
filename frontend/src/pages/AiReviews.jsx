import { useState } from "react";
import { Link } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, PageHeader } from "@/components/ui";
import { TextArea } from "@/components/biz";

function sourceLink(r) {
  const c = r.context || {};
  if (c.message_id) return { to: `/comms/${c.message_id}`, label: "Open the message" };
  if (c.conversation_id) return { to: `/support/${c.conversation_id}`, label: "Open the Teams conversation" };
  if (c.quotation_id) return { to: `/sales/quotations/${c.quotation_id}`, label: "Open the quotation" };
  return null;
}

function Review({ r, onDone }) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(JSON.stringify(r.proposed, null, 2));
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const link = sourceLink(r);
  const resolve = async (approve) => {
    setErr("");
    let edited;
    if (approve && editing) {
      try { edited = JSON.parse(text); } catch { setErr("The edited proposal isn't valid JSON."); return; }
    }
    setBusy(true);
    try {
      const res = await api.post(`/ai/reviews/${r.id}/resolve`, { approve, edited });
      const out = res.data.result;
      if (out?.outcome && out.outcome !== "done" && out.reason) setErr(`Approved, but: ${out.reason}`);
      onDone();
    } catch (e) { setErr(errorText(e)); } finally { setBusy(false); }
  };
  const lines = r.action === "draft_quotation" && r.proposed?.lines;
  return (
    <div className="card space-y-2 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="blue">{r.label}</Badge>
        <Badge tone="amber">{r.reason}</Badge>
        <span className="ml-auto text-xs text-white/40">{fmtDateTime(r.created_at)}</span>
      </div>
      {r.summary && <p className="text-sm">{r.summary}</p>}
      {link && <Link to={link.to} className="inline-block text-xs text-jb-soft underline">{link.label}</Link>}
      {lines && !editing && (
        <ul className="text-sm text-white/75">
          {lines.map((l, i) => (
            <li key={i}>{l.qty} x {l.sku || <span className="text-amber-300">{l.item} (not in catalog, won't be quoted)</span>}
              {l.sku && l.matched_by !== "sku" && <span className="text-xs text-white/40"> matched from "{l.item}"</span>}</li>
          ))}
        </ul>
      )}
      {r.proposed != null && !lines && !editing && (
        <pre className="max-h-48 overflow-auto rounded-xl bg-ink-900 p-3 text-xs text-white/70">{JSON.stringify(r.proposed, null, 2)}</pre>
      )}
      {editing && <TextArea label="Edit the proposal before approving (JSON)" rows={10} value={text} onChange={(e) => setText(e.target.value)} />}
      <Alert>{err}</Alert>
      {r.status === "open" && (
        <div className="flex flex-wrap gap-2 pt-1">
          <Button onClick={() => resolve(true)} busy={busy}>{editing ? "Approve edited" : "Approve"}</Button>
          {r.proposed != null && <Button variant="ghost" onClick={() => setEditing(!editing)}>{editing ? "Cancel edit" : "Edit"}</Button>}
          <Button variant="danger" onClick={() => resolve(false)} disabled={busy}>Reject</Button>
        </div>
      )}
    </div>
  );
}

/** AI-09: actions the AI could not take alone, waiting for a named person. */
export default function AiReviews() {
  const [status, setStatus] = useState("open");
  const { data, error, reload } = useApi("/ai/reviews", { status });
  return (
    <>
      <PageHeader title="AI review queue" sub="Low-confidence, out-of-rulebook and always-human actions the AI handed to you."
        actions={["open", "approved", "rejected"].map((s) => (
          <Button key={s} variant={status === s ? "primary" : "ghost"} onClick={() => setStatus(s)}>{s}</Button>
        ))} />
      <Alert>{error}</Alert>
      <div className="space-y-3">
        {data?.items.length === 0 && <p className="card px-4 py-10 text-center text-sm text-white/40">Nothing to review.</p>}
        {data?.items.map((r) => <Review key={r.id} r={r} onDone={reload} />)}
      </div>
    </>
  );
}
