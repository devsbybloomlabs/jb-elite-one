// MKT-04 CRM sync: leads that matched no customer wait here to be converted (prospect customer, contact and a
// lead-stage opportunity) or discarded. Matched leads are listed for reference; they already sit on the customer.
import { useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { timeAgo } from "@/lib/format";
import { Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { FormDialog, Status, TextArea, label, useAction } from "@/components/biz";
import { CHANNEL_LABEL } from "./Campaigns";

const FILTERS = [["pending", "To review"], ["matched", "Matched"], ["converted", "Converted"], ["discarded", "Discarded"], ["all", "All"]];
const SOURCE = { bloomengage: "BloomEngage", bloomconnect: "BloomConnect", website: "Website" };
const COMPANIES = [{ value: "JBE-PH", label: "JB Elite Philippines" }, { value: "JBE-TH", label: "JB Elite Thailand" },
  { value: "JBE-SG", label: "JB Elite Singapore" }, { value: "JBE-US", label: "JB Elite USA" }];

function ConvertDialog({ lead, onOpenChange, onDone }) {
  const { user } = useAuth();
  const allowed = (user?.company_ids || []).includes("*") ? COMPANIES : COMPANIES.filter((c) => (user?.company_ids || []).includes(c.value));
  const [f, setF] = useState({ customer_name: lead.company || lead.name, company_id: lead.company_id || allowed[0]?.value || "JBE-PH" });
  const [run, busy] = useAction();
  const submit = async () => {
    const r = await run("c", () => api.post(`/marketing/leads/${lead.id}/convert`, f));
    if (r) {
      toast.success(`${r.data.customer_name} added to Sales as ${r.data.customer_code}`);
      onOpenChange(false);
      onDone(r.data);
    }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Convert ${lead.name}`} busy={busy === "c"} onSubmit={submit} submitLabel="Convert to customer"
      description="Creates a prospect customer with this person as its contact, and a lead-stage opportunity owned by you.">
      <Input label="Customer name" required minLength={2} value={f.customer_name} onChange={(e) => setF({ ...f, customer_name: e.target.value })} />
      <Select label="JB Elite company" value={f.company_id} onChange={(e) => setF({ ...f, company_id: e.target.value })} options={allowed.length ? allowed : COMPANIES} />
    </FormDialog>
  );
}

function DiscardDialog({ lead, onOpenChange, onDone }) {
  const [reason, setReason] = useState("");
  const [run, busy] = useAction();
  const submit = async () => {
    const r = await run("d", () => api.post(`/marketing/leads/${lead.id}/discard`, { reason: reason || null }), "Lead discarded");
    if (r) { onOpenChange(false); onDone(); }
  };
  return (
    <FormDialog open onOpenChange={onOpenChange} title={`Discard ${lead.name}`} busy={busy === "d"} onSubmit={submit} submitLabel="Discard lead"
      description="The lead stays on record as discarded, so it won't come back into the queue.">
      <TextArea label="Reason (optional)" rows={3} value={reason} onChange={(e) => setReason(e.target.value)} />
    </FormDialog>
  );
}

export default function Leads() {
  const { can } = useAuth();
  const [status, setStatus] = useState("pending");
  const [q, setQ] = useState("");
  const [converting, setConverting] = useState(null);
  const [discarding, setDiscarding] = useState(null);
  const [run, busy] = useAction();
  const { data, loading, error, reload } = useApi("/marketing/leads", { status, q: q || undefined });
  const mode = useApi("/marketing/status");
  const counts = data?.counts || {};
  const canWork = can("marketing", "create");

  // An unverified sender (website form) whose domain or phone matched a customer waits here; staff attach it once checked.
  const attach = async (r) => {
    const res = await run(`a-${r.id}`, () => api.post(`/marketing/leads/${r.id}/attach`, { customer_code: r.suggested_customer_code }),
      `${r.name} attached to ${r.suggested_customer_name || r.suggested_customer_code}`);
    if (res) reload();
  };

  const simulate = async () => {
    const r = await run("sim", () => api.post("/marketing/mock/event", { type: "lead.created" }),
      (res) => (res.data.matched ? `Lead matched ${res.data.matched}` : "New lead added to the queue"));
    if (r) { setStatus(r.data.matched ? "matched" : "pending"); reload(); }
  };

  return (
    <>
      <PageHeader title="Leads" sub="Leads and replies from BloomEngage, BloomConnect and the website that matched no customer. Convert them into Sales or discard them."
        actions={mode.data?.mode === "mock" && canWork && (
          <Button onClick={simulate} busy={busy === "sim"}><Sparkles className="h-4 w-4" aria-hidden="true" /> Simulate lead</Button>)} />
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Lead status">
        {FILTERS.map(([k, l]) => (
          <Button key={k} variant={status === k ? "primary" : "ghost"} onClick={() => setStatus(k)} aria-pressed={status === k}>
            {l}{k !== "all" && counts[k] ? <span className={`ml-1 text-xs ${status === k ? "" : "opacity-70"}`}>{counts[k]}</span> : null}
          </Button>
        ))}
      </div>
      <div className="mb-4">
        <Input aria-label="Search leads" placeholder="Search name, email, company, campaign" value={q} onChange={(e) => setQ(e.target.value)} className="w-full sm:w-80" />
      </div>
      <DataTable rows={data?.items} loading={loading} error={error} exportDataset="marketing_leads"
        empty={status === "pending" ? "No leads waiting. New ones arrive from BloomEngage campaigns, BloomConnect and the website contact form." : "No leads match."}
        columns={[
          { key: "created_at", label: "Received", render: (r) => <span className="whitespace-nowrap text-xs text-white/60">{timeAgo(r.created_at)}</span> },
          { key: "name", label: "Lead", render: (r) => (
            <div className="min-w-0"><p className="truncate font-medium">{r.name}</p>
              <p className="truncate text-xs text-white/40">{[r.title, r.company].filter(Boolean).join(", ")}</p>
              <p className="truncate text-xs text-white/40">{r.email || r.phone}</p>
              {r.message && <p className="max-w-[16rem] truncate text-xs text-white/50 2xl:hidden" title={r.message}>{r.message}</p>}</div>) },
          { key: "source", label: "Source", render: (r) => (
            <div className="min-w-0"><p className="truncate">{SOURCE[r.source] || r.source}</p>
              <p className="truncate text-xs text-white/40">{CHANNEL_LABEL[r.channel] || label(r.channel)}{r.campaign_name ? ` · ${r.campaign_name}` : ""}</p></div>) },
          { key: "message", label: "Message", className: "hidden 2xl:table-cell", render: (r) => <p className="max-w-[14rem] truncate text-white/70" title={r.message || ""}>{r.message}</p> },
          { key: "status", label: "Status", render: (r) => (r.customer_code
            ? <div className="flex flex-col items-start gap-1"><Status value={r.status} />
                <Link className="text-xs text-jb-soft hover:underline" to={`/sales/customers/${r.customer_code}`}>{r.customer_name || r.customer_code}</Link></div>
            : <div className="flex flex-col items-start gap-1"><Status value={r.status} />
                {r.suggested_customer_code && <span className="text-xs text-white/50">Possible match ({r.suggested_by}):{" "}
                  <Link className="text-jb-soft hover:underline" to={`/sales/customers/${r.suggested_customer_code}`}>{r.suggested_customer_name || r.suggested_customer_code}</Link></span>}</div>) },
          { key: "actions", label: <span className="sr-only">Actions</span>, className: "w-0 whitespace-nowrap", render: (r) => (r.status === "pending" && canWork ? (
            <div className="flex justify-end gap-2">
              {r.suggested_customer_code && (
                <Button busy={busy === `a-${r.id}`} aria-label={`Attach ${r.name} to ${r.suggested_customer_name || r.suggested_customer_code}`}
                        onClick={() => attach(r)}>Attach</Button>)}
              <Button variant={r.suggested_customer_code ? "ghost" : undefined} onClick={() => setConverting(r)} aria-label={`Convert ${r.name}`}>Convert</Button>
              <Button variant="ghost" onClick={() => setDiscarding(r)} aria-label={`Discard ${r.name}`}>Discard</Button>
            </div>) : null) },
        ]} />
      {converting && <ConvertDialog lead={converting} onOpenChange={() => setConverting(null)} onDone={() => reload()} />}
      {discarding && <DiscardDialog lead={discarding} onOpenChange={() => setDiscarding(null)} onDone={() => reload()} />}
    </>
  );
}
