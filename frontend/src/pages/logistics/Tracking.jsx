import { useState } from "react";
import { Mail, RefreshCw } from "lucide-react";
import { api } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { useAuth } from "@/lib/auth";
import { fmtDateTime, plural } from "@/lib/format";
import { Badge, Button, Input } from "@/components/ui";
import { FormDialog, Status, TextArea, label, useAction } from "@/components/biz";
import { fmtDay } from "../dayText";

/**
 * INT-07: carrier tracking for one shipment, rendered inside the shipment card on the order page.
 * Props: shipment ({ id, tracking_no, status, ... } from GET /logistics/orders/{id}); onChange() is called after a
 * refresh or a parsed carrier email so the parent can reload the order (status, timeline, delivery).
 */
export default function Tracking({ shipment, onChange }) {
  const { can } = useAuth();
  const edit = can("logistics", "edit");
  const path = shipment?.id ? `/logistics/shipments/${shipment.id}/tracking` : null;
  const { data: t, reload } = useApi(path);
  const [run, busy] = useAction();
  const [emailOpen, setEmailOpen] = useState(false);
  const [all, setAll] = useState(false);
  const [mail, setMail] = useState({ from_email: "", subject: "", body: "" });
  if (!shipment?.id || !t) return null;
  const done = () => { reload(); onChange?.(); };
  const refresh = async () => {
    const r = await run("r", () => api.post(`${path}/refresh`), (res) => {
      const c = res.data.changed;
      if (c.delivered) return "Carrier confirmed delivery";
      if (c.status) return `Carrier status: ${label(c.status)}`;
      return c.new_events ? `${plural(c.new_events, "new carrier scan")}` : "Tracking is up to date";
    });
    if (r) done();
  };
  const parse = async () => {
    // a mismatch or an unreadable email is not a success: show it as an error and keep the dialog open
    const send = async () => {
      const res = await api.post(`${path}/parse-email`, mail);
      if (["mismatch", "failed"].includes(res.data.outcome)) throw Object.assign(new Error(res.data.reason), { response: { data: { detail: res.data.reason } } });
      return res;
    };
    const r = await run("e", send, (res) => ({
      applied: "Carrier email read and applied", review: "Sent to logistics for review",
    }[res.data.outcome] || "Done"));
    if (r) { setEmailOpen(false); setMail({ from_email: "", subject: "", body: "" }); done(); }
  };
  const events = all ? t.events : t.events.slice(0, 4);
  const delivered = t.status === "delivered" || shipment.status === "delivered";
  return (
    <div className="mt-3 rounded-xl border border-white/[0.08] bg-white/[0.02] p-3" aria-label={`Carrier tracking ${shipment.number || ""}`.trim()} role="region">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="font-semibold text-white/80">Carrier tracking</span>
          {delivered && <Status value="delivered" />}
          {delivered && t.delivered_date && <span className="text-white/70">on {fmtDay(t.delivered_date)}</span>}
          {!delivered && t.tracking_status && <Status value={t.tracking_status} />}
          {!delivered && t.eta && <span className="text-white/70">ETA {fmtDay(t.eta)}</span>}
          {!delivered && t.delayed && t.eta && t.committed_date && t.eta > t.committed_date && <Badge tone="amber">Later than committed {fmtDay(t.committed_date)}</Badge>}
          {t.refreshed_at && <span className="text-white/50">checked {fmtDateTime(t.refreshed_at)}</span>}
        </div>
        {edit && !delivered && (
          <div className="flex gap-2">
            {t.trackable && (
              <Button variant="ghost" className="px-3 py-1.5 text-xs" busy={busy === "r"} onClick={refresh}><RefreshCw size={13} /> Refresh tracking</Button>
            )}
            <Button variant="ghost" className="px-3 py-1.5 text-xs" onClick={() => setEmailOpen(true)}><Mail size={13} /> Read carrier email</Button>
          </div>
        )}
      </div>
      {!t.trackable && <p className="mt-2 text-xs text-white/50">No tracking number on this shipment.</p>}
      {t.trackable && t.events.length === 0 && <p className="mt-2 text-xs text-white/50">No carrier scans yet.</p>}
      {events.length > 0 && (
        <ol className="mt-2 space-y-1 text-xs text-white/70">
          {events.map((e, i) => (
            <li key={`${e.at}-${i}`}>{fmtDateTime(e.at)}: {e.description}{e.location ? ` (${e.location})` : ""}</li>
          ))}
        </ol>
      )}
      {t.events.length > 4 && (
        <button type="button" className="mt-1 text-xs text-jb-soft hover:underline" onClick={() => setAll(!all)}>
          {all ? "Show fewer scans" : `Show all ${t.events.length} scans`}
        </button>
      )}
      <FormDialog open={emailOpen} onOpenChange={setEmailOpen} title={`Read carrier email: ${shipment.number || ""}`.trim()}
        description="Paste the carrier's tracking notice. The AI reads the status, scans and ETA; emails from unknown senders go to logistics for review."
        busy={busy === "e"} onSubmit={parse} submitLabel="Read email">
        <Input label="From" type="email" required value={mail.from_email} placeholder="notifications@carrier.com"
          onChange={(e) => setMail({ ...mail, from_email: e.target.value })} />
        <Input label="Subject" value={mail.subject} onChange={(e) => setMail({ ...mail, subject: e.target.value })} />
        <TextArea label="Email text" rows={7} required value={mail.body} onChange={(e) => setMail({ ...mail, body: e.target.value })} />
      </FormDialog>
    </div>
  );
}
