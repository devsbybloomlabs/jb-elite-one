import { useState } from "react";
import { api, errorText } from "@/lib/api";
import { Alert, Button, Input, Select } from "@/components/ui";

export default function Broadcast() {
  const [f, setF] = useState({ title: "", body: "", tier: "admin" });
  const [msg, setMsg] = useState({});
  const [busy, setBusy] = useState(false);
  const send = async (e) => {
    e.preventDefault();
    if (busy) return; // a double click must not broadcast twice
    setBusy(true);
    try {
      const { data } = await api.post("/notifications/broadcast", f);
      setMsg({ ok: `Sent to ${data.sent} people.` });
      setF({ ...f, title: "", body: "" });
    } catch (e2) { setMsg({ err: errorText(e2) }); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={send} className="card max-w-xl space-y-3 p-5">
      <p className="text-sm text-white/55">Send an announcement to everyone. Urgent also goes by email and push.</p>
      <Select label="Tier" value={f.tier} onChange={(e) => setF({ ...f, tier: e.target.value })}
              options={[{ value: "admin", label: "Admin" }, { value: "urgent", label: "Urgent" }, { value: "standard", label: "Standard" }]} />
      <Input label="Title" required value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} />
      <Input label="Message" value={f.body} onChange={(e) => setF({ ...f, body: e.target.value })} />
      <Alert>{msg.err}</Alert>
      <Alert kind="info">{msg.ok}</Alert>
      <Button type="submit" busy={busy}>Send</Button>
    </form>
  );
}
