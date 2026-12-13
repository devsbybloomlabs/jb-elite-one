import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime, plural } from "@/lib/format";
import { useApi, usePagedApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { Alert, Button, Input, PageHeader, Select } from "@/components/ui";
import DataTable from "@/components/ui/DataTable";
import { CustomerPicker, FormDialog, Status, TextArea, useAction } from "@/components/biz";
import { PRIORITY_OPTIONS, Priority, SlaChip, STATUSES, listOf, slaOf, useIsManager } from "./common";

/** SVC-01: open a ticket for a customer's machine (staff, email or phone). */
export function NewTicket({ open, onOpenChange, onDone }) {
  const empty = { customer_code: "", serial_no: "", subject: "", description: "", priority: "normal", source: "staff" };
  const [f, setF] = useState(empty);
  const { data: machines } = useApi(open && f.customer_code ? `/service/customers/${encodeURIComponent(f.customer_code)}/machines` : null);
  const [run, busy] = useAction();
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  useEffect(() => { if (!open) { setF(empty); } }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  // SVC-15: a customer with one machine gets it picked; a serial typed in the subject picks that machine
  const mlist = listOf(machines);
  useEffect(() => {
    if (f.serial_no || !mlist.length) return;
    const typed = mlist.find((m) => m.serial_no && f.subject.toUpperCase().includes(m.serial_no.toUpperCase()));
    const only = mlist.length === 1 ? mlist[0] : null;
    if (typed || only) setF((x) => ({ ...x, serial_no: (typed || only).serial_no }));
  }, [machines, f.subject]); // eslint-disable-line react-hooks/exhaustive-deps
  const submit = async () => {
    if (!f.customer_code) { await run("v", () => Promise.reject(new Error("Choose a customer first."))); return; }
    const r = await run("save", () => api.post("/service/tickets", { ...f, serial_no: f.serial_no || null }),
      (res) => `Ticket ${res.data.number} opened`);
    if (r) { onOpenChange(false); onDone(r.data); }
  };
  return (
    <FormDialog open={open} onOpenChange={onOpenChange} title="New service ticket" busy={busy === "save"} onSubmit={submit}
      submitLabel="Open ticket" description="The SLA clock starts now. The AI suggests troubleshooting steps once it is open.">
      <CustomerPicker path="/service/customers" value={f.customer_code} onChange={(c) => setF({ ...f, customer_code: c.code, serial_no: "" })} />
      <Select label="Machine" value={f.serial_no} onChange={set("serial_no")} disabled={!f.customer_code}
        hint={f.customer_code && mlist.length > 0 && !f.serial_no ? "Pick the machine so the AI can use its history, contract and past fixes." : undefined}
        placeholder={f.customer_code ? (listOf(machines).length ? "Choose a machine" : "No machines on record") : "Choose a customer first"}
        options={[{ value: "", label: "Not machine specific" }, ...listOf(machines).map((m) => ({ value: m.serial_no, label: `${m.serial_no} · ${m.model}` }))]} />
      <Input label="Subject" required minLength={3} value={f.subject} onChange={set("subject")} placeholder="e.g. Handler jams on pick and place" />
      <TextArea label="Description" rows={4} value={f.description} onChange={set("description")} placeholder="What the customer reported, error codes, when it started." />
      <div className="grid grid-cols-2 gap-3">
        <Select label="Priority" value={f.priority} onChange={set("priority")} options={PRIORITY_OPTIONS} />
        <Select label="Received by" value={f.source} onChange={set("source")}
          options={[{ value: "staff", label: "Phone or walk-in" }, { value: "email", label: "Email" }, { value: "portal", label: "Client portal" }]} />
      </div>
    </FormDialog>
  );
}

const FILTERS = [{ value: "active", label: "All open" }, { value: "", label: "All" }, ...STATUSES.map((s) => ({ value: s, label: s.replace("_", " ") }))];

export default function Tickets() {
  const nav = useNavigate();
  const { can } = useAuth();
  const manager = useIsManager();
  const [sp] = useSearchParams();  // Command Deck links here with ?sla=breached|at_risk (SVC-02)
  const [status, setStatus] = useState("active");
  const [priority, setPriority] = useState("");
  const [sla, setSla] = useState(["breached", "at_risk"].includes(sp.get("sla")) ? sp.get("sla") : "");
  const serial = sp.get("serial") || "";
  const company = sp.get("company_id") || "";  // P21 D: Command Deck sends ?open=1 (the default) and ?company_id=
  const [q, setQ] = useState("");
  const [creating, setCreating] = useState(false);
  const params = {
    q: q || undefined, priority: priority || undefined, serial_no: serial || undefined, company_id: company || undefined,
    sla: sla || undefined,
    ...(status === "active" ? { open: true } : { status: status || undefined }),
  };
  const { data, error, loading, pager } = usePagedApi("/service/tickets", params);
  const open = (t) => nav(`/service/tickets/${t.id}`);
  const rows = data?.items;
  const breached = (rows || []).filter((t) => slaOf(t)?.state === "breached").length;
  return (
    <>
      <PageHeader title="Service tickets" sub={manager ? "Every machine problem from Teams, email, phone and the client portal, with its SLA clock." : "Tickets assigned to you."}
        actions={can("service", "create") && <Button onClick={() => setCreating(true)}><Plus size={15} /> New ticket</Button>} />
      <Alert>{error}</Alert>
      <div className="mb-3 flex flex-wrap items-end gap-2">
        <Input aria-label="Search tickets" placeholder="Search number, subject, customer or serial" className="w-full sm:w-80"
          value={q} onChange={(e) => setQ(e.target.value)} />
        <Select aria-label="Status" className="w-full sm:w-44" value={status} onChange={(e) => setStatus(e.target.value)} options={FILTERS} />
        <Select aria-label="Priority" className="w-full sm:w-40" value={priority} onChange={(e) => setPriority(e.target.value)}
          options={[{ value: "", label: "Any priority" }, ...PRIORITY_OPTIONS]} />
        <Select aria-label="SLA" className="w-full sm:w-40" value={sla} onChange={(e) => setSla(e.target.value)}
          options={[{ value: "", label: "Any SLA state" }, { value: "breached", label: "Past SLA" }, { value: "at_risk", label: "About to miss SLA" }]} />
        {serial && <p className="pb-2 text-xs text-jb-soft">Machine {serial}</p>}
        {company && <p className="pb-2 text-xs text-jb-soft">{company}</p>}
        {data && <p className="pb-2 text-xs text-white/55" role="status" data-testid="ticket-count" data-count={data.total ?? rows?.length}>{plural(data.total ?? rows?.length ?? 0, "ticket")}{breached && !sla ? `, ${breached} past SLA on this page` : ""}</p>}
      </div>
      <DataTable rows={rows} pager={pager} loading={loading} exportDataset={can("service", "export") ? "service_tickets" : undefined} onRowClick={open}
        empty={status === "active" ? "No open tickets." : "No tickets match."}
        columns={[
          { key: "number", label: "No.", render: (t) => <span className="whitespace-nowrap font-mono text-xs text-white">{t.number}</span> },
          { key: "subject", label: "Subject", render: (t) => (
            <><span className="block max-w-[240px] truncate text-white" title={t.subject}>{t.subject}</span>
              <span className="block max-w-[240px] truncate text-xs text-white/55">{t.customer_name}{t.serial_no ? ` · ${t.serial_no}` : ""}</span></>
          ) },
          { key: "priority", label: "Priority", className: "min-w-[104px]", render: (t) => <Priority value={t.priority} /> },
          { key: "status", label: "Status", render: (t) => <Status value={t.status} /> },
          { key: "sla", label: "SLA", render: (t) => <SlaChip ticket={t} /> },
          { key: "assigned_to", label: "Engineer", className: "min-w-[120px]", render: (t) => <span className="whitespace-nowrap">{t.assigned_to?.name || <span className="text-white/55">Unassigned</span>}</span> },
          { key: "created_at", label: "Opened", render: (t) => <span className="whitespace-nowrap">{fmtDateTime(t.created_at)}</span> },
        ]} />
      <NewTicket open={creating} onOpenChange={setCreating} onDone={open} />
    </>
  );
}
