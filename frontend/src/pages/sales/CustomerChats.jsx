// P26B: the customer's Bloom Connect threads on the customer page. One chip per contact, the thread (oldest first, notes
// in amber), a reply box that sends through Connect as a person, and "Push" for contacts Connect does not know yet.
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowUpRight, Send, UploadCloud } from "lucide-react";
import { api } from "@/lib/api";
import { fmtDateTime } from "@/lib/format";
import { useApi } from "@/lib/useApi";
import { useLive } from "@/lib/live";
import { useAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { Alert, Button, Textarea } from "@/components/ui";
import { SkeletonRows } from "@/components/ui/Skeleton";
import { Card, useAction } from "@/components/biz";
import { connectRoute } from "@/components/bloom/connectPaths";

const LONG = 240;  // a bubble past this many characters folds to four lines with "Show more"

function Clamped({ text, className }) {
  const [open, setOpen] = useState(false);
  const long = text.length > LONG || text.split("\n").length > 4;
  return (
    <>
      <p className={cn("whitespace-pre-wrap break-words", long && !open && "line-clamp-4", className)}>{text}</p>
      {long && (
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="hit-44 -my-1 text-[12px] font-semibold underline underline-offset-2">
          {open ? "Show less" : "Show more"}
        </button>
      )}
    </>
  );
}

function Bubble({ m }) {
  if (m.type === "note") {
    return (
      <div className="mx-auto max-w-[85%] rounded-xl bg-amber-400/10 px-3 py-2 text-[13px] text-amber-200">
        <p className="mb-0.5 text-[12px] font-semibold uppercase tracking-wide text-amber-300">Note{m.author ? ` · ${m.author}` : ""}</p>
        <Clamped text={m.body || ""} />
      </div>
    );
  }
  const mine = m.direction === "outbound";
  return (
    <div className={cn("flex", mine ? "justify-end" : "justify-start")}>
      <div className={cn("max-w-[80%] rounded-2xl px-3.5 py-2 text-[14px]", mine ? "rounded-br-md bg-jb/20 text-white" : "rounded-bl-md bg-white/[0.07] text-white/90")}>
        <Clamped text={m.body || ""} />
        <p className="mt-1 text-[11px] text-white/40">{m.source === "ai" ? "AI · " : ""}{fmtDateTime(m.created_at)}</p>
      </div>
    </div>
  );
}

export default function CustomerChats({ code }) {
  const { can } = useAuth();
  const { data, error, reload } = useApi(`/connect/customers/${code}/chats`);
  const [pick, setPick] = useState(null);
  const [unread, setUnread] = useState([]);  // FLOW3-7: contacts that wrote since you last looked at them
  const [text, setText] = useState("");
  const [run, busy] = useAction();
  const log = useRef(null);
  const rows = data?.contacts || [];
  const cur = rows.find((r) => r.id === pick) || rows.find((r) => r.connect_contact_id) || rows[0];
  const edit = can("sales", "edit");
  // FLOW3-7: a customer's reply shows up by itself: the webhook publishes `connect_message`, and a light poll covers a dropped stream
  useLive(["connect_message", "resync"], (e) => {
    if (e?.customer_code && e.customer_code !== code) return;
    if (e?.contact_id && e.contact_id !== cur?.connect_contact_id) setUnread((u) => [...new Set([...u, String(e.contact_id)])]);
    reload();
  });
  useEffect(() => {
    const t = setInterval(() => { if (document.visibilityState === "visible") reload(); }, 45000);
    return () => clearInterval(t);
  }, [reload]);
  useEffect(() => { if (cur?.connect_contact_id) setUnread((u) => u.filter((x) => x !== String(cur.connect_contact_id))); }, [cur?.connect_contact_id]);
  // scroll the thread box only (never the page): on a contact switch and when a message arrives
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [cur?.id, cur?.messages?.length]);

  if (error) return <Alert action={<Button variant="ghost" onClick={reload}>Try again</Button>}>{error}</Alert>;
  if (!data) return <SkeletonRows rows={4} />;
  if (!rows.length) return <p className="text-sm text-white/55">Add a contact with a phone number or email to chat with this customer through Connect.</p>;

  const push = (c) => run(`push-${c.id}`, () => api.post(`/connect/contacts/${c.id}/push`), "Pushed to Connect").then((r) => r && reload());
  const pushAll = () => run("push-all", () => api.post(`/connect/customers/${code}/push`), (r) => `${r.data.pushed.length} contacts in Connect`).then((r) => r && reload());
  const send = async (e) => {
    e.preventDefault();
    if (!text.trim()) return;
    if (await run("send", () => api.post(`/connect/contacts/${cur.id}/messages`, { body: text.trim() }), "Sent")) { setText(""); reload(); }
  };

  return (
    <div className="space-y-3" data-testid="customer-chats">
      {data.error && <Alert>{data.error}</Alert>}
      <div className="flex flex-wrap items-center gap-2">
        {rows.map((r) => (
          <button key={r.id} type="button" onClick={() => setPick(r.id)} aria-pressed={cur?.id === r.id}
                  className={cn("hit-44 inline-flex h-9 items-center gap-2 rounded-xl px-3 text-sm font-semibold transition-colors", cur?.id === r.id ? "bg-jb/15 text-jb-soft" : "text-white/60 hover:bg-white/5 hover:text-white")}>
            {r.name}
            {unread.includes(String(r.connect_contact_id)) && <span className="h-2 w-2 rounded-full bg-amber-400" role="img" aria-label="New message" />}
            <span className={cn("h-1.5 w-1.5 rounded-full", r.connect_contact_id ? "bg-emerald-400" : "bg-white/25")} aria-label={r.connect_contact_id ? "In Connect" : "Not in Connect"} />
          </button>
        ))}
        <div className="ml-auto flex items-center gap-2">
          {edit && rows.some((r) => !r.connect_contact_id && r.can_push) && (
            <Button variant="ghost" onClick={pushAll} busy={busy === "push-all"}><UploadCloud size={14} aria-hidden /> Push all to Connect</Button>
          )}
          {cur?.connect_contact_id && (
            <Link to={connectRoute("chats", cur.connect_contact_id)} className="hit-44 inline-flex items-center gap-1 text-sm text-jb-soft hover:underline" data-testid="open-in-connect">
              Open in Connect <ArrowUpRight size={14} aria-hidden />
            </Link>
          )}
        </div>
      </div>
      <Card>
        {!cur?.connect_contact_id ? (
          <div className="py-6 text-center">
            <p className="text-sm text-white/65">{cur?.name} is not in Bloom Connect yet.</p>
            <p className="mt-1 text-xs text-white/40">{cur?.can_push ? "Push the contact to start a WhatsApp or message thread. Nothing is sent to them." : "Add a phone number or email to this contact first."}</p>
            {edit && cur?.can_push && <Button className="mt-3" onClick={() => push(cur)} busy={busy === `push-${cur.id}`}><UploadCloud size={14} aria-hidden /> Push to Connect</Button>}
          </div>
        ) : (
          <>
            <div className="max-h-[420px] min-h-[160px] space-y-2 overflow-y-auto pr-1" role="log" aria-label={`Chat with ${cur.name}`} ref={log}>
              {cur.messages.length ? cur.messages.map((m) => <Bubble key={m.id} m={m} />) : <p className="py-8 text-center text-sm text-white/45">No messages yet. Say hello below.</p>}
            </div>
            {edit ? (
              <form onSubmit={send} className="mt-3 flex items-end gap-2">
                <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={4000} placeholder={`Reply to ${cur.name}`} aria-label="Reply" className="flex-1"
                          onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) send(e); }} />
                <Button type="submit" busy={busy === "send"} disabled={!text.trim()} aria-label="Send reply"><Send size={15} aria-hidden /> Send</Button>
              </form>
            ) : <p className="mt-3 text-xs text-white/40">You can read this thread. Replying needs edit access to Sales.</p>}
            <p className="mt-2 text-[11px] text-white/35">Sent through Bloom Connect as you, so its AI does not also answer. Connect is {data.mode === "live" ? "live" : "in demo mode"}.</p>
          </>
        )}
      </Card>
    </div>
  );
}
