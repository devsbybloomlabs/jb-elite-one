/**
 * The offline banner and the outbox (P11.1, P20). The banner shows a tappable count ("2 waiting to send") that opens a
 * sheet listing everything the person did offline: what, when it was done, and where it stands. Waiting items send
 * themselves, in the order they were done, when the connection is back. A refused one ("Not accepted") has Try again and
 * Remove; a conflict ("Needs a look") is already on the server, kept for a manager or HR to check, so it only has Got it.
 * The same phrases are used in the banner, the count, the sheet and every "pending" chip (`OutboxChip`).
 * P21 H2: each row in the sheet leads with a Status Mark (queued: dashed ring, sending: turning arc, delivered: drawn
 * check, refused: cross); a delivered row stays for a moment with its check before it leaves the list.
 */
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { ChevronRight } from "lucide-react";
import AdaptiveSheet from "@/components/ui/AdaptiveSheet";
import { flush, onSent, removeItem, retryItem, setOutboxUser, useOnline, useOutbox } from "@/lib/offline";
import StatusMark from "@/components/ui/motion/StatusMark";
import { useAuth } from "@/lib/auth";
import { fmtDateTime } from "@/lib/format";

const refused = (it, why) => toast.error(`${it.label} needs a look: ${why}`);
const bad = (it) => it.status === "failed" || it.status === "conflict";

/** Plain words for where an item stands, with the chip's tone. "Sending..." only while it is really on its way. */
export const statusOf = (it) => {
  if (it.status === "delivered") return { text: "Delivered", tone: "bg-emerald-400/15 text-emerald-300" };
  if (it.status === "conflict") return { text: "Needs a look", tone: "bg-amber-400/15 text-amber-300" };
  if (it.status === "failed") return { text: "Not accepted", tone: "bg-red-400/15 text-red-300" };
  if (it.status === "sending") return { text: "Sending...", tone: "bg-jb/15 text-jb-soft" };
  return { text: "Waiting to send", tone: "bg-white/[0.08] text-white/70" };
};

/** The Status Mark for an outbox item: waiting is queued, sending turns, delivered is a check, refused or a conflict a cross. */
const markOf = (it) => (it.status === "delivered" ? "done" : it.status === "sending" ? "running" : bad(it) ? "failed" : "pending");
const DELIVERED_MS = 2500;

/** The one status chip for anything still in the outbox (sheet, feed, comments, claims). */
export function OutboxChip({ item, className = "" }) {
  const st = statusOf(item);
  return <span className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-full px-2 py-0.5 text-[12px] font-semibold leading-5 ${st.tone} ${className}`}>{st.text}</span>;
}

export function OutboxSheet({ open, onOpenChange }) {
  const queued = useOutbox();
  const online = useOnline();
  // items delivered while the sheet is open stay a moment with a drawn check, then leave
  const [sent, setSent] = useState([]);
  useEffect(() => {
    if (!open) { setSent([]); return undefined; }
    const timers = [];
    const off = onSent(({ item }) => {
      setSent((s) => [...s.filter((x) => x.id !== item.id), { ...item, status: "delivered" }]);
      timers.push(setTimeout(() => setSent((s) => s.filter((x) => x.id !== item.id)), DELIVERED_MS));
    });
    return () => { off(); timers.forEach(clearTimeout); };
  }, [open]);
  const items = [...queued.filter((q) => !sent.some((x) => x.id === q.id)), ...sent]
    .sort((a, b) => String(a.captured_at || a.created || "").localeCompare(String(b.captured_at || b.created || "")));
  return (
    <AdaptiveSheet open={open} onOpenChange={onOpenChange} title="Waiting to send"
      description="Saved on this device with the time you did them. They send in that order when you are online.">
      {!queued.length && !sent.length && <p className="py-6 text-center text-[14px] text-white/60">Nothing is waiting. Everything has been sent.</p>}
      <ul className="grid grid-cols-1 gap-2 pb-2" data-testid="outbox-list">
        {items.map((it) => (
          <li key={it.id} className="min-w-0 rounded-2xl bg-ink-700 px-3.5 py-3 light:border light:border-black/10">
            <div className="flex items-start gap-2">
              <StatusMark status={markOf(it)} size={18} label={statusOf(it).text} className="mt-0.5 shrink-0" />
              <p className="line-clamp-2 min-w-0 flex-1 break-words text-[15px] font-semibold leading-snug text-white" title={it.label}>{it.label}</p>
              <OutboxChip item={it} />
            </div>
            <p className="mt-0.5 text-[12.5px] text-white/55">Done {fmtDateTime(it.captured_at || it.created)}</p>
            {it.reason && <p className="mt-1 break-words text-[13.5px] leading-snug text-white/80">{it.reason}</p>}
            {it.status === "conflict" && (
              <>
                <p className="mt-1 text-[13.5px] leading-snug text-white/80">Kept on record. Your manager or HR will check it.</p>
                <button type="button" onClick={() => removeItem(it.id)}
                  className="mt-2 h-11 w-full rounded-xl bg-white/[0.08] text-[14px] font-semibold text-white active:scale-[0.97]">Got it</button>
              </>
            )}
            {it.status === "failed" && (
              <div className="mt-2 grid grid-cols-2 gap-2">
                <button type="button" onClick={() => retryItem(it.id, refused)} disabled={!online}
                  className="h-11 rounded-xl bg-jb text-[14px] font-semibold text-black active:scale-[0.97] disabled:opacity-40">Try again</button>
                <button type="button" onClick={() => removeItem(it.id)}
                  className="h-11 rounded-xl bg-white/[0.08] text-[14px] font-semibold text-white active:scale-[0.97]">Remove</button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </AdaptiveSheet>
  );
}

export default function OfflineBar() {
  const online = useOnline();
  const items = useOutbox();
  const { user } = useAuth();
  const [open, setOpen] = useState(false);
  useEffect(() => { setOutboxUser(user?.id); }, [user?.id]);
  useEffect(() => {
    if (!online || !user?.id) return undefined;
    const send = () => flush(refused);
    send();
    const t = setInterval(send, 30000);
    return () => clearInterval(t);
  }, [online, user?.id]);
  if (online && !items.length) return null;
  const waiting = items.filter((i) => !bad(i)).length, attention = items.length - waiting;
  const sending = items.some((i) => i.status === "sending");
  const count = [waiting && `${waiting} ${sending ? "sending" : "waiting to send"}`, attention && `${attention} need${attention === 1 ? "s" : ""} a look`].filter(Boolean).join(", ");
  const text = !online ? "You are offline. You can still clock in and post; they send when you are back online."
    : !waiting ? "Something you saved offline needs a look."
      : sending ? "Sending what you saved offline..." : "Waiting to send what you saved offline. It tries again every 30 seconds.";
  return (
    <>
      <div role="status" aria-live="polite"
           className={`mb-4 flex flex-col gap-1 rounded-xl px-4 py-2.5 text-[14px] sm:flex-row sm:items-center sm:gap-2 ${online ? "bg-jb/10 text-white" : "bg-amber-400/15 text-amber-200"}`}>
        <span className="min-w-0 sm:flex-1">{text}</span>
        {items.length > 0 && (
          <button type="button" onClick={() => setOpen(true)} data-testid="outbox-open"
                  className="-ml-2 flex min-h-[44px] items-center gap-1 self-start rounded-lg px-2 text-left font-semibold active:opacity-60 sm:ml-0 sm:shrink-0 sm:self-auto">
            {count}<ChevronRight size={16} className="shrink-0" />
          </button>
        )}
      </div>
      <OutboxSheet open={open} onOpenChange={setOpen} />
    </>
  );
}
