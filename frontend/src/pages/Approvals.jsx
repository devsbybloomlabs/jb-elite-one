import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, errorText } from "@/lib/api";
import { fmtDateTime, fmtMoney, roleLabel } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { Alert, Badge, Button, Input, PageHeader } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";

const STATUS_TONE = { pending: "amber", approved: "green", rejected: "red" };
const NO_AMOUNT = ["leave", "overtime", "admin_request"];
const amount = (a) => (a.doc_type === "discount" ? `${a.pct}%` : NO_AMOUNT.includes(a.doc_type) ? "" : fmtMoney(a.amount_minor, a.currency));

function Steps({ a }) {
  return (
    <ol className="space-y-2">
      {a.steps.map((s, i) => (
        <li key={i} className="flex flex-wrap items-center gap-2 text-sm">
          <Badge tone={STATUS_TONE[s.status] || (i === a.current ? "blue" : "neutral")}>{s.status}</Badge>
          <span className="font-medium">{roleLabel(s.role)}</span>
          {s.decided_by && <span className="text-white/50">by {s.decided_by.name} · {fmtDateTime(s.decided_at)}</span>}
          {s.comment && <span className="text-white/60">“{s.comment}”</span>}
        </li>
      ))}
    </ol>
  );
}

function Detail({ id }) {
  const { data: a, error, reload } = useApi(`/approvals/${id}`);
  const [comment, setComment] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(null);
  const decide = async (approve) => {
    setBusy(approve ? "a" : "r");
    setErr("");
    try {
      await api.post(`/approvals/${id}/decide`, { approve, comment: comment || null });
      setComment("");
      reload();
    } catch (e) {
      setErr(errorText(e));
    } finally {
      setBusy(null);
    }
  };
  if (error) return <Alert>{error}</Alert>;
  if (!a) return null;
  return (
    <div className="card space-y-4 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={STATUS_TONE[a.status]}>{a.status}</Badge>
        <Badge>{a.doc_type.replace(/_/g, " ")}</Badge>
        <h2 className="text-lg font-semibold">{a.title}</h2>
        <span className="ml-auto text-lg font-bold">{amount(a)}</span>
      </div>
      <p className="text-sm text-white/60">Requested by {a.requester.name} · {fmtDateTime(a.created_at)}{a.reason ? ` · ${a.reason}` : ""}</p>
      {a.basis?.rate_date && a.currency !== "PHP" && (
        <p className="text-xs text-white/40">Checked against limits as {fmtMoney(a.basis.php_amount_minor, "PHP")} at the BSP rate of {a.basis.rate_date}</p>
      )}
      <Steps a={a} />
      {a.link && <Link className="text-sm text-jb-soft underline" to={a.link}>Open the document</Link>}
      {a.status === "pending" && a.can_decide === false && (
        <p className="border-t border-white/[0.06] pt-4 text-sm text-white/60">Waiting for {roleLabel(a.steps[a.current]?.role || "")} to decide this step.</p>
      )}
      {a.status === "pending" && a.can_decide !== false && (
        <div className="space-y-3 border-t border-white/[0.06] pt-4">
          <Input label="Comment (required to reject)" value={comment} onChange={(e) => setComment(e.target.value)} />
          <Alert>{err}</Alert>
          <div className="flex gap-2">
            <Button info="Approve" busy={busy === "a"} onClick={() => decide(true)}>Approve</Button>
            <Button info="Reject" variant="danger" busy={busy === "r"} onClick={() => decide(false)}>Reject</Button>
          </div>
        </div>
      )}
    </div>
  );
}

export default function Approvals() {
  const { id } = useParams();
  const nav = useNavigate();
  const [tab, setTab] = useState("inbox");
  const { data, loading, error } = useApi(`/approvals/${tab}`);
  const [q, setQ] = useState("");
  const needle = q.trim().toLowerCase();
  const rows = needle ? data?.items?.filter((x) => `${x.title} ${x.doc_type} ${x.requester?.name || ""}`.toLowerCase().includes(needle)) : data?.items;
  return (
    <>
      <PageHeader title="Sign-off Desk" plain="Approvals" sub="Expenses, advances, purchases, payments, discounts, journals, payroll, commissions, leave and requests routed by the authority matrix."
        actions={<>
          <Button variant={tab === "inbox" ? "primary" : "ghost"} onClick={() => setTab("inbox")}>Waiting on me</Button>
          <Button variant={tab === "mine" ? "primary" : "ghost"} onClick={() => setTab("mine")}>My requests</Button>
        </>} />
      {id && <div className="mb-4"><Detail id={id} key={id} /></div>}
      <div className="mb-4"><Input aria-label="Search approvals" className="w-72" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by title, type or requester" /></div>
      <DataTable loading={loading} error={error} rows={rows} exportDataset="approvals"
        empty={tab === "inbox" ? "Nothing is waiting on you." : "You haven't requested anything."}
        onRowClick={(a) => nav(`/approvals/${a.id}`)}
        columns={[
          { key: "status", label: "Status", render: (a) => <Badge tone={STATUS_TONE[a.status]}>{a.status}</Badge> },
          { key: "doc_type", label: "Type", render: (a) => a.doc_type.replace(/_/g, " ") },
          { key: "title", label: "Title" },
          { key: "amount", label: "Amount", className: "text-right", render: amount },
          { key: "step", label: "Waiting on", render: (a) => (a.status === "pending" ? roleLabel(a.steps[a.current].role) : "") },
          { key: "created_at", label: "Requested", render: (a) => fmtDateTime(a.created_at) },
        ]} />
    </>
  );
}
