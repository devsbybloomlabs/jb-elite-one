// CSX-05 technical queries and service tickets raised from the portal.
import { useState } from "react";
import { Route, Routes, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { errorText, portalApi } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { Alert, Button, Input, Select } from "@/components/ui";
import { BackLink, Facts, fmtDate, Header, Pager, Panel, Pill, RowList, TextArea, usePortalApi } from "@/pages/portal/ui";

const LIMIT = 20;

function SlaPill({ sla, status }) {
  if (!sla?.state || ["resolved", "closed", "cancelled"].includes(status)) return null;
  return <Pill value={sla.state} />;
}

function TicketList() {
  const nav = useNavigate();
  const [status, setStatus] = useState("open");
  const [skip, setSkip] = useState(0);
  const { data, error, loading } = usePortalApi("/tickets", { status: status || undefined, limit: LIMIT, skip });
  return (
    <>
      <Header title="Tickets" sub="Technical questions and service requests"
              actions={<Button onClick={() => nav("/portal/tickets/new")}><Plus size={15} aria-hidden="true" /> New ticket</Button>} />
      <Select label="Show" className="mb-4 max-w-xs" value={status} onChange={(e) => { setStatus(e.target.value); setSkip(0); }}
              options={[{ value: "open", label: "Open tickets" }, { value: "closed", label: "Closed tickets" }, { value: "", label: "All tickets" }]} />
      <RowList label="Tickets" items={data?.items} loading={loading} error={error} empty="No tickets here."
        to={(t) => `/portal/tickets/${t.id}`}
        render={(t) => (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="min-w-0">
              <p className="font-semibold text-white">{t.subject}</p>
              <p className="text-xs text-white/65">{t.number} · {fmtDate(t.created_at)}{t.serial_no ? ` · ${t.serial_no}` : ""}
                {t.engineer ? ` · engineer ${t.engineer}` : ""}</p>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {t.priority === "high" && <Pill value="high">urgent</Pill>}
              <SlaPill sla={t.sla} status={t.status} />
              <Pill value={t.status} />
            </div>
          </div>
        )} />
      <Pager total={data?.total} skip={skip} limit={LIMIT} onChange={setSkip} />
    </>
  );
}

function NewTicket() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const { data: machines } = usePortalApi("/machines");
  const [f, setF] = useState({ subject: "", description: "", priority: "normal", serial_no: params.get("serial") || "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      const { data } = await portalApi.post("/tickets", { ...f, serial_no: f.serial_no || null });
      toast.success(`Ticket ${data.number} raised. Our service team has been notified.`);
      nav(`/portal/tickets/${data.id}`, { replace: true });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const machineOpts = [{ value: "", label: "Not about a specific machine" },
    ...(machines?.items || []).map((m) => ({ value: m.serial_no, label: `${m.model} (${m.serial_no})` }))];
  return (
    <>
      <BackLink to="/portal/tickets">Back to tickets</BackLink>
      <Header title="New ticket" sub="Ask a technical question or report a problem. Our service team replies within the agreed time." />
      <form onSubmit={submit} className="space-y-4">
        <Panel className="space-y-4">
          <Input label="Subject" required minLength={3} maxLength={200} placeholder="Jam alarm on lane 2" value={f.subject} onChange={set("subject")} />
          <Select label="Machine" value={f.serial_no} onChange={set("serial_no")} options={machineOpts} />
          <Select label="Urgency" value={f.priority} onChange={set("priority")}
                  options={[{ value: "normal", label: "Normal" }, { value: "high", label: "Urgent: production is affected" }]} />
          <TextArea id="ticket-description" label="Details" rows={5} maxLength={4000} value={f.description} onChange={set("description")}
                    placeholder="What happened, when, alarm codes, what you already tried" />
        </Panel>
        <Alert>{error}</Alert>
        <Button type="submit" busy={busy} className="w-full sm:w-auto">Raise ticket</Button>
      </form>
    </>
  );
}

function TicketDetail() {
  const { id } = useParams();
  const { data: t, error } = usePortalApi(`/tickets/${id}`);
  if (error) return <><BackLink to="/portal/tickets">Back to tickets</BackLink><Alert>{error}</Alert></>;
  if (!t) return null;
  const due = t.sla?.resolution_due_at;
  return (
    <>
      <BackLink to="/portal/tickets">Back to tickets</BackLink>
      <Header title={t.subject} sub={t.number}
              actions={<div className="flex gap-1.5"><SlaPill sla={t.sla} status={t.status} /><Pill value={t.status} /></div>} />
      <div className="space-y-4">
        <Panel>
          <Facts items={[["Raised", fmtDateTime(t.created_at)], ["Raised by", t.raised_by], ["Machine", t.serial_no],
            ["Urgency", t.priority === "high" ? "Urgent" : "Normal"], ["Engineer", t.engineer || "Not assigned yet"],
            ["Target resolution", due ? fmtDateTime(due) : null]]} />
          {t.description && <p className="mt-4 whitespace-pre-wrap text-sm text-white/85">{t.description}</p>}
        </Panel>
        {t.visits.length > 0 && (
          <Panel title="Engineer visits">
            <ul className="space-y-2 text-sm">
              {t.visits.map((v, i) => (
                <li key={i} className="flex flex-wrap justify-between gap-2">
                  <span className="text-white/90">{fmtDateTime(v.scheduled_start)}{v.engineer ? ` · ${v.engineer}` : ""}</span>
                  <Pill value={v.status} />
                </li>
              ))}
            </ul>
          </Panel>
        )}
        <Panel title="Updates">
          <ol className="space-y-2 border-l border-white/15 pl-4">
            {t.events.map((e, i) => (
              <li key={i} className="text-sm">
                <p className="text-white/90">{e.text}</p>
                <p className="text-xs text-white/60">{fmtDateTime(e.at)}</p>
              </li>
            ))}
          </ol>
        </Panel>
      </div>
    </>
  );
}

export default function Tickets() {
  return (
    <Routes>
      <Route index element={<TicketList />} />
      <Route path="new" element={<NewTicket />} />
      <Route path=":id" element={<TicketDetail />} />
    </Routes>
  );
}
