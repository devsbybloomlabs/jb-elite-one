// CSX-05 technical queries and service tickets raised from the portal.
import { useState } from "react";
import { Route, Routes, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { Plus } from "lucide-react";
import { toast } from "sonner";
import { errorText, portalApi } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { Alert, Button, Input, Select } from "@/components/ui";
import { BackLink, Facts, fmtDate, Header, Pager, Panel, Pill, RowList, TextArea, usePortalApi, PortalNotFound } from "@/pages/portal/ui";

const LIMIT = 20;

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

/** P25 (FLOW2-11): the customer and the service team write back and forth on an open ticket. */
function Conversation({ t, onSent }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await portalApi.post(`/tickets/${t.id}/replies`, { text });
      setText("");
      toast.success("Sent to the service team");
      onSent();
    } catch (err) {
      toast.error(errorText(err));  // the text stays in the box so nothing is lost
    } finally {
      setBusy(false);
    }
  };
  const reopen = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      await portalApi.post(`/tickets/${t.id}/reopen`, { text: text.trim() });
      setText("");
      toast.success("Reopened. The service team has been told");
      onSent();
    } catch (err) {
      toast.error(errorText(err));
    } finally {
      setBusy(false);
    }
  };
  const msgs = t.messages || [];
  return (
    <Panel title="Messages">
      {!msgs.length && <p className="text-sm text-white/60">No messages yet.{t.can_reply ? " Add details or ask a question below." : ""}</p>}
      <ul className="space-y-3">
        {msgs.map((m, i) => (
          <li key={i} className={`rounded-xl p-3 text-sm ${m.from_customer ? "bg-jb/10" : "bg-ink-900"}`}>
            <p className="whitespace-pre-wrap text-white/90">{m.text}</p>
            <p className="mt-1 text-xs text-white/60">{m.from_customer ? m.by || "You" : `${m.by || "JB Elite"} (JB Elite service)`} · {fmtDateTime(m.at)}</p>
          </li>
        ))}
      </ul>
      {t.can_reply ? (
        <form onSubmit={send} className="mt-4 space-y-2">
          <TextArea label="Your message" rows={3} required value={text} onChange={(e) => setText(e.target.value)} placeholder="Add details, photos you can describe, or ask a question" />
          <Button type="submit" busy={busy} disabled={text.trim().length < 2} className="w-full sm:w-auto">Send</Button>
        </form>
      ) : t.can_reopen ? (
        <form onSubmit={reopen} className="mt-4 space-y-2" data-testid="portal-reopen">
          <p className="text-xs text-white/65">Marked as fixed, but it is not? Tell us what is still wrong and the same ticket goes back to the service team.</p>
          <TextArea label="What is still wrong" rows={3} required value={text} onChange={(e) => setText(e.target.value)} />
          <Button type="submit" busy={busy} disabled={text.trim().length < 3} className="w-full sm:w-auto">This did not fix it</Button>
        </form>
      ) : <p className="mt-3 text-xs text-white/55">This ticket is closed. Raise a new ticket if you need more help.</p>}
    </Panel>
  );
}

function TicketDetail() {
  const { id } = useParams();
  const { data: t, error, reload } = usePortalApi(`/tickets/${id}`);
  if (error) return <><BackLink to="/portal/tickets">Back to tickets</BackLink><Alert>{error}</Alert></>;
  if (!t) return null;
  const due = t.sla?.resolution_due_at;
  return (
    <>
      <BackLink to="/portal/tickets">Back to tickets</BackLink>
      <Header title={t.subject} sub={t.number}
              actions={<div className="flex gap-1.5"><Pill value={t.status} /></div>} />
      <div className="space-y-4">
        <Panel>
          <Facts items={[["Raised", fmtDateTime(t.created_at)], ["Raised by", t.raised_by], ["Machine", t.serial_no],
            ["Urgency", t.priority === "high" ? "Urgent" : "Normal"], ["Engineer", t.engineer || "Not assigned yet"],
            ["Expected by", due ? fmtDateTime(due) : null]]} />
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
        <Conversation t={t} onSent={reload} />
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
      <Route path="*" element={<PortalNotFound />} />
    </Routes>
  );
}
